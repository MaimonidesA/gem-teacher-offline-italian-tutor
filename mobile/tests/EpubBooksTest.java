package org.parliamo.reader;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Comparator;
import java.util.List;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

import org.parliamo.reader.EpubBooks.Edition;

/**
 * JVM-only regression using the Android org.json JAR. Requires no Android SDK or phone.
 * From the repository root with ANDROID_JSON pointing to android-json-0.0.20131108.vaadin1.jar
 *
 *   out=$(mktemp -d)
 *   javac -encoding UTF-8 -cp "$ANDROID_JSON" -d "$out" mobile/app/src/main/java/org/parliamo/reader/{EpubBooks,ItalianDialogue,ReaderCatalog,ReaderTransfers,TeacherConnection,Pairing}.java mobile/tests/EpubBooksTest.java
 *   java -cp "$ANDROID_JSON:$out" org.parliamo.reader.EpubBooksTest
 *
 * Optional complete checks (both editions before and after pairing, with offline restart):
 *   python3 -c 'from teacher import reader; print(reader.encode(reader.download_catalog()).decode())' > "$out/catalog.json"
 *   java -cp "$ANDROID_JSON:$out" org.parliamo.reader.EpubBooksTest data/reader/en/hpmor.epub "$out/catalog.json" data/story/downloads/hpmor/italiano.epub
 */
public class EpubBooksTest {
    private static final byte[] EMPTY = "{\"version\":2,\"books\":[]}".getBytes(StandardCharsets.UTF_8);
    private final LinkedBlockingQueue<JSONObject> events = new LinkedBlockingQueue<>();

    private static void check(boolean value) {
        if (!value) throw new AssertionError();
    }

    private static void file(ZipOutputStream zip, String path, String content) throws Exception {
        zip.putNextEntry(new ZipEntry(path));
        zip.write(content.getBytes(StandardCharsets.UTF_8));
        zip.closeEntry();
    }

    private static byte[] book(String title, String extra, String prefix) throws Exception {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        try (ZipOutputStream zip = new ZipOutputStream(bytes)) {
            file(zip, "mimetype", "application/epub+zip");
            file(zip, "META-INF/container.xml", "<container><rootfiles><rootfile full-path=\"Book/info.opf\"/></rootfiles></container>");
            file(zip, "Book/info.opf", "<package><metadata><title>" + title + "</title><creator>Reader</creator></metadata>"
                    + "<manifest><item id=\"a\" href=\"pages/chapter%201.xhtml\" media-type=\"application/xhtml+xml\"/></manifest>"
                    + "<spine><itemref idref=\"a\"/></spine></package>");
            file(zip, "Book/pages/chapter 1.xhtml", prefix + "<html><head><title>Hidden</title></head><body>"
                    + "<h1>A chapter</h1><p>Hello&nbsp;friends</p><script>hiddenCode()</script>"
                    + "<p>" + "Useful sentence. ".repeat(120) + "</p></body></html>");
            if (extra != null) file(zip, extra, "fixture");
        }
        return bytes.toByteArray();
    }

    private JSONObject await(String state) throws Exception {
        while (true) {
            JSONObject event = events.poll(25, TimeUnit.SECONDS);
            if (event == null) throw new AssertionError("Reader timed out");
            if (!"books".equals(event.getString("type")) || "started".equals(event.getString("state"))) continue;
            if (!state.equals(event.getString("state"))) throw new AssertionError(event.toString());
            return event;
        }
    }

    private String add(ReaderTransfers app, byte[] bytes) throws Exception {
        app.addBooks(Edition.ENGLISH, () -> new ByteArrayInputStream(bytes));
        return await("ready").getString("id");
    }

    private static byte[] catalog(ReaderTransfers app) throws Exception {
        return app.resource("/reader/data/catalog.json").readAllBytes();
    }

