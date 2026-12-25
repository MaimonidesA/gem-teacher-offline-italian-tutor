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

/** Offline English and Italian reading. Parse only the text of the selected EPUB, never render its HTML. */
final class EpubBooks {
    // Keep these pinned editions and shared chapter ranges in sync with
    // teacher/reader_english.py, teacher/hpmor.py and scripts/install_hpmor.py.
    private static final String ITALIAN_SERIES = "Harry Potter e i metodi della razionalità";
    enum Edition {
        ENGLISH("en", "hpmor-en-", "https://github.com/hpmor-book/hpmor/releases/download/v1.2.16/hpmor.epub",
                "b6348d9da75daf22cba35e72d29d011d81537e50cbbd38e2a2f888a8109a7051", 1726610,
                "Eliezer Yudkowsky · hpmor.com · English edition 1.2.16",
                "Harry Potter and the Methods of Rationality", "Harry Potter and the Legion of Chaos",
                "Harry Potter and the Deathly Shadows", "Harry Potter and the Call of the Phoenix",
                "Harry Potter and the Last Enemy", "Harry Potter and the Philosopher’s Stone"),
        ITALIAN("it", "hpmor-", "https://www.dropbox.com/s/ua4ueqj4x6f50lx/"
                + "Harry_Potter_e_i_metodi_della_razionalit%C3%A0-volume_unico.epub?dl=1",
                "3fce271443ea9719ec69aa909cd9a5b588f5ba54df962ecee7de28632fe743ae", 1840448,
                "Harry Potter © 1997 Joanne Rowling · Harry Potter and the Methods of Rationality "
                + "© 2010–2015 Eliezer Yudkowsky · Traduzione italiana © 2013–2015 Cato Philosophus · "
                + "https://sites.google.com/site/hpeimdr/ · CC BY-SA 3.0 "
                + "https://creativecommons.org/licenses/by-sa/3.0/ · Testo suddiviso in pagine, senza note e illustrazioni.",
                "I metodi della razionalità", "La Legione del Caos", "Le Ombre della Morte",
                "Il Richiamo della Fenice", "Il Nemico finale", "La Pietra filosofale"),
        // Only retrieve this specific attributed edition when the reader requests it.
        PRINCE("it", "little-prince", "https://raw.githubusercontent.com/MaimonidesA/"
                + "gem-teacher-offline-italian-tutor/2473e86707d095bbeb69494e8c8f2a298803eeb6/"
                + "resources/story/little-prince.json",
                "675c0217a60901a6d592e9b65ca87e60ca88ea3c422895c2068573ab741ad1b9", 92797, "",
                "Il piccolo principe");

        final String language, prefix, url, hash, credit;
        final String[] titles;
        final int size;

        Edition(String language, String prefix, String url, String hash, int size, String credit, String... titles) {
            this.language = language;
            this.prefix = prefix;
            this.url = url;
            this.hash = hash;
            this.size = size;
            this.credit = credit;
            this.titles = titles;
        }

        boolean allowsRedirect(URL to) {
            if (!"https".equals(to.getProtocol()) || to.getUserInfo() != null || to.getPort() != -1) return false;
            String host = to.getHost().toLowerCase(Locale.ROOT);
            if (this == ENGLISH) return "release-assets.githubusercontent.com".equals(host);
            return this == ITALIAN && ("www.dropbox.com".equals(host) || "dl.dropboxusercontent.com".equals(host)
                    || host.endsWith(".dl.dropboxusercontent.com"));
        }
    }

    private static final int[] FIRST = {1, 22, 38, 65, 86, 100, 123};
    private static final int MB = 1024 * 1024;

    interface Source { InputStream open() throws IOException; }

    static class Book {
        final JSONObject metadata;
        final byte[] data;

