package org.parliamo.reader;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HashMap;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.function.Consumer;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.net.ssl.HttpsURLConnection;

import org.parliamo.reader.ReaderCatalog.Item;
import org.parliamo.reader.ReaderCatalog.Part;

/** Downloads are serial. Playback, selection and UI never wait for a network request. */
final class ReaderTransfers {
    private static final Pattern JSON = Pattern.compile("/reader/(data|tracks)/([a-z0-9-]+)\\.json");
    private static boolean checkedStorage;
    private final File root, cached;
    private final TeacherConnection connection;
    private final Consumer<JSONObject> emit;
    private final ThreadPoolExecutor worker = new ThreadPoolExecutor(
            0, 1, 15, TimeUnit.SECONDS, new LinkedBlockingQueue<>());
    private final Map<String, Transfer> pending = new HashMap<>();
    private ReaderCatalog catalog;
    private String host;
    private boolean closed, refreshing, addingBooks;

    ReaderTransfers(File root, byte[] initial, byte[] ca, Consumer<JSONObject> emit) throws JSONException {
        this(root, initial, ca, null, emit);
    }

    ReaderTransfers(File root, byte[] initial, byte[] ca, Pairing pairing, Consumer<JSONObject> emit) throws JSONException {
        this.root = root;
        this.emit = emit;
        connection = new TeacherConnection(ca, pairing);
        cached = new File(root, "reader-catalog.json");
        clearInterruptedTransfers(root);
        if (cached.isFile()) {
            try (InputStream input = new FileInputStream(cached)) {
                catalog = new ReaderCatalog(root, read(input, ReaderCatalog.LIMIT), null, null);
            } catch (IOException | JSONException invalid) {
                // Fall back to the packaged catalog if an old version is incompatible.
            }
        }
        if (catalog == null) catalog = new ReaderCatalog(root, initial, null, null);
    }

    private static synchronized void clearInterruptedTransfers(File root) {
        if (checkedStorage) return;
        checkedStorage = true;
        for (File folder : new File[]{root, new File(root, "podcasts")}) {
            File[] files = folder.listFiles((dir, name) ->
                    (name.startsWith("reader-") || name.startsWith("podcast-")) && name.endsWith(".part"));
            if (files != null) for (File file : files) file.delete();
        }
    }

    static byte[] read(InputStream input, int limit) throws IOException {
        ByteArrayOutputStream data = new ByteArrayOutputStream();
        byte[] buffer = new byte[16384];
        for (int n; (n = input.read(buffer)) != -1;) {
            if (data.size() + n > limit) throw new IOException("Oversized metadata");
            data.write(buffer, 0, n);
        }
        return data.toByteArray();
    }

    synchronized InputStream resource(String path) throws IOException {
        if (path.equals("/reader/data/catalog.json")) return new ByteArrayInputStream(catalog.bytes);
        Matcher match = JSON.matcher(path);
        if (match.matches()) {
            Item item = catalog.items.get(match.group(2));
            boolean timing = match.group(1).equals("tracks");
            if (item != null && timing == (item.marks != null) && item.ready()) {
                if (!timing) return new FileInputStream(item.content.file);
                return new FileInputStream(item.marks.installed() ? item.marks.file : item.legacyTiming);
            }
        }
        throw new IOException("Missing reader file");
    }

    synchronized FileInputStream audio(String id) throws IOException {
        Item item = catalog.items.get(id);
        if (item == null || item.marks == null || !item.ready()) throw new IOException("Missing audio");
        return new FileInputStream(item.content.installed() ? item.content.file : item.legacyAudio);
    }