    private void privateCopy(File root) throws Exception {
        ReaderTransfers app = new ReaderTransfers(root, EMPTY, null, events::add);
        try {
            String id = add(app, book("First", null, "<!DOCTYPE html>"));
            String another = add(app, book("Second", null, ""));
            check(id.startsWith("local-epub-") && !id.equals(another));
            check(id.equals(add(app, book("First", null, "<!DOCTYPE html>"))));
            String data = new String(app.resource("/reader/data/" + id + ".json").readAllBytes(), StandardCharsets.UTF_8);
            check(data.contains("Hello friends") && !data.contains("hiddenCode") && !data.contains("Hidden"));
            check(new JSONObject(data).getJSONArray("chapters").getJSONObject(0).getJSONArray("sections").length() > 1);
            byte[] good = catalog(app);
            for (byte[] invalid : new byte[][] {
                    book("Invalid", "../invalid", ""), book("Encrypted", "META-INF/encryption.xml", ""),
                    book("Invalid", null, "<!DOCTYPE html [<!ENTITY x 'unsafe'>]>"), new byte[]{1, 2}
            }) {
                app.addBooks(Edition.ENGLISH, () -> new ByteArrayInputStream(invalid));
                await("error");
                check(java.util.Arrays.equals(good, catalog(app)));
            }
            // The Italian download accepts only the translator's known file.
            byte[] third = book("Third", null, "");
            app.addBooks(Edition.ITALIAN, () -> new ByteArrayInputStream(third));
            await("error");
            check(java.util.Arrays.equals(good, catalog(app)));
            app.close();
            app = new ReaderTransfers(root, EMPTY, null, events::add);
            check("ready".equals(app.status(id)));
            app.remove(id);
            await("removed");
            check("absent".equals(app.status(id)) && "ready".equals(app.status(another)));
            app.remove(another);
            await("removed");
        } finally { app.close(); }
    }

    private static void redirects() throws Exception {
        check(Edition.ENGLISH.allowsRedirect(new URL("https://release-assets.githubusercontent.com/file")));
        check(Edition.ITALIAN.allowsRedirect(new URL("https://files.dl.dropboxusercontent.com/file")));
        for (String invalid : List.of("https://files.dl.dropboxusercontent.com.example.org", "https://www.dropbox.com@localhost",
                "https://localhost@www.dropbox.com", "https://dl.dropboxusercontent.com:9000", "http://www.dropbox.com",
                "https://fakewww.dropbox.com", "https://127.0.0.1", "https://release-assets.githubusercontent.com")) {
            check(!Edition.ITALIAN.allowsRedirect(new URL(invalid)));
        }
    }

    private static void dialogue() throws Exception {
        JSONArray first = ItalianDialogue.roles(List.of("«Buongiorno!» disse Harry.\n\n«Ciao!» rispose Hermione."), 0);
        check(first.length() == 4 && first.getJSONObject(0).getString("role").equals("harry")
                && first.getJSONObject(1).getInt("index") == 1
                && first.getJSONObject(2).getString("role").equals("girl"));
        check(ItalianDialogue.roles(List.of("Una parola «nuova» nella frase."), 0).length() == 0);
        JSONArray next = ItalianDialogue.roles(List.of("«Buongiorno!» disse Hermione.", "«Ciao!» disse Harry.", "«Bene!»"), 2);
        check(next.getJSONObject(0).getString("role").equals("girl"));
    }

    private void series(File root, Edition edition, String epub, String manifest) throws Exception {
        byte[] teacher = Files.readAllBytes(Path.of(manifest));
        for (boolean paired : new boolean[]{false, true}) {
            File folder = new File(root, "books-" + edition.language + paired);
            check(folder.mkdir());
            ReaderTransfers app = new ReaderTransfers(folder, paired ? teacher : EMPTY, null, events::add);
            try {
                app.addBooks(edition, () -> new FileInputStream(epub));
                String first = edition.prefix + 1, second = edition.prefix + 2;
                check(first.equals(await("ready").getString("id")));
                ReaderCatalog local = new ReaderCatalog(folder, catalog(app), null, null);
                ReaderCatalog synced = new ReaderCatalog(folder, teacher, local, "https://192.168.1.10:9443");
                JSONArray books = new JSONObject(new String(synced.bytes, StandardCharsets.UTF_8)).getJSONArray("books");
                int count = 0, pages = 0, total = 0, cues = 0;
                for (int i = 0; i < books.length(); i++) {
                    JSONObject book = books.getJSONObject(i);
                    String id = book.getString("id");
                    if (!id.matches(edition.prefix + "[1-6]")) continue;
                    check(edition.language.equals(book.getString("language")));
                    count++;
                    check(synced.items.get(id).ready() && book.getBoolean("local") && !book.optBoolean("offlineOnly"));
                    String text = new String(app.resource("/reader/data/" + id + ".json").readAllBytes(), StandardCharsets.UTF_8);
                    JSONObject data = new JSONObject(text);
                    if (edition == Edition.ITALIAN) check(data.getString("credit").contains("Cato Philosophus"));
                    JSONArray chapters = data.getJSONArray("chapters");
                    total += chapters.length();
                    for (int j = 0; j < chapters.length(); j++) {
                        JSONArray sections = chapters.getJSONObject(j).getJSONArray("sections");
                        pages += sections.length();
                        for (int k = 0; k < sections.length(); k++) {
                            JSONArray roles = sections.getJSONObject(k).optJSONArray("roles");
                            if (roles != null) cues += roles.length();
                        }
                    }
                }
                check(count == 6 && total == 122);
                if (edition == Edition.ITALIAN) check(pages == 5648 && cues == 25684);
                else check(pages == 4973);
                app.remove(second);
                await("removed");
                check("ready".equals(app.status(first)) && "absent".equals(app.status(second)));
                app.close();
                app = new ReaderTransfers(folder, EMPTY, null, events::add);
                check("ready".equals(app.status(first)) && "absent".equals(app.status(second)));
            } finally { app.close(); }
        }
    }

