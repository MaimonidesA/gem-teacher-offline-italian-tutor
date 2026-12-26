package org.parliamo.reader;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.net.http.SslError;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.util.Arrays;

/**
 * The pages of the paired computer, shown over the app's own. The certificate of the pairing is checked here,
 * so that nothing has to be installed on the phone for the microphone to work.
 */
@SuppressLint("ViewConstructor")
final class Teacher extends WebView {
    static final int MICROPHONE = 417;
    private PermissionRequest asking;

    /** `leave` is told whether the computer could be reached. */
    interface Leave { void run(boolean reached); }

    @SuppressLint("SetJavaScriptEnabled")
    Teacher(Activity activity, Pairing computer, Leave leave) {
        super(activity);
        setKeepScreenOn(true);
        WebSettings settings = getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setTextZoom(100);
        setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri page = request.getUrl();
                boolean own = page.toString().startsWith(computer.origin + "/"), books = own && page.getPath().startsWith("/reader/");
                if (books) leave.run(true);             // the books are in the app itself
                return books || !own;
            }
            @Override public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                if (computer.signed(error)) handler.proceed();
                else handler.cancel();
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) leave.run(false);
            }
        });
        setWebChromeClient(new WebChromeClient() {
            @Override public void onPermissionRequest(PermissionRequest request) {
                if (!Arrays.asList(request.getResources()).contains(PermissionRequest.RESOURCE_AUDIO_CAPTURE)) { request.deny(); return; }
                asking = request;
                if (activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) answer(true);
                else activity.requestPermissions(new String[] {Manifest.permission.RECORD_AUDIO}, MICROPHONE);
            }
        });
    }

    /** What the reader decided about the microphone. */
    void answer(boolean allowed) {
        if (asking == null) return;
        if (allowed) asking.grant(new String[] {PermissionRequest.RESOURCE_AUDIO_CAPTURE});
        else asking.deny();
        asking = null;
    }
}