    private void event(String type, String id, String state, int percent) {
        try {
            emit.accept(new JSONObject().put("type", type).put("id", id).put("state", state).put("percent", percent));
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    synchronized void setHost(String address) {
        String origin = TeacherConnection.origin(address, false);
        boolean restart = refreshing && !host.equals(origin);
        if (host != null && !host.equals(origin)) {
            for (Transfer job : pending.values()) {
                job.cancelled = true;
                if (!job.migration) event("download", job.item.id, "error", 0);
            }
            pending.clear();
            refreshing = false;
        }
        host = origin;
        if (restart) refresh();
    }

    synchronized void refresh() {
        if (closed || refreshing) return;
        if (host == null) {
            event("catalog", null, "error", 0);
            return;
        }
        refreshing = true;
        String origin = host;
        worker.execute(() -> refresh(origin));
    }

    private void refresh(String origin) {
        boolean installed = false;
        try {
            HttpsURLConnection http = connection.get(origin, "data/catalog.json");
            byte[] data;
            try (InputStream input = http.getInputStream()) {
                verifyResponse(http, true, -1);
                data = read(input, ReaderCatalog.LIMIT);
            } finally {
                http.disconnect();
            }
            synchronized (this) {
                if (closed || !origin.equals(host)) return;
                replaceCatalog(new ReaderCatalog(root, data, catalog, origin));
                installed = true;
            }
        } catch (IOException | JSONException | RuntimeException error) {
            // A missing teacher never invalidates the last working catalog.
        } finally {
            synchronized (this) {
                if (!closed && origin.equals(host)) {
                    refreshing = false;
                    event("catalog", null, installed ? "ready" : "error", installed ? 100 : 0);
                    if (installed) upgradeLegacy(origin, catalog, catalog.items.values().iterator());
                }
            }
        }
    }

    private void replaceCatalog(ReaderCatalog fresh) throws IOException {
        File temp = File.createTempFile("reader-", ".part", root);
        try {
            Files.write(temp.toPath(), fresh.bytes);
            move(temp, cached);
            catalog = fresh;
        } finally { temp.delete(); }
    }

    synchronized void booksEvent(String state, String id) {
        if (!closed) event("books", id, state, 0);
    }

    synchronized void addBooks(EpubBooks.Edition edition, EpubBooks.Source source) {
        if (closed || addingBooks) return;
        addingBooks = true;
        booksEvent("started", null);
        worker.execute(() -> {
            String first = null;
            Map<String, File> staged = new HashMap<>();
            try {
                List<EpubBooks.Book> additions = EpubBooks.load(root, edition, source);
                for (EpubBooks.Book book : additions) {
                    File file = File.createTempFile("reader-", ".part", root);
                    staged.put(book.metadata.getString("id"), file);
                    Files.write(file.toPath(), book.data);
                }
                publish(additions, staged);
                first = additions.get(0).metadata.getString("id");
            } catch (IOException | JSONException | RuntimeException invalid) {
                // Keep the existing library intact on network, storage or parser failure.
            } finally {
                for (File file : staged.values()) file.delete();
                synchronized (this) {
                    addingBooks = false;
                    booksEvent(first == null ? "error" : "ready", first);
                }
            }
        });
    }

    private synchronized void publish(List<EpubBooks.Book> additions, Map<String, File> staged)
            throws IOException, JSONException {
        if (closed) return;
        JSONObject data = new JSONObject(new String(catalog.bytes, StandardCharsets.UTF_8));
        JSONArray books = data.getJSONArray("books");
        for (EpubBooks.Book book : additions) {
            String id = book.metadata.getString("id");
            Item present = catalog.items.get(id);
            if (present == null) books.put(book.metadata);
            else if (!present.ready()) {
                if (pending.containsKey(id)) throw new IOException("Busy");
                for (int i = 0; i < books.length(); i++) {
                    JSONObject entry = books.getJSONObject(i);
                    if (id.equals(entry.getString("id"))) ReaderCatalog.useLocalText(entry, book.metadata);
                }
            }
        }
        ReaderCatalog result = new ReaderCatalog(root, data.toString().getBytes(StandardCharsets.UTF_8), null, null);
        try {
            for (Map.Entry<String, File> entry : staged.entrySet()) {
                Item item = result.items.get(entry.getKey());
                if (item.ready()) continue;
                if (!item.local || !item.dir.isDirectory() && !item.dir.mkdirs()) throw new IOException("Storage unavailable");
                move(entry.getValue(), item.content.file);
            }
            replaceCatalog(result);
        } catch (IOException failed) {
            for (String id : staged.keySet()) if (!staged.get(id).exists()) result.items.get(id).content.file.delete();
            throw failed;
        }
    }

    private void removeLocal(String id) throws JSONException, IOException {
        JSONObject data = new JSONObject(new String(catalog.bytes, StandardCharsets.UTF_8));
        JSONArray books = data.getJSONArray("books");
        for (int i = 0; i < books.length(); i++) {
            JSONObject book = books.getJSONObject(i);
            if (!id.equals(book.getString("id"))) continue;
            if (book.has("teacherHash")) {
                book.put("sha256", book.remove("teacherHash")).put("size", book.remove("teacherSize"));
                book.remove("local");
            } else books.remove(i);
            replaceCatalog(new ReaderCatalog(root, data.toString().getBytes(StandardCharsets.UTF_8), null, null));
            return;
        }
    }

    // Older APKs bundled timings, so their downloaded MP3s have no local index.
    // Verify each original MP3 and fetch only its timing file. Queue one at a
    // time so a manual transfer always takes priority over the next migration.
    private synchronized void upgradeLegacy(String origin, ReaderCatalog source, Iterator<Item> remaining) {
        if (closed || !origin.equals(host) || catalog != source) return;
        while (remaining.hasNext()) {
            Item item = remaining.next();
            if (item.offlineOnly || !item.legacy() || pending.containsKey(item.id)) continue;
            Transfer job = new Transfer(item, origin, true);
            pending.put(item.id, job);
            worker.execute(() -> {
                job.run();
                // A disconnected teacher can be retried on the next refresh.
                if (job.cancelled || !item.legacy()) upgradeLegacy(origin, source, remaining);
            });
            break;
        }
    }

    private static void verifyResponse(HttpsURLConnection http, boolean json, long size) throws IOException {
        String type = http.getContentType();
        long length = http.getContentLengthLong();
        if (type == null || !(json ? "application/json" : "audio/mpeg").equalsIgnoreCase(type.split(";", 2)[0].trim())
                || (size >= 0 && length >= 0 && length != size))
            throw new IOException("Unexpected reader response");
    }

    private static void move(File from, File to) throws IOException {
        Files.move(from.toPath(), to.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
    }

    synchronized String status(String id) {
        Transfer task = pending.get(id);
        if (task != null && !task.migration) return "downloading";
        Item item = catalog.items.get(id);
        return item != null && item.ready() ? "ready" : "absent";
    }

    synchronized String statuses() {
        Map<String, String> snapshot = new HashMap<>();
        for (String id : catalog.items.keySet()) snapshot.put(id, status(id));
        return new JSONObject(snapshot).toString();
    }

    synchronized void save(String id) {
        if (closed || pending.containsKey(id)) return;
        Item item = catalog.items.get(id);
        if (item != null && item.ready()) {
            event("download", id, "ready", 100);
        } else if (item == null || item.offlineOnly || host == null) {
            event("download", id, "error", 0);
        } else {
            Transfer job = new Transfer(item, host, false);
            pending.put(id, job);
            event("download", id, "downloading", 0);
            worker.execute(job);
        }
    }

    synchronized void remove(String id) {
        Item item = catalog.items.get(id);
        if (closed || item == null) return;
        Transfer job = pending.remove(id);
        if (job != null) job.cancelled = true;
        try {
            item.clean(true);
            if (item.local) removeLocal(id);
            event("download", id, "absent", 0);
            if (item.local) booksEvent("removed", id);
        } catch (IOException | JSONException | SecurityException error) {
            event("download", id, "error", 0);
        }
    }

    synchronized void close() {
        closed = true;
        for (Transfer job : pending.values()) job.cancelled = true;
        pending.clear();
        worker.shutdownNow();
    }

    private final class Transfer implements Runnable {
        final Item item;
        final String origin;
        final boolean migration;
        volatile boolean cancelled;

        Transfer(Item item, String origin, boolean migration) {
            this.item = item;
            this.origin = origin;
            this.migration = migration;
        }

        @Override public void run() {
            if (cancelled) return;
            File content = null, marks = null;
            boolean success = false;
            try {
                if (item.marks != null && !item.marks.installed()) marks = fetch(item.marks);
                if (migration) verifyLegacy();
                else if (!item.content.installed()) content = fetch(item.content);
                synchronized (ReaderTransfers.this) {
                    if (cancelled || !item.same(catalog.items.get(item.id))) return;
                    if (!item.dir.isDirectory() && !item.dir.mkdirs()) throw new IOException("Storage unavailable");
                    if (marks != null) move(marks, item.marks.file);
                    if (migration) move(item.legacyAudio, item.content.file);
                    else if (content != null) move(content, item.content.file);
                    item.clean(false);
                    success = true;
                }
            } catch (IOException | NoSuchAlgorithmException | RuntimeException error) {
                // Failed transfers never publish a partial file or replace another edition.
            } finally {
                if (content != null) content.delete();
                if (marks != null) marks.delete();
                synchronized (ReaderTransfers.this) {
                    if (pending.remove(item.id, this) && (!migration || success))
                        event("download", item.id, success ? "ready" : "error", success ? 100 : 0);
                }
            }
        }

        private void verifyLegacy() throws IOException, NoSuchAlgorithmException {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            try (InputStream input = new FileInputStream(item.legacyAudio)) {
                byte[] buffer = new byte[65536];
                for (int n; (n = input.read(buffer)) != -1;) {
                    if (cancelled) throw new IOException("Cancelled");
                    digest.update(buffer, 0, n);
                }
            }
            checkDigest(item.content, digest);
        }

        private void checkDigest(Part part, MessageDigest digest) throws IOException {
            StringBuilder hex = new StringBuilder(64);
            for (byte b : digest.digest()) hex.append(String.format(Locale.ROOT, "%02x", b & 255));
            if (!part.hash.contentEquals(hex)) throw new IOException("Checksum mismatch");
        }

        private File fetch(Part part) throws IOException, NoSuchAlgorithmException {
            if (cancelled) throw new IOException("Cancelled");
            File stage = File.createTempFile("reader-", ".part", root);
            boolean checked = false;
            HttpsURLConnection http = null;
            try {
                http = connection.get(origin, part.path);
                verifyResponse(http, part.file.getName().endsWith(".json"), part.size);
                MessageDigest digest = MessageDigest.getInstance("SHA-256");
                try (InputStream input = http.getInputStream(); FileOutputStream output = new FileOutputStream(stage)) {
                    long total = 0;
                    int last = 0;
                    byte[] buffer = new byte[65536];
                    for (int n; (n = input.read(buffer)) != -1;) {
                        total += n;
                        if (cancelled || total > part.size) throw new IOException("Interrupted");
                        output.write(buffer, 0, n);
                        digest.update(buffer, 0, n);
                        int percent = (int) (total * 100 / part.size);
                        if (part == item.content && percent >= last + 2 && percent < 100) {
                            last = percent;
                            synchronized (ReaderTransfers.this) {
                                if (!cancelled) event("download", item.id, "downloading", percent);
                            }
                        }
                    }
                    if (total != part.size) throw new IOException("Incomplete file");
                    output.getFD().sync();
                }
                checkDigest(part, digest);
                if (part == item.content && item.marks != null) {
                    try (InputStream input = new FileInputStream(stage)) {
                        int a = input.read(), b = input.read(), c = input.read();
                        if (!(a == 'I' && b == 'D' && c == '3') && !(a == 255 && b >= 224))
                            throw new IOException("Invalid MP3");
                    }
                }
                checked = true;
                return stage;
            } finally {
                if (http != null) http.disconnect();
                if (!checked) stage.delete();
            }
        }
    }
}
