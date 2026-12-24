package org.parliamo.reader;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import org.xml.sax.Attributes;
import org.xml.sax.InputSource;
import org.xml.sax.SAXException;
import org.xml.sax.helpers.DefaultHandler;

import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.StringReader;
import java.net.URI;
import java.net.URL;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Enumeration;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

import javax.net.ssl.HttpsURLConnection;
import javax.xml.parsers.ParserConfigurationException;
import javax.xml.parsers.SAXParserFactory;

/** Offline English reading. Parse only the text of the selected EPUB, never render its HTML. */
final class EnglishBooks {
    // Same pinned publisher edition and chapter ranges as teacher/reader_english.py.
    static final String EDITION = "https://github.com/hpmor-book/hpmor/releases/download/v1.2.16/hpmor.epub";
    static final String HASH = "b6348d9da75daf22cba35e72d29d011d81537e50cbbd38e2a2f888a8109a7051";
    static final int SIZE = 1726610;
    private static final String[] TITLES = {
            "Harry Potter and the Methods of Rationality", "Harry Potter and the Legion of Chaos",
            "Harry Potter and the Deathly Shadows", "Harry Potter and the Call of the Phoenix",
            "Harry Potter and the Last Enemy", "Harry Potter and the Philosopher’s Stone"};
    private static final int[] FIRST = {1, 22, 38, 65, 86, 100, 123};
    private static final int MB = 1024 * 1024;

    interface Source { InputStream open() throws IOException; }

    static class Book {
        final JSONObject metadata;
        final byte[] data;

        Book(String id, String title, String author, String credit, int start, List<Chapter> chapters)
                throws JSONException, IOException {
            JSONArray result = new JSONArray();
            MessageDigest pages = digest();
            int number = 0;
            for (Chapter chapter : chapters) {
                JSONArray parts = new JSONArray();
                int original = start + number++;
                for (String page : split(chapter.text)) {
                    pages.update(page.getBytes(StandardCharsets.UTF_8));
                    pages.update((byte) 0);
                    JSONObject item = new JSONObject().put("id", "c" + number + "-s" + (parts.length() + 1))
                            .put("text", page);
                    JSONArray roles = roles(page);
                    if (roles.length() > 0) item.put("roles", roles);
                    parts.put(item);
                }
                check(parts.length() > 0);
                result.put(new JSONObject().put("number", number).put("original_number", original)
                        .put("title", chapter.title).put("sections", parts));
            }
            check(number > 0);
            data = new JSONObject().put("id", id).put("credit", credit).put("chapters", result)
                    .toString().getBytes(StandardCharsets.UTF_8);
            check(data.length <= 16 * MB);
            metadata = new JSONObject().put("id", id).put("title", title).put("author", author)
                    .put("language", "en").put("first_chapter", start).put("chapter_count", number)
                    .put("sha256", hex(digest().digest(data))).put("pageHash", hex(pages.digest()))
                    .put("size", data.length).put("episodes", new JSONArray()).put("local", true)
                    .put("offlineOnly", true);
        }
    }

    private static void check(boolean ok) throws IOException {
        if (!ok) throw new IOException("Missing, unsupported or oversized EPUB data");
    }

    private static String hex(byte[] bytes) {
        StringBuilder text = new StringBuilder(64);
        for (byte b : bytes) text.append(String.format(Locale.ROOT, "%02x", b & 255));
        return text.toString();
    }

    private static MessageDigest digest() {
        try { return MessageDigest.getInstance("SHA-256"); }
        catch (NoSuchAlgorithmException invalid) { throw new IllegalStateException(invalid); }
    }

    // Only the explicit download button reaches GitHub. No URLs come from books or intents.
    private static String fetch(File dest) throws IOException {
        URL url = new URL(EDITION);
        for (int i = 0; i < 2; i++) {
            HttpsURLConnection http = (HttpsURLConnection) url.openConnection();
            try {
                http.setConnectTimeout(12000);
                http.setReadTimeout(30000);
                http.setUseCaches(false);
                http.setInstanceFollowRedirects(false);
                http.setRequestProperty("Accept-Encoding", "identity");
                int code = http.getResponseCode();
                if (code == 200) {
                    check(http.getContentLengthLong() < 0 || http.getContentLengthLong() == SIZE);
                    String hash = copy(http.getInputStream(), dest, SIZE);
                    check(dest.length() == SIZE && HASH.equals(hash));
                    return hash;
                }
                String location = http.getHeaderField("Location");
                check(i == 0 && (code == 302 || code == 307) && location != null
                        && location.startsWith("https://release-assets.githubusercontent.com/"));
                url = new URL(location);
            } finally { http.disconnect(); }
        }
        throw new IOException("Edition unavailable");
    }

