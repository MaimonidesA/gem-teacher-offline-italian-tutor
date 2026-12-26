package org.parliamo.reader;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.tts.TextToSpeech;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/**
 * The app is the page in assets/reader. This class gives it files, sound and a few Android services,
 * and nothing else: the page itself can never reach the network.
 */
public final class MainActivity extends Activity {
    private static final int PICK = 416;
    private static final String HOST = "appassets.androidplatform.net", ROOT = "https://" + HOST + "/reader/";
    private static final Map<String, String> TYPES = Map.of("html", "text/html", "js", "text/javascript",
            "css", "text/css", "json", "application/json", "svg", "image/svg+xml", "woff2", "font/woff2");

    private final Handler main = new Handler(Looper.getMainLooper());
    private FrameLayout root;
    private WebView web;
    private Teacher teacher;                    // over the page while it is open
    private Store store;
    private Player player;
    private Speech speech;
    private String offer;                       // a pairing link waiting for the reader's answer
    private boolean visitedVoices, loading;

    @Override @SuppressLint("SetJavaScriptEnabled")
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        root = new FrameLayout(this);
        web = new WebView(this);
        root.addView(web);
        setContentView(root);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            root.setOnApplyWindowInsetsListener((view, insets) -> {
                Insets edge = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(edge.left, edge.top, edge.right, edge.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setTextZoom(100);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) { return true; }
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                return resource(request.getUrl());
            }
        });
        try {
            store = new Store(this, this::emit);
        } catch (IOException full) {
            finish();
            return;
        }
        player = new Player(this, store, this::emit);
        speech = new Speech(this, this::emit);
        store.setTeacher(pairing());
        web.addJavascriptInterface(new Bridge(), "ParliamoNative");
        if (Build.VERSION.SDK_INT >= 33) getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::onBackPressed);
        web.loadUrl(ROOT + "index.html");
        if (state == null) onNewIntent(getIntent());
    }

    private Pairing pairing() { return Pairing.parse(getPreferences(MODE_PRIVATE).getString("pair", null)); }

    private void visit(String url) {
        leave(true);
        player.pause();
        speech.stop();
        teacher = new Teacher(this, pairing(), this::leave);
        root.addView(teacher);
        teacher.requestFocus();                 // a page without it may not ask for the microphone
        teacher.loadUrl(url);
    }

    private void leave(boolean reached) {
        if (teacher == null) return;
        root.removeView(teacher);
        teacher.destroy();
        teacher = null;
        if (!reached) emit(Store.event("type", "away"));
    }

    @Override public void onRequestPermissionsResult(int request, String[] names, int[] results) {
        super.onRequestPermissionsResult(request, names, results);
        if (request == Teacher.MICROPHONE && teacher != null) teacher.answer(results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED);
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (!Intent.ACTION_VIEW.equals(intent.getAction())) return;
        offer = intent.getDataString();
        emit(Store.event("type", "pair"));      // or the page asks for it once it has loaded
    }

    private WebResourceResponse resource(Uri uri) {
        String path = uri.getPath();
        if (HOST.equals(uri.getAuthority()) && path != null && path.matches("/reader/[a-z0-9-]+(/[a-z0-9-]+)?\\.?[a-z0-9]*")) {
            String type = TYPES.getOrDefault(path.substring(path.lastIndexOf('.') + 1), "application/octet-stream");
            try {
                InputStream body = path.startsWith("/reader/files/")
                        ? new FileInputStream(store.file(path.substring(14))) : getAssets().open(path.substring(1));
                Map<String, String> headers = new HashMap<>();
                headers.put("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                        + "frame-src 'none'; object-src 'none'; form-action 'none'; base-uri 'none'");
                headers.put("X-Content-Type-Options", "nosniff");
                return new WebResourceResponse(type, "UTF-8", 200, "OK", headers, body);
            } catch (IOException missing) {
                // Not downloaded yet.
            }
        }
        // Answering here keeps the request away from the network.
        return new WebResourceResponse("text/plain", "UTF-8", 404, "Not Found", Map.of(), new ByteArrayInputStream(new byte[0]));
    }

    private void emit(JSONObject event) {
        main.post(() -> {
            if (web == null) return;
            if ("file".equals(event.optString("type"))) showDownloads();
            web.evaluateJavascript("window.onNative?.(" + event + ")", null);
        });
    }

    private void showDownloads() {
        int left = store.left();
        if (left > 0) Keep.show(this, Keep.LOADING, Keep.builder(this).setContentTitle("Parliamo ↓ " + left).setProgress(0, 0, true));
        else if (loading) Keep.stop(Keep.LOADING);
        loading = left > 0;
    }

    @Override public void onBackPressed() {
        if (teacher != null) {
            if (teacher.canGoBack()) teacher.goBack(); else leave(true);
            return;
        }
        web.evaluateJavascript("window.onBack?.()", handled -> { if (!"true".equals(handled)) moveTaskToBack(true); });
    }

    @Override protected void onResume() {
        super.onResume();
        if (visitedVoices) speech.reload();
        visitedVoices = false;
        store.retry();
    }

    private boolean launch(Intent intent) {
        try { startActivity(intent); return true; }
        catch (ActivityNotFoundException | SecurityException unavailable) { return false; }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        Uri document = request == PICK && result == RESULT_OK && data != null ? data.getData() : null;
        if (document == null) return;
        new Thread(() -> {
            boolean copied = false;
            try (InputStream in = getContentResolver().openInputStream(document)) {
                store.write("picked", in);
                copied = true;
            } catch (IOException | RuntimeException unreadable) {
                // Told to the page below.
            }
            emit(Store.event("type", "picked", "ok", copied));
        }).start();
    }

    /** What the page may ask for. Calls arrive on a WebView thread. */
    private final class Bridge {
        @JavascriptInterface public String about() {
            Pairing computer = pairing();
            return Store.event("language", Locale.getDefault().getLanguage(), "teacher", computer == null ? "" : computer.origin,
                    "version", BuildConfig.VERSION_NAME).toString();
        }
        @JavascriptInterface public String inventory() { return store.inventory(); }
        @JavascriptInterface public void refresh(String url, String name) { store.refresh(url, name); }
        @JavascriptInterface public void get(String url, String sha, double size, boolean urgent) {
            store.get(url, sha, (long) size, urgent);
            main.post(MainActivity.this::showDownloads);
        }
        @JavascriptInterface public void cancel(String sha) {
            store.cancel(sha);
            main.post(MainActivity.this::showDownloads);
        }
        @JavascriptInterface public void retry() { store.retry(); }
        @JavascriptInterface public void remove(String name) {
            try { store.remove(name); } catch (IOException gone) { /* already */ }
        }
        @JavascriptInterface public boolean write(String name, String text) {
            try {
                store.write(name, new ByteArrayInputStream(text.getBytes(StandardCharsets.UTF_8)));
                return true;
            } catch (IOException full) { return false; }
        }

        @JavascriptInterface public void play(String queue, int index, int position, float speed, String cover) {
            main.post(() -> {
                speech.stop();
                try { player.play(new JSONArray(queue), index, position, speed, cover); }
                catch (JSONException impossible) { throw new IllegalArgumentException(impossible); }
            });
        }
        @JavascriptInterface public void pause() { main.post(player::pause); }
        @JavascriptInterface public void resume() { main.post(player::resume); }
        @JavascriptInterface public void stop() { main.post(player::stop); }
        @JavascriptInterface public void seek(int position) { main.post(() -> player.seek(position)); }
        @JavascriptInterface public void speed(float rate) { main.post(() -> player.speed(rate)); }
        @JavascriptInterface public void sleep(int minutes) { main.post(() -> player.sleepAfter(minutes)); }
        @JavascriptInterface public void speak(String text, String language, int voice, float pitch, float rate) {
            main.post(() -> speech.speak(text, language, voice, pitch, rate));
        }
        @JavascriptInterface public void quiet() { main.post(speech::stop); }

        /** The page draws the question; the answer only counts for the code it showed. */
        @JavascriptInterface public String offer() {
            Pairing pairing = Pairing.parse(offer);
            if (offer == null) return "";
            return (pairing == null ? Store.event("invalid", true)
                    : Store.event("origin", pairing.origin, "code", pairing.code)).toString();
        }
        @JavascriptInterface public void pair(String code) {
            Pairing pairing = Pairing.parse(offer);
            if (pairing != null && pairing.code.equals(code)) {
                getPreferences(MODE_PRIVATE).edit().putString("pair", offer).apply();
                store.setTeacher(pairing);
            }
            offer = null;
        }
        @JavascriptInterface public void unpair() {
            getPreferences(MODE_PRIVATE).edit().remove("pair").apply();
            store.setTeacher(null);
        }

        @JavascriptInterface public void pick() {
            main.post(() -> {
                try {
                    startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                            .setType("application/epub+zip"), PICK);
                } catch (ActivityNotFoundException none) { emit(Store.event("type", "picked", "ok", false)); }
            });
        }
        /** With the phone's translator, or any app that takes text. */
        @JavascriptInterface public void translate(String text) {
            main.post(() -> {
                if (!launch(new Intent(Intent.ACTION_TRANSLATE).putExtra(Intent.EXTRA_TEXT, text)))
                    launch(Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text), null));
            });
        }
        @JavascriptInterface public void voices() {
            main.post(() -> {
                visitedVoices = true;
                if (!launch(new Intent(TextToSpeech.Engine.ACTION_INSTALL_TTS_DATA))) launch(new Intent("com.android.settings.TTS_SETTINGS"));
            });
        }
        /** The paired computer opens in the app; the public pages the app links to, in the browser. */
        @JavascriptInterface public void open(String url) {
            Pairing computer = pairing();
            if (computer != null && url.startsWith(computer.origin + "/")) main.post(() -> visit(url));
            else if (url.startsWith("https://github.com/") || url.startsWith("https://hpmorpodcast.com/") || url.startsWith("https://hpmor.com/"))
                main.post(() -> launch(new Intent(Intent.ACTION_VIEW, Uri.parse(url))));
        }
        @JavascriptInterface public void theme(boolean dark, String color) {
            main.post(() -> {
                int paper = Color.parseColor(color);
                getWindow().getDecorView().setBackgroundColor(paper);
                getWindow().setStatusBarColor(paper);
                getWindow().setNavigationBarColor(paper);
                if (Build.VERSION.SDK_INT < 30) return;
                int light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                getWindow().getInsetsController().setSystemBarsAppearance(dark ? 0 : light, light);
            });
        }
    }

    @Override public void onConfigurationChanged(Configuration changed) { super.onConfigurationChanged(changed); }

    @Override protected void onDestroy() {
        if (store != null) store.close();
        if (player != null) player.close();
        if (speech != null) speech.close();
        Keep.stop(Keep.LOADING);
        leave(true);
        main.removeCallbacksAndMessages(null);
        web.destroy();
        web = null;
        super.onDestroy();
    }
}