    private void prince(File root) throws Exception {
        File folder = new File(root, "prince");
        check(folder.mkdir());
        ReaderTransfers app = new ReaderTransfers(folder, EMPTY, null, events::add);
        try {
            app.addBooks(Edition.PRINCE, () -> new ByteArrayInputStream(EMPTY));
            await("error");
            check("absent".equals(app.status("little-prince")));
            app.addBooks(Edition.PRINCE, () -> new FileInputStream("resources/story/little-prince.json"));
            check("little-prince".equals(await("ready").getString("id")));
            app.close();
            app = new ReaderTransfers(folder, EMPTY, null, events::add);
            JSONObject meta = new JSONObject(new String(catalog(app), StandardCharsets.UTF_8))
                    .getJSONArray("books").getJSONObject(0);
            check(meta.getBoolean("local") && meta.getBoolean("offlineOnly") && "it".equals(meta.getString("language")));
            check("0a944df0de1c656156c1d3260c9f69288259e9a63d602b80dbe49d5ad06a1663".equals(meta.getString("pageHash")));
            JSONObject data = new JSONObject(new String(app.resource("/reader/data/little-prince.json").readAllBytes(),
                    StandardCharsets.UTF_8));
            JSONArray chapters = data.getJSONArray("chapters");
            int pages = 0;
            for (int i = 0; i < chapters.length(); i++) pages += chapters.getJSONObject(i).getJSONArray("sections").length();
            check(chapters.length() == 27 && pages == 112);
            String credit = data.getString("credit");
            check(credit.contains("Franco Perini") && credit.contains("CC BY-SA 3.0")
                    && credit.contains("Discussione:Il_piccolo_principe") && credit.contains("images and dedication omitted"));
            app.remove("little-prince");
            await("removed");
            check("absent".equals(app.status("little-prince")));
        } finally { app.close(); }
    }

    private void bilingual(File root, String english, String italian, String manifest) throws Exception {
        File folder = new File(root, "bilingual");
        check(folder.mkdir());
        ReaderTransfers app = new ReaderTransfers(folder, EMPTY, null, events::add);
        try {
            for (Edition edition : List.of(Edition.ENGLISH, Edition.ITALIAN)) {
                app.addBooks(edition, () -> new FileInputStream(edition == Edition.ENGLISH ? english : italian));
                check((edition.prefix + "1").equals(await("ready").getString("id")));
            }
            app.close();
            app = new ReaderTransfers(folder, EMPTY, null, events::add);
            ReaderCatalog local = new ReaderCatalog(folder, catalog(app), null, null);
            check(local.items.size() == 12);
            byte[] teacher = Files.readAllBytes(Path.of(manifest));
            ReaderCatalog synced = new ReaderCatalog(folder, teacher, local, "https://192.168.1.10:9443");
            for (Edition edition : List.of(Edition.ENGLISH, Edition.ITALIAN)) for (int i = 1; i <= 6; i++) {
                String id = edition.prefix + i;
                check("ready".equals(app.status(id)) && synced.items.get(id).ready());
            }
            app.remove("hpmor-1");
            await("removed");
            check("ready".equals(app.status("hpmor-en-1")) && "absent".equals(app.status("hpmor-1")));
        } finally { app.close(); }
    }

    public static void main(String[] args) throws Exception {
        Path root = Files.createTempDirectory("parliamo-books-");
        try {
            EpubBooksTest test = new EpubBooksTest();
            redirects();
            dialogue();
            test.privateCopy(root.toFile());
            test.prince(root.toFile());
            if (args.length >= 2) test.series(root.toFile(), Edition.ENGLISH, args[0], args[1]);
            if (args.length == 3) {
                test.series(root.toFile(), Edition.ITALIAN, args[2], args[1]);
                test.bilingual(root.toFile(), args[0], args[2], args[1]);
            }
            System.out.println("EPUB reader checks passed.");
        } finally {
            try (var files = Files.walk(root)) {
                files.sorted(Comparator.reverseOrder()).forEach(path -> path.toFile().delete());
            }
        }
    }
}