        Book(Edition edition, String id, String title, String author, String credit, int start, List<Chapter> chapters)
                throws JSONException, IOException {
            JSONArray result = new JSONArray();
            MessageDigest pages = digest();
            int number = 0;
            for (Chapter chapter : chapters) {
                JSONArray parts = new JSONArray();
                int original = start + number++;
                List<String> chapterPages = split(chapter.text);
                for (String page : chapterPages) {
                    pages.update(page.getBytes(StandardCharsets.UTF_8));
                    pages.update((byte) 0);
                    JSONObject item = new JSONObject().put("id", "c" + number + "-s" + (parts.length() + 1))
                            .put("text", page);
                    if (edition != Edition.PRINCE) {
                        JSONArray roles = edition == Edition.ITALIAN
                                ? ItalianDialogue.roles(chapterPages, parts.length()) : roles(page);
                        if (roles.length() > 0) item.put("roles", roles);
                    }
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
                    .put("language", edition.language).put("first_chapter", start).put("chapter_count", number)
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

    // Only the explicit download buttons reach the edition hosts. No URLs come from books or intents.
    private static String fetch(File dest, Edition edition) throws IOException {
        URL url = new URL(edition.url);
        for (int i = 0; i < 5; i++) {
            HttpsURLConnection http = (HttpsURLConnection) url.openConnection();
            try {
                http.setConnectTimeout(12000);
                http.setReadTimeout(30000);
                http.setUseCaches(false);
                http.setInstanceFollowRedirects(false);
                http.setRequestProperty("Accept-Encoding", "identity");
                int code = http.getResponseCode();
                if (code == 200) {
                    check(http.getContentLengthLong() < 0 || http.getContentLengthLong() == edition.size);
                    String hash = copy(http.getInputStream(), dest, edition.size);
                    check(dest.length() == edition.size && edition.hash.equals(hash));
                    return hash;
                }
                String location = http.getHeaderField("Location");
                check((code == 301 || code == 302 || code == 303 || code == 307 || code == 308) && location != null);
                url = new URL(url, location);
                check(edition.allowsRedirect(url));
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

    static List<Book> load(File storage, Edition edition, Source local) throws IOException, JSONException {
        File file = File.createTempFile("reader-", ".part", storage);
        try {
            String hash = local == null ? fetch(file, edition) : copy(local.open(), file, 32L * MB);
            if (edition == Edition.PRINCE) {
                check(file.length() == edition.size && edition.hash.equals(hash));
                return Arrays.asList(prince(file));
            }
            try (ZipFile zip = new ZipFile(file)) {
                EpubBooks parser = new EpubBooks(zip);
                if (edition.hash.equals(hash)) return parser.series(edition);
                check(local != null && edition == Edition.ENGLISH);
                return Arrays.asList(parser.single(hash));
            }
        } finally { file.delete(); }
    }

    // The local teacher supplies these lesson headings separately from the Perini text.
    private static Book prince(File file) throws IOException, JSONException {
        String[] headings = {"Disegni e sguardi", "L’incontro nel deserto", "Da dove vieni?", "Il pianeta e i numeri",
                "I baobab", "I tramonti", "Le spine e ciò che conta", "La rosa", "La partenza", "Il re",
                "Il vanitoso", "Il bevitore", "L’uomo d’affari", "Il lampionaio", "Il geografo", "La Terra",
                "Il serpente", "Il fiore del deserto", "L’eco", "Il giardino di rose", "La volpe", "Il controllore",
                "Il mercante", "Cercare insieme", "L’acqua e l’attesa", "L’addio", "Guardare le stelle"};
        JSONObject book = new JSONObject(new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8));
        JSONObject source = book.getJSONObject("source");
        JSONArray contents = book.getJSONArray("chapters");
        Edition edition = Edition.PRINCE;
        check(edition.prefix.equals(book.getString("book_id")) && edition.language.equals(book.getString("language"))
                && contents.length() == headings.length);
        List<Chapter> chapters = new ArrayList<>();
        for (int i = 0; i < contents.length(); i++) {
            JSONObject item = contents.getJSONObject(i);
            check(item.getInt("number") == i + 1);
            Chapter chapter = new Chapter(edition);
            chapter.title = headings[i];
            chapter.text = clean(item.getString("text"));
            chapters.add(chapter);
        }
        List<String> credit = new ArrayList<>();
        for (String key : new String[]{"title", "author", "translator", "rights", "license_url", "url",
                "permission_url", "changes", "notice"}) credit.add(source.getString(key));
        return new Book(edition, edition.prefix, edition.titles[0], source.getString("author"),
                String.join(" · ", credit), 1, chapters);
    }

    private final ZipFile zip;
    private int budget = 12 * MB;
    private int characters;
    private final SAXParserFactory factory = SAXParserFactory.newInstance();

    private EpubBooks(ZipFile zip) throws IOException {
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
        // Repair the pinned Calibre export's duplicate attribute before SAX parsing.
        if (handler instanceof Chapter && ((Chapter) handler).edition == Edition.ITALIAN)
            xml = xml.replace("class=\"versalitas\" class=\"calibre3\"", "class=\"versalitas\"");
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
    private List<Chapter> englishChapters() throws IOException {
        List<Chapter> chapters = new ArrayList<>();
        for (int i = 3; i <= 126; i++) {
            if (i == 102) continue;
            Chapter chapter = chapter(String.format(Locale.ROOT, "hpmor_split_%03d.html", i), Edition.ENGLISH);
            String prefix = (chapters.size() + 1) + ". ";
            check(chapter.title.startsWith(prefix));
            chapter.title = chapter.title.substring(prefix.length());
            chapters.add(chapter);
        }
        Chapter exam = chapters.remove(113);
        chapters.get(112).title = exam.title;
        chapters.get(112).text += "\n\n" + exam.text;
        return chapters;
    }

    private static final Pattern ROMAN = Pattern.compile("\\b(parte|conseguenze) ([ivx]+)\\b");

    // The Italian omnibus has volume dividers and two chapters spread over
    // several files. Follow chapter anchors, then remove the final credits.
    private List<Chapter> italianChapters() throws IOException {
        List<Chapter> chapters = new ArrayList<>();
        for (int i = 3; i <= 146; i++) {
            Chapter piece = chapter(String.format(Locale.ROOT, "ENG_hpmor_perEpub_split_%03d.html", i), Edition.ITALIAN);
            if (piece.anchor != null) {
                String number = Integer.toString(chapters.size() + 1);
                check(piece.anchor.equals("toc-Chapter-" + number) && piece.title.startsWith(number + " "));
                Matcher suffix = ROMAN.matcher(piece.title.substring(number.length() + 1));
                StringBuffer title = new StringBuffer();
                while (suffix.find()) suffix.appendReplacement(title,
                        suffix.group(1) + " " + suffix.group(2).toUpperCase(Locale.ROOT));
                piece.title = suffix.appendTail(title).toString();
                chapters.add(piece);
            } else if (!piece.text.isEmpty()) {
                check(chapters.size() == 11 || chapters.size() == 64);
                chapters.get(chapters.size() - 1).text += "\n\n" + piece.text;
            }
        }
        check(chapters.size() == 122);
        Chapter last = chapters.get(121);
        int end = last.text.indexOf("\n\nQuesta è la fine di " + ITALIAN_SERIES + ".");
        check(end > 0);
        last.text = last.text.substring(0, end);
        return chapters;
    }

    private List<Book> series(Edition edition) throws IOException, JSONException {
        List<Chapter> chapters = edition == Edition.ITALIAN ? italianChapters() : englishChapters();
        List<Book> books = new ArrayList<>();
        for (int i = 0; i < edition.titles.length; i++) {
            Book book = new Book(edition, edition.prefix + (i + 1), edition.titles[i], "Eliezer Yudkowsky",
                    edition.credit, FIRST[i], chapters.subList(FIRST[i] - 1, FIRST[i + 1] - 1));
            String series = edition == Edition.ITALIAN ? ITALIAN_SERIES : edition.titles[0];
            book.metadata.put("series", series).put("volume", i + 1);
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
            Chapter chapter = chapter(path, null);
            if (chapter.text.isEmpty()) continue;
            if (chapter.title.isEmpty()) chapter.title = "Chapter " + (chapters.size() + 1);
            chapters.add(chapter);
        }
        return new Book(Edition.ENGLISH, "local-epub-" + hash, title, author, title + " · " + author, 1, chapters);
    }

    private static final Set<String> BLOCKS = new HashSet<>(Arrays.asList("p", "div", "section", "article",
            "blockquote", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "table", "tr", "hr"));
    private static final Set<String> OMIT = new HashSet<>(Arrays.asList("head", "script", "style", "nav", "svg"));

    private static final class Chapter extends DefaultHandler {
        private static final Pattern TRANSLATOR_NOTE = Pattern.compile("[\\p{Z}\\s]*\\[([A-Z])\\][\\p{Z}\\s]*\\[\\1\\]");
        String title = "", text, anchor;
        final Edition edition;
        final int[] spanStart = new int[97];
        final StringBuilder body = new StringBuilder(), heading = new StringBuilder();
        int depth, skip, capture;
        boolean inside;

        Chapter(Edition edition) { this.edition = edition; }

        @Override public void startElement(String uri, String name, String qname, Attributes attrs)
                throws SAXException {
            if (++depth > 96) throw new SAXException("Too much nesting");
            if (name.equals("body")) inside = true;
            if (edition == Edition.ITALIAN && capture != 0 && name.equals("a") && anchor == null)
                anchor = attrs.getValue("id");
            if (!inside || skip != 0) return;
            boolean h1 = name.equals("h1"), h2 = name.equals("h2");
            if (edition == Edition.ITALIAN && name.equals("span")) spanStart[depth] = body.length();
            if ((h1 && edition != Edition.ENGLISH || h2 && edition != Edition.ITALIAN)
                    && heading.length() == 0) capture = depth;
            if (OMIT.contains(name) || edition == Edition.ENGLISH && (h1 || h2)
                    || edition == Edition.ITALIAN && h1) skip = depth;
            else if (BLOCKS.contains(name)) body.append("\n\n");
            else if ("br".equals(name)) body.append('\n');
        }

        @Override public void characters(char[] ch, int start, int count) {
            if (capture != 0) heading.append(ch, start, count);
            if (inside && skip == 0) body.append(ch, start, count);
        }

        @Override public void endElement(String uri, String name, String qname) {
            // The translator's nested reference repeats its bracketed letter.
            if (edition == Edition.ITALIAN && inside && skip == 0 && name.equals("span")
                    && TRANSLATOR_NOTE.matcher(body).region(spanStart[depth], body.length()).lookingAt())
                body.setLength(spanStart[depth]);
            if (skip == depth) skip = 0;
            else if (inside && skip == 0 && BLOCKS.contains(name)) body.append("\n\n");
            if (name.equals("td")) body.append(' ');
            if (name.equals("body")) inside = false;
            if (capture == depth) capture = 0;
            depth--;
        }
    }

    private Chapter chapter(String path, Edition edition) throws IOException {
        Chapter chapter = new Chapter(edition);
        parse(path, chapter);
        chapter.title = clean(chapter.heading);
        chapter.text = clean(chapter.body).replace("\u00ad", "");
        characters += chapter.text.length();
        check(characters <= 5 * MB && chapter.title.length() <= 1024);
        chapter.body.setLength(0);
        chapter.body.trimToSize();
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
