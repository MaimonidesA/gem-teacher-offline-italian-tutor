package org.parliamo.reader;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.Network;
import android.os.SystemClock;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.Proxy;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.function.Consumer;

import javax.net.ssl.HttpsURLConnection;

/**
 * Books and recordings on this phone, each named by its SHA-256, and the queue that downloads them.
 * A download resumes where it stopped and only becomes a book once its content is exactly right.
 */
final class Store extends ConnectivityManager.NetworkCallback {
    private static final int CHUNK = 64 * 1024;

    private static final class Item {
        String url, sha;
        long size;
    }

    private final File folder;
    private final Consumer<JSONObject> emit;
    private final ConnectivityManager network;
    private final Deque<Item> queue = new ArrayDeque<>();
    private Item current;                       // guarded by this, like the queue
    private boolean interrupted, closed, waiting;
    private volatile Pairing teacher;
    private volatile long away;                 // until then the paired computer is not asked again

    Store(Context context, Consumer<JSONObject> emit) throws IOException {
        this.emit = emit;
        File home = context.getNoBackupFilesDir();
        folder = new File(home, "files");
        if (!folder.isDirectory() && !folder.mkdirs()) throw new IOException("No storage");
        network = context.getSystemService(ConnectivityManager.class);
        network.registerDefaultNetworkCallback(this);
        Thread worker = new Thread(() -> { adopt(home); run(); }, "downloads");
        worker.setPriority(Thread.MIN_PRIORITY + 1);
        worker.start();
    }

    void setTeacher(Pairing pairing) { teacher = pairing; }

    // ----- files ---------------------------------------------------------------------------

    File file(String name) throws IOException {
        if (name == null || !name.matches("[a-z0-9-]{1,80}")) throw new IOException("Unknown file");
        return new File(folder, name);
    }

    boolean has(String name) { return new File(folder, name).length() > 0; }

    /** What has arrived of an unfinished download. */
    File part(String name) throws IOException { return new File(folder, file(name).getName() + ".part"); }

    /** Everything complete, with its size, and how far unfinished downloads got. */
    String inventory() {
        JSONObject files = new JSONObject(), parts = new JSONObject();
        File[] all = folder.listFiles();
        try {
            for (File f : all == null ? new File[0] : all) {
                String name = f.getName();
                if (name.endsWith(".part")) parts.put(name.substring(0, name.length() - 5), f.length());
                else if (f.length() > 0) files.put(name, f.length());
            }
            return new JSONObject().put("files", files).put("parts", parts).put("free", folder.getUsableSpace()).toString();
        } catch (JSONException impossible) {
            throw new IllegalStateException(impossible);
        }
    }

    void write(String name, InputStream content) throws IOException {
        File target = file(name), part = new File(folder, name + ".part");
        try (FileOutputStream out = new FileOutputStream(part)) {
            byte[] buffer = new byte[CHUNK];
            for (int n; (n = content.read(buffer)) > 0; ) out.write(buffer, 0, n);
            out.getFD().sync();                 // complete on the disk before it gets its name
        }
        Files.move(part.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING);
    }

    void remove(String name) throws IOException {
        cancel(name);
        Files.deleteIfExists(file(name).toPath());
        Files.deleteIfExists(new File(folder, name + ".part").toPath());
    }

    /** Recordings from earlier versions of the app keep their content and only change place. */
    private void adopt(File home) {
        for (String old : new String[]{"items", "podcasts"}) {
            File[] all = new File(home, old).listFiles();
            if (all == null) continue;
            for (File item : all) {
                File[] inside = item.isDirectory() ? item.listFiles() : new File[]{item};
                for (File f : inside == null ? new File[0] : inside) {
                    try {
                        if (f.getName().endsWith(".mp3")) Files.move(f.toPath(), new File(folder, hash(f)).toPath(),
                                StandardCopyOption.REPLACE_EXISTING);
                        else Files.deleteIfExists(f.toPath());
                    } catch (IOException | GeneralSecurityException skip) {
                        // An unreadable old file is simply downloaded again.
                    }
                }
                item.delete();
            }
            new File(home, old).delete();
            send("type", "files");
        }
    }

