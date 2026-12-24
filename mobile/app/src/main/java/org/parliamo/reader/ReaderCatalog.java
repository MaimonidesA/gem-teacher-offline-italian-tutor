package org.parliamo.reader;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.HashMap;
import java.util.Map;

/** A catalog defines IDs, sizes and checksums. It cannot supply network or storage paths. */
final class ReaderCatalog {
    static final int LIMIT = 2 * 1024 * 1024;
    final Map<String, Item> items = new HashMap<>();
    final byte[] bytes;

    static final class Part {
        final File file;
        final String path, hash;
        final long size;

        Part(File dir, String path, long size, String hash, int maxMB) throws JSONException {
            if (size < 2 || size > maxMB * 1024L * 1024L || !hash.matches("[0-9a-f]{64}"))
                throw new JSONException("Invalid reader file metadata");
            this.path = path;
            this.size = size;
            this.hash = hash;
            file = new File(dir, hash + (path.endsWith(".mp3") ? ".mp3" : ".json"));
        }

        boolean installed() { return file.isFile() && file.length() == size; }
    }

    static final class Item {
        final String id;
        final Part content, marks;
        final File dir, legacyAudio, legacyTiming;
        final boolean offlineOnly, local;

        Item(File root, JSONObject data, boolean audio) throws JSONException {
            id = data.getString("id");
            offlineOnly = data.optBoolean("offlineOnly");
            local = !audio && data.optBoolean("local");
            if (!id.matches("[a-z0-9][a-z0-9-]{0,95}") || id.equals("catalog"))
                throw new JSONException("Invalid library ID");
            dir = new File(root, "items/" + id);
            if (audio) {
                content = new Part(dir, "audio/" + id + ".mp3", data.getLong("size"), data.getString("audio"), 512);
                marks = new Part(dir, "tracks/" + id + ".json", data.getLong("trackSize"), data.getString("trackHash"), 8);
            } else {
                content = new Part(dir, "data/" + id + ".json", data.getLong("size"), data.getString("sha256"), 16);
                marks = null;
            }
            // Version 1 stored downloaded English episodes by their publisher ID.
            boolean legacy = audio && id.matches("[1-9][0-9]{0,2}[a-e]?(-[1-9][0-9]{0,2}[a-e]?)?");
            legacyAudio = legacy ? new File(root, "podcasts/" + id + ".mp3") : null;
            legacyTiming = legacy ? new File(root, "podcasts/" + id + ".json") : null;
        }

        boolean legacy() {
            return legacyAudio != null && legacyAudio.isFile() && legacyAudio.length() == content.size;
        }

        boolean ready() {
            return (content.installed() && (marks == null || marks.installed())) || legacy();
        }

        boolean same(Item other) {
            return other != null && content.file.equals(other.content.file) && content.size == other.content.size
                    && (marks == null ? other.marks == null
                                      : other.marks != null && marks.file.equals(other.marks.file)
                                      && marks.size == other.marks.size);
        }

        void clean(boolean all) throws IOException {
            File[] files = dir.listFiles();
            if (files != null) for (File file : files) {
                if (!all && (file.equals(content.file) || marks != null && file.equals(marks.file))) continue;
                Files.deleteIfExists(file.toPath());
            }
            if (all) Files.deleteIfExists(dir.toPath());
            if (legacyAudio != null) {
                Files.deleteIfExists(legacyAudio.toPath());
                Files.deleteIfExists(legacyTiming.toPath());
            }
        }
    }

    ReaderCatalog(File root, byte[] input, ReaderCatalog previous, String origin) throws JSONException {
        JSONObject data = new JSONObject(new String(input, StandardCharsets.UTF_8));
        if (origin != null) data.put("teacher", origin);
        JSONArray books = data.getJSONArray("books");
        if (previous != null) {
            for (int i = 0; i < books.length(); i++) {
                JSONObject entry = books.getJSONObject(i);
                if (entry.has("local") || entry.getString("id").startsWith("local-epub-"))
                    throw new JSONException("Private editions cannot come from the network");
            }
            keepDownloads(books, previous);
        }
        for (int b = 0; b < books.length(); b++) {
            JSONObject book = books.getJSONObject(b);
            Item text = new Item(root, book, false);
            if (items.put(text.id, text) != null) throw new JSONException("Duplicate book");
            JSONArray episodes = book.getJSONArray("episodes");
            for (int i = 0; i < episodes.length(); i++) {
                Item item = new Item(root, episodes.getJSONObject(i), true);
                // Some episodes straddle a volume boundary. They must refer to the same files.
                Item old = items.put(item.id, item);
                if (old != null && !item.same(old)) throw new JSONException("Conflicting episode");
            }
        }
        bytes = data.toString().getBytes(StandardCharsets.UTF_8);
        if (bytes.length > LIMIT) throw new JSONException("Oversized reader catalog");
    }

    // Keep the phone's own edition and add the teacher's audio only when
    // every page agrees. Retain the teacher download route after deletion.
    static void useLocalText(JSONObject teacher, JSONObject local) throws JSONException {
        if (!local.getString("pageHash").equals(teacher.optString("pageHash")))
            throw new JSONException("Mismatched English editions");
        if (!teacher.optBoolean("local")) {
            teacher.put("teacherHash", teacher.getString("sha256"));
            teacher.put("teacherSize", teacher.getLong("size"));
        }
        teacher.put("local", true).put("sha256", local.getString("sha256")).put("size", local.getLong("size"));
    }

    // Keep an installed item accessible for playback and removal if the teacher
    // no longer has it. Do not silently erase private copies on a catalog refresh.
    private static void keepDownloads(JSONArray fresh, ReaderCatalog previous) throws JSONException {
        Map<String, JSONObject> available = new HashMap<>();
        for (int i = 0; i < fresh.length(); i++) {
            JSONObject entry = fresh.getJSONObject(i);
            available.put(entry.getString("id"), entry);
            JSONArray clips = entry.getJSONArray("episodes");
            for (int j = 0; j < clips.length(); j++) {
                JSONObject clip = clips.getJSONObject(j);
                available.put(clip.getString("id"), clip);
            }
        }
        JSONArray old = new JSONObject(new String(previous.bytes, StandardCharsets.UTF_8)).getJSONArray("books");
        for (int b = 0; b < old.length(); b++) {
            JSONObject book = old.getJSONObject(b);
            String id = book.getString("id");
            JSONObject match = available.get(id);
            if (match != null && book.optBoolean("local") && previous.items.get(id).ready())
                useLocalText(match, book);
            JSONArray kept = match == null ? new JSONArray() : match.getJSONArray("episodes");
            JSONArray episodes = book.getJSONArray("episodes");
            for (int i = 0; i < episodes.length(); i++) {
                JSONObject episode = episodes.getJSONObject(i);
                String key = episode.getString("id");
                if (!available.containsKey(key) && previous.items.get(key).ready())
                    kept.put(episode.put("offlineOnly", true));
            }
            if (match == null && (previous.items.get(id).ready() || kept.length() > 0))
                fresh.put(book.put("episodes", kept).put("offlineOnly", true));
        }
    }
}