    private static String copy(InputStream stream, File dest, long limit) throws IOException {
        check(stream != null);
        MessageDigest sha = digest();
        try (InputStream input = stream; OutputStream output = Files.newOutputStream(dest.toPath())) {
            byte[] buffer = new byte[32768];
            long total = 0;
            for (int n; (n = input.read(buffer)) != -1;) {
                total += n;
                check(total <= limit && !Thread.currentThread().isInterrupted());
                sha.update(buffer, 0, n);
                output.write(buffer, 0, n);
            }
        }
        return hex(sha.digest());
    }

    static List<Book> load(File storage, Source local) throws IOException, JSONException {
        File epub = File.createTempFile("reader-", ".part", storage);
        try {
            String hash = local == null ? fetch(epub) : copy(local.open(), epub, 32L * MB);
            try (ZipFile zip = new ZipFile(epub)) {
                EnglishBooks parser = new EnglishBooks(zip);
                return HASH.equals(hash) ? parser.series() : Arrays.asList(parser.single(hash));
            }
        } finally { epub.delete(); }
    }

    private final ZipFile zip;
    private int budget = 12 * MB;
    private int characters;
    private final SAXParserFactory factory = SAXParserFactory.newInstance();

    private EnglishBooks(ZipFile zip) throws IOException {
        this.zip = zip;
        factory.setNamespaceAware(true);
        check(zip.size() <= 3000 && zip.getEntry("META-INF/encryption.xml") == null);
        Set<String> names = new HashSet<>();
        for (Enumeration<? extends ZipEntry> files = zip.entries(); files.hasMoreElements();) {
            String name = files.nextElement().getName();
            check(names.add(name) && !name.startsWith("/") && !name.contains("\\")
                    && !name.contains(":") && !Arrays.asList(name.split("/")).contains(".."));
        }
        check("application/epub+zip".equals(document("mimetype").trim()));
    }