    // ----- downloads -----------------------------------------------------------------------

    /** `urgent` files go first, ahead of the one being fetched. */
    synchronized void get(String url, String sha, long size, boolean urgent) {
        if (sha == null || !sha.matches("[a-f0-9]{64}") || url == null || !url.startsWith("https://")) return;
        if (new File(folder, sha).length() > 0 || current != null && current.sha.equals(sha) && !interrupted) return;
        queue.removeIf(i -> i.sha.equals(sha));
        Item item = new Item();
        item.url = url;
        item.sha = sha;
        item.size = size;
        if (urgent) {
            queue.addFirst(item);
            if (current != null && !interrupted) {
                queue.add(current);
                interrupted = true;
            }
        } else queue.add(item);
        waiting = false;
        notifyAll();
    }

    /** Stop fetching one file, or everything. What has arrived is kept for later. */
    synchronized void cancel(String sha) {
        queue.removeIf(i -> sha == null || i.sha.equals(sha));
        if (current != null && (sha == null || current.sha.equals(sha))) interrupted = true;
        notifyAll();
    }

    @Override public void onAvailable(Network n) { retry(); }

    synchronized void retry() {
        away = 0;
        waiting = false;
        notifyAll();
    }

    synchronized void close() {
        closed = interrupted = true;
        network.unregisterNetworkCallback(this);
        notifyAll();
    }

    synchronized int left() { return queue.size() + (current == null ? 0 : 1); }

    private void run() {
        int failures = 0;
        while (true) {
            Item item;
            synchronized (this) {
                current = null;
                while (!closed && (queue.isEmpty() || waiting)) {
                    try { wait(); } catch (InterruptedException e) { return; }
                }
                if (closed) return;
                item = current = queue.poll();
                interrupted = false;
            }
            String problem = null;
            try {
                fetch(item);
                failures = 0;
            } catch (IOException | GeneralSecurityException e) {
                problem = folder.getUsableSpace() < item.size + (32 << 20) ? "space" : "network";
            }
            boolean ready = new File(folder, item.sha).length() > 0;
            synchronized (this) {
                if (closed) return;
                if (problem != null && !interrupted) {
                    queue.addFirst(item);
                    if (problem.equals("network") && network.getActiveNetwork() != null && ++failures < 4) {
                        try { wait(1500L * failures * failures); } catch (InterruptedException e) { return; }
                        continue;
                    }
                    waiting = true;             // until the network returns or the reader tries again
                    failures = 0;
                }
                current = null;
            }
            send("type", "file", "sha", item.sha, "state", ready ? "ready" : problem != null ? problem : "stopped", "left", left());
        }
    }

    private void fetch(Item item) throws IOException, GeneralSecurityException {
        File part = new File(folder, item.sha + ".part");
        long have = part.length(), told = 0;
        if (have > item.size) have = 0;
        if (have < item.size) {
            if (folder.getUsableSpace() < item.size - have + (16 << 20)) throw new IOException("Storage is full");
            HttpsURLConnection connection = nearest(item, have);
            try {
                boolean more = connection.getResponseCode() == 206;
                if (!more) have = 0;
                try (InputStream in = connection.getInputStream(); FileOutputStream out = new FileOutputStream(part, more)) {
                    byte[] buffer = new byte[CHUNK];
                    for (int n; !interrupted && have <= item.size && (n = in.read(buffer)) > 0; ) {
                        out.write(buffer, 0, n);
                        have += n;
                        long now = System.nanoTime();
                        if (now - told > 250_000_000L) {
                            told = now;
                            send("type", "file", "sha", item.sha, "state", "loading", "bytes", have);
                        }
                    }
                    out.getFD().sync();
                }
            } finally {
                connection.disconnect();
            }
        }
        if (interrupted) return;
        if (have < item.size) throw new IOException("Connection lost");
        if (!hash(part).equals(item.sha)) {
            part.delete();
            throw new IOException("Damaged download");
        }
        Files.move(part.toPath(), new File(folder, item.sha).toPath(), StandardCopyOption.REPLACE_EXISTING);
    }

