package org.parliamo.reader;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;

/** Main-thread audio focus and headphone safety for both speech and recordings. */
final class SpeechFocus {
    static final AudioAttributes ATTRIBUTES = new AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build();
    private final Activity activity;
    private final AudioManager audio;
    private final AudioFocusRequest request;
    private final BroadcastReceiver noisy;
    private boolean focused;

    SpeechFocus(Activity activity, Runnable pause) {
        this.activity = activity;
        audio = activity.getSystemService(AudioManager.class);
        request = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
                .setAudioAttributes(ATTRIBUTES).setWillPauseWhenDucked(true)
                .setOnAudioFocusChangeListener(change -> {
                    if (change < 0 && focused) pause.run();
                }, new Handler(Looper.getMainLooper())).build();
        noisy = new BroadcastReceiver() {
            @Override public void onReceive(Context context, Intent intent) {
                if (focused && AudioManager.ACTION_AUDIO_BECOMING_NOISY.equals(intent.getAction())) pause.run();
            }
        };
    }

    boolean acquire() {
        if (focused) return true;
        if (audio == null || audio.requestAudioFocus(request) != AudioManager.AUDIOFOCUS_REQUEST_GRANTED) return false;
        IntentFilter filter = new IntentFilter(AudioManager.ACTION_AUDIO_BECOMING_NOISY);
        try {
            if (Build.VERSION.SDK_INT >= 33) activity.registerReceiver(noisy, filter, Context.RECEIVER_NOT_EXPORTED);
            else activity.registerReceiver(noisy, filter);
            focused = true;
            return true;
        } catch (SecurityException unavailable) {
            audio.abandonAudioFocusRequest(request);
            return false;
        }
    }

    void release() {
        if (!focused) return;
        focused = false;
        activity.unregisterReceiver(noisy);
        audio.abandonAudioFocusRequest(request);
    }
}