    private String document(String name) throws IOException {
        ZipEntry entry = zip.getEntry(name);
        check(entry != null && !entry.isDirectory() && entry.getSize() > 0
                && entry.getSize() <= Math.min(2 * MB, budget));
        try (InputStream input = zip.getInputStream(entry)) {
            byte[] bytes = ReaderTransfers.read(input, (int) entry.getSize());
            budget -= bytes.length;
            check(bytes.length == entry.getSize());
            return StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes)).toString();
        }
    }

    private void parse(String name, DefaultHandler handler) throws IOException {
        check(!Thread.currentThread().isInterrupted());
        String xml = document(name);
        if (xml.startsWith("\ufeff")) xml = xml.substring(1);
        // Keep ordinary XHTML declarations without ever resolving a DTD or custom entity.
        xml = xml.replaceFirst("<!DOCTYPE\\s+html[^>\\[]*>", "");
        check(!xml.contains("<!DOCTYPE") && !xml.contains("<!ENTITY") && xml.indexOf('\0') == -1);
        xml = xml.replace("&nbsp;", "&#160;").replace("&ndash;", "&#8211;").replace("&mdash;", "&#8212;");
        try {
            factory.newSAXParser().parse(new InputSource(new StringReader(xml)), handler);
        } catch (ParserConfigurationException | SAXException invalid) {
            throw new IOException("Unsupported EPUB markup", invalid);
        }
    }

    // The pinned EPUB has a volume heading at 102 and a separate exam page
    // inside chapter 113. Keep the same numbering used by the podcast index.
    private List<Book> series() throws IOException, JSONException {
        List<Chapter> chapters = new ArrayList<>();
        for (int i = 3; i <= 126; i++) {
            if (i == 102) continue;
            Chapter chapter = chapter(String.format(Locale.ROOT, "hpmor_split_%03d.html", i), true);
            String prefix = (chapters.size() + 1) + ". ";
            check(chapter.title.startsWith(prefix));
            chapter.title = chapter.title.substring(prefix.length());
            chapters.add(chapter);
        }
        Chapter exam = chapters.remove(113);
        chapters.get(112).title = exam.title;
        chapters.get(112).text += "\n\n" + exam.text;
        List<Book> books = new ArrayList<>();
        for (int i = 0; i < TITLES.length; i++) {
            Book book = new Book("hpmor-en-" + (i + 1), TITLES[i], "Eliezer Yudkowsky",
                    "Eliezer Yudkowsky · hpmor.com · English edition 1.2.16", FIRST[i],
                    chapters.subList(FIRST[i] - 1, FIRST[i + 1] - 1));
            book.metadata.put("series", TITLES[0]).put("volume", i + 1);
            books.add(book);
        }
        return books;
    }

    private static class Package extends DefaultHandler {
        String opf;
        final Map<String, String> files = new HashMap<>();
        final List<String> spine = new ArrayList<>();
        final StringBuilder title = new StringBuilder(), author = new StringBuilder();
        StringBuilder field;

        @Override public void startElement(String uri, String name, String qname, Attributes attrs)
                throws SAXException {
            if ("rootfile".equals(name) && opf == null) opf = attrs.getValue("full-path");
            if ("title".equals(name) && title.length() == 0) field = title;
            if ("creator".equals(name) && author.length() == 0) field = author;
            if ("item".equals(name) && "application/xhtml+xml".equals(attrs.getValue("media-type"))) {
                String href = attrs.getValue("href");
                if (href == null || files.put(attrs.getValue("id"), href) != null)
                    throw new SAXException("Invalid spine resource");
            }
            if ("itemref".equals(name) && !"no".equals(attrs.getValue("linear"))) {
                if (spine.size() == 1000) throw new SAXException("Too many sections");
                spine.add(attrs.getValue("idref"));
            }
        }

        @Override public void characters(char[] ch, int start, int count) {
            if (field != null) field.append(ch, start, count);
        }

        @Override public void endElement(String uri, String name, String qname) { field = null; }
    }

    private Book single(String hash) throws IOException, JSONException {
        Package info = new Package();
        parse("META-INF/container.xml", info);
        check(info.opf != null);
        parse(info.opf, info);
        String title = clean(info.title), author = clean(info.author);
        check(!title.isEmpty() && title.length() <= 512 && author.length() <= 512);
        List<Chapter> chapters = new ArrayList<>();
        String base = info.opf.substring(0, info.opf.lastIndexOf('/') + 1);
        for (String id : info.spine) {
            String href = info.files.get(id);
            if (href == null) continue;
            URI link = URI.create(href);
            check(!link.isAbsolute() && link.getAuthority() == null && !link.getPath().startsWith("/"));
            String path = new File(base + link.getPath()).toPath().normalize().toString();
            Chapter chapter = chapter(path, false);
            if (chapter.text.isEmpty()) continue;
            if (chapter.title.isEmpty()) chapter.title = "Chapter " + (chapters.size() + 1);
            chapters.add(chapter);
        }
        return new Book("local-epub-" + hash, title, author, title + " · " + author, 1, chapters);
    }

    private static final Set<String> BLOCKS = new HashSet<>(Arrays.asList("p", "div", "section", "article",
            "blockquote", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "table", "tr", "hr"));
    private static final Set<String> OMIT = new HashSet<>(Arrays.asList("head", "script", "style", "nav", "svg"));

    private static final class Chapter extends DefaultHandler {
        String title = "", text;
        final boolean pinned;
        final StringBuilder body = new StringBuilder(), heading = new StringBuilder();
        int depth, skip, capture;
        boolean inside;

        Chapter(boolean pinned) { this.pinned = pinned; }

        @Override public void startElement(String uri, String name, String qname, Attributes attrs)
                throws SAXException {
            if (++depth > 96) throw new SAXException("Too much nesting");
            if (name.equals("body")) inside = true;
            if (!inside || skip != 0) return;
            if ((name.equals("h2") || !pinned && name.equals("h1")) && heading.length() == 0) capture = depth;
            if (OMIT.contains(name) || pinned && (name.equals("h1") || name.equals("h2"))) skip = depth;
            else if (BLOCKS.contains(name)) body.append("\n\n");
            else if ("br".equals(name)) body.append('\n');
        }

        @Override public void characters(char[] ch, int start, int count) {
            if (capture != 0) heading.append(ch, start, count);
            if (inside && skip == 0) body.append(ch, start, count);
        }

        @Override public void endElement(String uri, String name, String qname) {
            if (skip == depth) skip = 0;
            else if (inside && skip == 0 && BLOCKS.contains(name)) body.append("\n\n");
            if (name.equals("td")) body.append(' ');
            if (name.equals("body")) inside = false;
            if (capture == depth) capture = 0;
            depth--;
        }
    }

    private Chapter chapter(String path, boolean pinned) throws IOException {
        Chapter chapter = new Chapter(pinned);
        parse(path, chapter);
        chapter.title = clean(chapter.heading);
        chapter.text = clean(chapter.body).replace("\u00ad", "");
        characters += chapter.text.length();
        check(characters <= 5 * MB && chapter.title.length() <= 1024);
        chapter.body.setLength(0);
        return chapter;
    }

    private static final Pattern BREAK = Pattern.compile("\\n\\s*\\n");
    private static final Pattern SPACE = Pattern.compile("[\\p{Z}\\s\\u0085]+");
    private static final Pattern END = Pattern.compile("[.!?…][»”’\"']? ");

    private static String clean(CharSequence raw) {
        StringBuilder result = new StringBuilder();
        for (String p : BREAK.split(raw)) {
            p = SPACE.matcher(p).replaceAll(" ").trim();
            if (!p.isEmpty()) {
                if (result.length() > 0) result.append("\n\n");
                result.append(p);
            }
        }
        return result.toString();
    }

    // Same 900-character, paragraph-aware pagination as teacher.story.split_sections.
    private static List<String> split(String text) {
        List<String> result = new ArrayList<>();
        String pending = "";
        for (String p : text.split("\n\n")) {
            int from = 0;
            while (p.length() - from > 900) {
                if (!pending.isEmpty()) result.add(pending);
                pending = "";
                Matcher boundaries = END.matcher(p).region(from, from + 900);
                int cut = p.lastIndexOf(' ', from + 899);
                while (boundaries.find()) cut = boundaries.end();
                if (cut < from + 300) cut = p.lastIndexOf(' ', from + 900);
                if (cut <= from) {
                    cut = from + 900;
                    if (Character.isLowSurrogate(p.charAt(cut))) cut--;
                }
                result.add(p.substring(from, cut).trim());
                from = cut + (p.charAt(cut) == ' ' ? 1 : 0);
            }
            String rest = p.substring(from).trim();
            String both = pending.isEmpty() ? rest : pending + "\n\n" + rest;
            if (both.length() > 900) {
                result.add(pending);
                pending = rest;
            } else pending = both;
        }
        if (!pending.isEmpty()) result.add(pending);
        return result;
    }

    // Offline speech uses the same word-index cues as imported teacher books.
    private static final Pattern QUOTE = Pattern.compile("(?<!\\S)“[^”]*(?:”\\S*|$)");
    private static final Pattern NAME = Pattern.compile("\\b(Harry|Hermione|Granger|Draco|Ron|McGonagall|Petunia|Lily|Mrs|Michael|Quirrell|Dumbledore|Mr|Hagrid|Snape)\\b");
    private static final Pattern WORD = Pattern.compile("\\S+");

    private static JSONArray roles(String page) throws JSONException {
        JSONArray cues = new JSONArray();
        Matcher quotes = QUOTE.matcher(page), words = WORD.matcher(page);
        int index = 0;
        boolean more = words.find();
        while (quotes.find()) {
            while (more && words.start() < quotes.start()) { index++; more = words.find(); }
            Matcher subject = NAME.matcher(page).region(quotes.end(), Math.min(page.length(), quotes.end() + 75));
            String role = "man";
            if (subject.find()) {
                String name = subject.group();
                if ("Harry".equals(name)) role = "harry";
                else if (name.equals("Hermione") || name.equals("Granger")) role = "girl";
                else if (name.equals("Ron") || name.equals("Draco")) role = "boy";
                else if (name.matches("McGonagall|Petunia|Lily|Mrs")) role = "woman";
            }
            cues.put(new JSONObject().put("index", index).put("role", role));
            while (more && words.start() < quotes.end()) { index++; more = words.find(); }
            if (more) cues.put(new JSONObject().put("index", index).put("role", "narrator"));
        }
        return cues;
    }
}
