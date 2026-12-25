package org.parliamo.reader;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.Toast;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/** The WebView runs signed app code. Only native transfers can reach the teacher. */
public final class MainActivity extends Activity {
    private static final int PICK_ENGLISH = 416;
    private static final String HOST = "appassets.androidplatform.net";
    private static final String HOME = "https://" + HOST + "/reader/index.html";
    private ReaderTransfers library;
    private boolean allowsPairing;
    private Pairing paired;
    private AlertDialog pairDialog;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private WebView web;
    private Podcast podcast;
    private SpeechFocus speechFocus;
    private final Runnable releaseSpeechFocus = () -> speechFocus.release();
    private TextToSpeech engine;
    private final List<Voice> voices = new ArrayList<>();
    private boolean initialized, engineFailed, refreshVoices;
    private Runnable pendingSpeech;
    private long sequence;
    private String utterance, speechToken;

    @Override @SuppressLint("SetJavaScriptEnabled")
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.rgb(250, 248, 241));
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            root.setOnApplyWindowInsetsListener((view, insets) -> {
                Insets edges = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(edges.left, edges.top, edges.right, edges.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        root.setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        web = new WebView(this);
        root.addView(web);
        setContentView(root);
        WebSettings settings = web.getSettings();
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        settings.setDomStorageEnabled(true);
        settings.setSupportZoom(true);
        settings.setBuiltInZoomControls(true);
        settings.setDisplayZoomControls(false);
        settings.setJavaScriptEnabled(true);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return !HOME.equals(request.getUrl().toString());
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                return resource(request);
            }
        });
        try {
            byte[] ca = null;
            if (java.util.Arrays.asList(getAssets().list("reader")).contains("teacher-ca.crt"))
                ca = asset("reader/teacher-ca.crt", 64 * 1024);
            byte[] catalog = asset("reader/data/catalog.json", ReaderCatalog.LIMIT);
            allowsPairing = ca == null;
            if (allowsPairing) paired = Pairing.parse(getPreferences(MODE_PRIVATE).getString("pair", null));
            library = new ReaderTransfers(getNoBackupFilesDir(), catalog, ca, paired,
                    event -> ui.post(() -> emit(event)));
        } catch (IOException | JSONException invalid) {
            Toast.makeText(this, "Cannot open the reader catalog. Reinstall the app.", Toast.LENGTH_LONG).show();
            finish();
            return;
        }
        podcast = new Podcast(this, library, this::emit);
        speechFocus = new SpeechFocus(this, this::interruptSpeech);
        web.addJavascriptInterface(new Bridge(), "ParliamoNative");
        if (Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::readerBack);
        }
        web.loadUrl(HOME);
        if (state == null) offerPairing(getIntent());
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        offerPairing(intent);
    }

    private void offerPairing(Intent intent) {
        if (!allowsPairing || intent == null || !Intent.ACTION_VIEW.equals(intent.getAction())
                || pairDialog != null && pairDialog.isShowing()) return;
        String link = intent.getDataString();
        Pairing candidate = Pairing.parse(link);
        boolean french = "fr".equals(Locale.getDefault().getLanguage());
        if (candidate == null) {
            Toast.makeText(this, french ? "Lien invalide. Scannez le QR de votre ordinateur."
                    : "Invalid pairing link. Scan the QR on your computer.", Toast.LENGTH_LONG).show();
            return;
        }
        String prompt = french
                ? "Comparez ce code à celui affiché à côté du QR sur votre ordinateur. Si les codes diffèrent, annulez."
                : "Compare this code with the one beside the QR on your computer. Cancel if the codes differ.";
        pairDialog = new AlertDialog.Builder(this)
                .setTitle(french ? "Associer cet ordinateur ?" : "Pair this computer?")
                .setMessage(candidate.origin + "\n\n" + candidate.code + "\n\n" + prompt)
                .setNegativeButton(android.R.string.cancel, null)
                .setPositiveButton(french ? "Codes identiques" : "Codes match", (dialog, button) -> {
                    getPreferences(MODE_PRIVATE).edit().putString("pair", link).apply();
                    // Closing the old transfer queue prevents late responses from
                    // a previously trusted teacher changing the new library.
                    recreate();
                }).show();
        pairDialog.getButton(AlertDialog.BUTTON_POSITIVE).setFilterTouchesWhenObscured(true);
    }

    private byte[] asset(String path, int limit) throws IOException {
        try (InputStream input = getAssets().open(path)) {
            return ReaderTransfers.read(input, limit);
        }
    }

    private static String mime(String path) {
        if (path.equals("/reader/index.html")) return "text/html";
        if (path.endsWith(".js")) return "text/javascript";
        if (path.endsWith(".css")) return "text/css";
        if (path.endsWith(".json")) return "application/json";
        if (path.endsWith(".webmanifest")) return "application/manifest+json";
        if (path.endsWith(".svg")) return "image/svg+xml";
        return null;
    }

    private WebResourceResponse resource(WebResourceRequest request) {
        Uri uri = request.getUrl();
        String path = uri.getEncodedPath();
        if ("GET".equals(request.getMethod()) && "https".equals(uri.getScheme())
                && HOST.equals(uri.getEncodedAuthority()) && path != null
                && path.matches("/reader/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\\.[a-z]+")
                && mime(path) != null && !path.equals("/reader/sw.js")) {
            try {
                InputStream stream = path.startsWith("/reader/data/") || path.startsWith("/reader/tracks/")
                        ? library.resource(path) : getAssets().open(path.substring(1));
                Map<String, String> headers = new HashMap<>();
                headers.put("X-Content-Type-Options", "nosniff");
                headers.put("Content-Security-Policy", "default-src 'self'; script-src 'self'; "
                        + "style-src 'self' 'unsafe-inline'; frame-src 'none'; worker-src 'none'; "
                        + "object-src 'none'; form-action 'none'; base-uri 'none'");
                return new WebResourceResponse(mime(path), "UTF-8", 200, "OK", headers, stream);
            } catch (IOException missing) {
                // Books and recordings may not yet be installed on this device.
            }
        }
        // Never return null here: that would pass the request to WebView's network stack.
        return new WebResourceResponse("text/plain", "UTF-8", 404, "Not Found",
                Collections.emptyMap(), new ByteArrayInputStream(new byte[0]));
    }

    @Override public void onBackPressed() { readerBack(); }

    private void readerBack() {
        if (web != null) web.evaluateJavascript("window.readerBack?.()", used -> {
            if (!"true".equals(used)) finish();
        });
    }

    private void emit(JSONObject event) {
        if (web != null) web.evaluateJavascript("window.readerEvent?.(" + event + ")", null);
    }

    private void speechEvent(String id, String state, int offset, String error) {
        ui.post(() -> {
            if (web == null || id == null || !id.equals(utterance)) return;
            if (state.equals("ended")) {
                utterance = null;
                // Keep focus while JS queues the next sentence or speaker.
                ui.postDelayed(releaseSpeechFocus, 500);
            } else if (state.equals("error") || state.equals("paused")) {
                utterance = null;
                speechFocus.release();
            }
            try {
                emit(new JSONObject().put("type", "tts").put("token", speechToken)
                        .put("state", state).put("offset", offset).put("error", error));
            } catch (JSONException e) {
                throw new IllegalStateException(e);
            }
        });
    }

    private final UtteranceProgressListener listener = new UtteranceProgressListener() {
        @Override public void onStart(String id) { speechEvent(id, "start", 0, null); }
        @Override public void onRangeStart(String id, int start, int end, int frame) {
            speechEvent(id, "word", start, null);
        }
        @Override public void onDone(String id) { speechEvent(id, "ended", 0, null); }
        @Override public void onError(String id) { speechEvent(id, "error", 0, "Offline speech failed."); }
        @Override public void onError(String id, int code) { onError(id); }
        @Override public void onStop(String id, boolean interrupted) {
            speechEvent(id, "paused", 0, null);
        }
    };

    private void initializeSpeech() {
        engine = new TextToSpeech(this, status -> ui.post(() -> {
            if (web == null || engine == null) return;
            initialized = true;
            engineFailed = status != TextToSpeech.SUCCESS;
            if (!engineFailed) {
                engine.setOnUtteranceProgressListener(listener);
                engine.setAudioAttributes(SpeechFocus.ATTRIBUTES);
                loadVoices();
            }
            Runnable waiting = pendingSpeech;
            pendingSpeech = null;
            if (waiting != null) waiting.run();
        }));
    }

    private void loadVoices() {
        voices.clear();
        Set<Voice> installed = engine.getVoices();
        if (installed == null) return;
        for (Voice v : installed) {
            if (v.isNetworkConnectionRequired() || (v.getFeatures() != null
                    && v.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED))) continue;
            String language = v.getLocale().getLanguage();
            if ("it".equals(language) || "en".equals(language)) voices.add(v);
        }
        // Some offline engines only supply a language, without a region.
        // Prefer Italian (Italy) and British English, but keep usable alternatives.
        voices.sort(Comparator.comparingInt((Voice v) -> {
                    String country = v.getLocale().getCountry();
                    if ("IT".equals(country) || "GB".equals(country)) return 0;
                    return "US".equals(country) ? 1 : 2;
                })
                .thenComparing(Comparator.comparingInt(Voice::getQuality).reversed()).thenComparing(Voice::getName));
    }

    private Voice chooseVoice(String lang, String role) {
        if (lang == null) return null;
        String language = Locale.forLanguageTag(lang).getLanguage();
        List<Voice> matches = new ArrayList<>();
        for (Voice v : voices) if (language.equals(v.getLocale().getLanguage())) matches.add(v);
        if (matches.isEmpty()) return null;
        int index;
        switch (role == null ? "" : role) {
            case "harry": case "arthur": index = 1; break;
            case "woman": case "trillian": index = 2; break;
            case "man": case "ford": index = 3; break;
            case "girl": case "computer": index = 4; break;
            case "boy": case "zaphod": index = 5; break;
            case "marvin": index = 6; break;
            default: index = 0;
        }
        return matches.get(index % matches.size());
    }

    private void stopVoice() {
        utterance = null;
        pendingSpeech = null;
        speechToken = null;
        ui.removeCallbacks(releaseSpeechFocus);
        if (engine != null && initialized && !engineFailed) engine.stop();
        speechFocus.release();
    }

    private void interruptSpeech() {
        String token = speechToken;
        stopVoice();
        if (token == null) return;
        try {
            emit(new JSONObject().put("type", "tts").put("token", token).put("state", "paused"));
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    private static float safe(float value) {
        return Float.isFinite(value) ? Math.max(.5f, Math.min(2f, value)) : 1f;
    }

    private void speakNow(String text, String lang, String role, float pitch, float rate, String token) {
        if (web == null) return;
        if (utterance != null) stopVoice();
        ui.removeCallbacks(releaseSpeechFocus);
        speechToken = token;
        utterance = Long.toString(++sequence);
        if (text == null || text.trim().isEmpty() || text.length() > TextToSpeech.getMaxSpeechInputLength()) {
            speechEvent(utterance, "error", 0, "Choose a shorter passage.");
            return;
        }
        if (!initialized) {
            pendingSpeech = () -> speakNow(text, lang, role, pitch, rate, token);
            if (engine == null) initializeSpeech();
            return;
        }
        Voice voice = chooseVoice(lang, role);
        if (engineFailed || voice == null || engine.setVoice(voice) != TextToSpeech.SUCCESS) {
            speechEvent(utterance, "error", 0, "Install an offline voice for this language in Android speech settings.");
            return;
        }
        if (!speechFocus.acquire()) {
            speechEvent(utterance, "paused", 0, "Audio is busy. Try again when the other audio stops.");
            return;
        }
        engine.setPitch(safe(pitch));
        engine.setSpeechRate(safe(rate));
        if (engine.speak(text, TextToSpeech.QUEUE_FLUSH, new Bundle(), utterance) != TextToSpeech.SUCCESS)
            speechEvent(utterance, "error", 0, "Offline speech unavailable.");
    }

    @Override protected void onResume() {
        super.onResume();
        if (refreshVoices) {
            refreshVoices = false;
            if (engineFailed) {
                if (engine != null) engine.shutdown();
                engine = null;
                initialized = false;
            } else if (initialized) loadVoices();
        }
    }

    private boolean launch(Intent intent) {
        try { startActivity(intent); return true; }
        catch (ActivityNotFoundException | SecurityException unavailable) { return false; }
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent result) {
        super.onActivityResult(requestCode, resultCode, result);
        if (requestCode != PICK_ENGLISH || library == null) return;
        Uri doc = result == null ? null : result.getData();
        if (resultCode != RESULT_OK) library.booksEvent("cancelled", null);
        else if (doc == null || !"content".equals(doc.getScheme())) library.booksEvent("error", null);
        else library.addBooks(EpubBooks.Edition.ENGLISH, () -> getContentResolver().openInputStream(doc));
    }

    private final class Bridge {
        @JavascriptInterface public void downloadEnglish() { library.addBooks(EpubBooks.Edition.ENGLISH, null); }
        @JavascriptInterface public void downloadItalian() { library.addBooks(EpubBooks.Edition.ITALIAN, null); }
        @JavascriptInterface public void downloadPrince() { library.addBooks(EpubBooks.Edition.PRINCE, null); }
        @JavascriptInterface public void importEnglish() {
            ui.post(() -> {
                Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("application/epub+zip");
                try { startActivityForResult(pick, PICK_ENGLISH); }
                catch (ActivityNotFoundException | SecurityException unavailable) {
                    library.booksEvent("error", null);
                }
            });
        }
        @JavascriptInterface public String pairedHost() { return paired == null ? "" : paired.origin; }
        @JavascriptInterface public void setHost(String origin) { library.setHost(origin); }
        @JavascriptInterface public void refresh() { library.refresh(); }
        @JavascriptInterface public String status(String id) { return library.status(id); }
        @JavascriptInterface public String statuses() { return library.statuses(); }
        @JavascriptInterface public void save(String id) { library.save(id); }
        @JavascriptInterface public void remove(String id) {
            podcast.stopIfPlaying(id);
            library.remove(id);
        }
        @JavascriptInterface public void play(String id, int positionMs, float rate, String token) {
            ui.post(MainActivity.this::stopVoice);
            podcast.play(id, positionMs, rate, token);
        }
        @JavascriptInterface public void pause() { podcast.pause(); }
        @JavascriptInterface public void resume() { podcast.resume(); }
        @JavascriptInterface public void seek(int positionMs) { podcast.seek(positionMs); }
        @JavascriptInterface public void speed(float rate) { podcast.speed(rate); }
        @JavascriptInterface public void stop() { podcast.stop(); }
        @JavascriptInterface public void speak(String text, String lang, String role, float pitch, float rate, String token) {
            podcast.pause();
            ui.post(() -> speakNow(text, lang, role, pitch, rate, token));
        }
        @JavascriptInterface public void stopSpeech() { ui.post(MainActivity.this::stopVoice); }
        @JavascriptInterface public void installVoice() {
            ui.post(() -> {
                refreshVoices = true;
                Intent install = new Intent(TextToSpeech.Engine.ACTION_INSTALL_TTS_DATA);
                if (engine != null && initialized && !engineFailed) install.setPackage(engine.getDefaultEngine());
                if (!launch(install)) showVoiceSettings();
            });
        }
        @JavascriptInterface public void voiceSettings() {
            ui.post(this::showVoiceSettings);
        }
        private void showVoiceSettings() {
            refreshVoices = true;
            if (!launch(new Intent("com.android.settings.TTS_SETTINGS"))
                    && !launch(new Intent(TextToSpeech.Engine.ACTION_INSTALL_TTS_DATA)))
                launch(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
        }
        @JavascriptInterface public void share(String text) {
            if (text == null || text.isEmpty() || text.length() > 24000) return;
            ui.post(() -> launch(Intent.createChooser(new Intent(Intent.ACTION_SEND)
                    .setType("text/plain").putExtra(Intent.EXTRA_TEXT, text), null)));
        }
        @JavascriptInterface public void teacher(String url) {
            ui.post(() -> {
                if (TeacherConnection.origin(url, true) == null || !launch(new Intent(Intent.ACTION_VIEW, Uri.parse(url))
                        .addCategory(Intent.CATEGORY_BROWSABLE)))
                    Toast.makeText(MainActivity.this, "Enter the teacher’s local HTTPS address.", Toast.LENGTH_SHORT).show();
            });
        }
    }

    @Override protected void onDestroy() {
        if (pairDialog != null) pairDialog.dismiss();
        ui.removeCallbacksAndMessages(null);
        if (library != null) library.close();
        if (podcast != null) podcast.close();
        if (speechFocus != null) stopVoice();
        if (engine != null) engine.shutdown();
        web.removeJavascriptInterface("ParliamoNative");
        if (web.getParent() instanceof ViewGroup) ((ViewGroup) web.getParent()).removeView(web);
        web.destroy();
        web = null;
        super.onDestroy();
    }
}
