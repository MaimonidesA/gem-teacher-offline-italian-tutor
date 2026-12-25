package org.parliamo.reader;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Italian HPMOR voice changes, in the teacher's whitespace-token coordinates. */
final class ItalianDialogue {
    private static final Pattern QUOTE = Pattern.compile("(?<!\\S)«[^«»]*(?:»\\S*|$)");
    private static final Pattern WORD = Pattern.compile("\\S+");
    private static final Pattern SPEAKER = Pattern.compile("\\b(?:(Harry)|"
            + "(Hermione|Granger|Daphne|Tracey|Susan|Hannah|Lavanda|Padma|Parvati|Ginny|ragazza)|"
            + "(Petunia|madre|McGonagall|Minerva|Lily|Bellatrix|Pomfrey|professoressa|signora|donna|lei)|"
            + "(Draco|Ron|Neville|Fred|George|ragazzo)|"
            + "(Michael|padre|Quirrell|Silente|Dumbledore|Snape|Piton|Hagrid|Lucius|"
            + "Voldemort|Moody|Sirius|professore|preside|signor|uomo|lui))\\b", Pattern.CASE_INSENSITIVE);
    private static final String[] ROLES = {"harry", "girl", "woman", "boy", "man"};
    private static final Pattern SAID = Pattern.compile("\\b(?:disse(?:ro)?|chiese|rispose|ripeté|replicò|fece|esclamò|"
            + "sussurrò|continuò|riprese|mormorò|aggiunse|osservò|affermò|gridò|annunciò)\\b", Pattern.CASE_INSENSITIVE);
    private static final Pattern CONTINUE = Pattern.compile("\\b(?:continuò|riprese|aggiunse)\\b");
    private static final Pattern END = Pattern.compile("[«.!?]");
    private final JSONArray cues = new JSONArray();
    private int index;
    private String previous;

    private static void remember(List<String> pair, String role) {
        if (!pair.isEmpty() && pair.get(pair.size() - 1).equals(role)) return;
        if (pair.size() == 2) pair.remove(0);
        pair.add(role);
    }

    private static String subject(String text) {
        Matcher person = SPEAKER.matcher(text);
        if (person.find()) for (int i = 0; i < ROLES.length; i++) {
            if (person.start(i + 1) >= 0) return ROLES[i];
        }
        return null;
    }

    private static String speaker(String line, Matcher quote, List<String> pair) {
        String after = line.substring(quote.end(), Math.min(quote.end() + 80, line.length()));
        Matcher end = END.matcher(after);
        if (end.find()) after = after.substring(0, end.start());
        String role = SAID.matcher(after).find() ? subject(after) : null;
        if (role != null) return role;
        role = subject(line.substring(line.lastIndexOf('»', quote.start()) + 1, quote.start()));
        if (role != null) return role;
        String speech = quote.group();
        if (speech.startsWith("«Mamma") || speech.startsWith("«Papà")) return "harry";
        if (!pair.isEmpty() && (speech.startsWith("«E ") || CONTINUE.matcher(after).find()))
            return pair.get(pair.size() - 1);
        if (pair.size() == 2) return pair.get(0);
        return pair.contains("harry") ? "woman" : "harry";
    }

    private static boolean spoken(String text) {
        for (int i = 0; i < text.length(); i++) if (Character.isLetterOrDigit(text.charAt(i))) return true;
        return false;
    }

    private static boolean nextQuote(Matcher quote) {
        while (quote.find()) if (spoken(quote.group())) return true;
        return false;
    }

    private void fragment(String text, String role) throws JSONException {
        if (!role.equals(previous) && spoken(text)) {
            cues.put(new JSONObject().put("index", index).put("role", role));
            previous = role;
        }
        Matcher words = WORD.matcher(text);
        while (words.find()) index++;
    }

    // Mirror teacher.italian_dialogue's two-page context for unattributed
    // exchanges. An isolated quoted word in the middle of prose stays narrated.
    static JSONArray roles(List<String> pages, int page) throws JSONException {
        ItalianDialogue result = new ItalianDialogue();
        if (!pages.get(page).contains("«")) return result.cues;
        List<String> carry = new ArrayList<>(2);
        for (int n = Math.max(0, page - 2); n <= page; n++) {
            String text = pages.get(n);
            if (!text.contains("«")) { carry.clear(); continue; }
            List<String> pair = new ArrayList<>(carry);
            for (String line : text.split("\n\n")) {
                Matcher quote = QUOTE.matcher(line);
                boolean dialogue = nextQuote(quote);
                if (dialogue && quote.start() > 0 && !SAID.matcher(line).find()) {
                    String prefix = line.substring(0, quote.start()).trim();
                    dialogue = !prefix.isEmpty() && ".:?!".indexOf(prefix.charAt(prefix.length() - 1)) >= 0;
                }
                int start = 0;
                if (dialogue) {
                    String role = speaker(line, quote, pair);
                    remember(pair, role);
                    remember(carry, role);
                    if (n != page) continue;
                    do {
                        result.fragment(line.substring(start, quote.start()), "narrator");
                        result.fragment(quote.group(), role);
                        start = quote.end();
                    } while (nextQuote(quote));
                } else pair.clear();
                if (n == page) result.fragment(line.substring(start), "narrator");
            }
        }
        return result.cues.length() == 1 && "narrator".equals(result.previous) ? new JSONArray() : result.cues;
    }
}