    /** From the paired computer if it is at hand and has the file, otherwise from where it is published. */
    private HttpsURLConnection nearest(Item item, long from) throws IOException, GeneralSecurityException {
        Pairing local = teacher;
        if (local != null && !item.url.startsWith(local.origin + "/") && SystemClock.elapsedRealtime() >= away) {
            try {
                return open(local.origin + "/library/files/" + item.sha + "?wait=0", from);
            } catch (java.net.SocketException | java.net.SocketTimeoutException unreachable) {
                away = SystemClock.elapsedRealtime() + 60_000;
            } catch (IOException | GeneralSecurityException missing) {
                // The published file is just as good.
            }
        }
        return open(item.url, from);
    }

    /** Follow redirects over HTTPS only. The paired computer is trusted by its own certificate. */
    private HttpsURLConnection open(String address, long from) throws IOException, GeneralSecurityException {
        URL url = new URL(address);
        for (int hop = 0; hop < 6; hop++) {
            if (!"https".equals(url.getProtocol())) throw new IOException("HTTPS only");
            Pairing local = teacher;
            boolean near = local != null && address.startsWith(local.origin + "/");
            HttpsURLConnection connection = (HttpsURLConnection) (near ? url.openConnection(Proxy.NO_PROXY) : url.openConnection());
            if (near) connection.setSSLSocketFactory(local.trust());
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(near ? 2000 : 8000);
            connection.setReadTimeout(25000);
            connection.setRequestProperty("Accept-Encoding", "identity");
            connection.setRequestProperty("User-Agent", "Parliamo Reader");
            if (from > 0) connection.setRequestProperty("Range", "bytes=" + from + "-");
            int status = connection.getResponseCode();
            if (status == 200 || status == 206) return connection;
            String next = connection.getHeaderField("Location");
            connection.disconnect();
            if (status == 416 && from > 0) return open(address, 0);
            if (status / 100 != 3 || next == null || near) throw new IOException("HTTP " + status);
            url = new URL(url, next);
        }
        throw new IOException("Too many redirects");
    }

    /** The list of books: small, always current, and never needed to read what is already here. */
    void refresh(String url, String name) {
        new Thread(() -> {
            boolean changed = false, reached = false;
            try {
                HttpsURLConnection connection = open(url, 0);
                try (InputStream in = connection.getInputStream()) {
                    String text = new String(read(in, 8 << 20), StandardCharsets.UTF_8);
                    new JSONObject(text).getJSONArray("books");
                    reached = true;
                    File old = file(name);
                    changed = !old.isFile() || !text.equals(new String(Files.readAllBytes(old.toPath()), StandardCharsets.UTF_8));
                    if (changed) write(name, new java.io.ByteArrayInputStream(text.getBytes(StandardCharsets.UTF_8)));
                } finally {
                    connection.disconnect();
                }
            } catch (IOException | GeneralSecurityException | JSONException offline) {
                // The list from the last visit, or the one inside the app, still works.
            }
            send("type", "library", "name", name, "changed", changed, "reached", reached);
        }, "library").start();
    }

    // ----- helpers -------------------------------------------------------------------------

    static byte[] read(InputStream in, int limit) throws IOException {
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
        byte[] buffer = new byte[CHUNK];
        for (int n; (n = in.read(buffer)) > 0; ) {
            out.write(buffer, 0, n);
            if (out.size() > limit) throw new IOException("Too large");
        }
        return out.toByteArray();
    }

    static String hash(File f) throws IOException, GeneralSecurityException {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream in = new FileInputStream(f)) {
            byte[] buffer = new byte[CHUNK];
            for (int n; (n = in.read(buffer)) > 0; ) digest.update(buffer, 0, n);
        }
        StringBuilder hex = new StringBuilder();
        for (byte b : digest.digest()) hex.append(String.format("%02x", b));
        return hex.toString();
    }

    private void send(Object... fields) { emit.accept(event(fields)); }

    static JSONObject event(Object... fields) {
        JSONObject event = new JSONObject();
        try {
            for (int i = 0; i < fields.length; i += 2) event.put((String) fields[i], fields[i + 1]);
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        return event;
    }
}
