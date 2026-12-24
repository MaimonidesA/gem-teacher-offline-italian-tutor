package org.parliamo.reader;

import android.app.Activity;
import android.media.MediaPlayer;
import android.os.Handler;
import android.os.Looper;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.FileInputStream;
import java.io.IOException;
import java.util.function.Consumer;

/** MediaPlayer uses only local descriptors for downloaded English and Italian audio. */
public final class Podcast {
    private final ReaderTransfers library;
    private final Consumer<JSONObject> emit;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final SpeechFocus focus;
    private volatile boolean closed;

    Podcast(Activity activity, ReaderTransfers library, Consumer<JSONObject> emit) {
        this.library = library;
        this.emit = emit;
        focus = new SpeechFocus(activity, this::pausePlayer);
    }

    private void send(Object... fields) {
        JSONObject event = new JSONObject();
        try {
            for (int i = 0; i < fields.length; i += 2) event.put((String) fields[i], fields[i + 1]);
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        main.post(() -> { if (!closed) emit.accept(event); });
    }

    // Player state and platform callbacks belong to the main looper only.
    private MediaPlayer player;
    private String currentId, token;
    private int position, duration;
    private float rate;
    private boolean prepared, requested;
    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (closed || !prepared || !requested) return;
            try {
                position = player.getCurrentPosition();
                playback("playing", null);
                main.postDelayed(this, 150);
            } catch (IllegalStateException e) { failed(); }
        }
    };

    private void playback(String state, String error) {
        send("type", "podcast", "id", currentId, "token", token, "state", state,
                "position", position, "duration", duration, "error", error);
    }

    private void failed() {
        playback("error", "Could not play this episode. Check that the download is complete.");
        release();
    }

    private void abandonFocus() {
        main.removeCallbacks(tick);
        focus.release();
    }

    private void release() {
        abandonFocus();
        if (player != null) player.release();
        player = null;
        prepared = requested = false;
    }

    private static float safeSpeed(float speed) {
        return Float.isFinite(speed) ? Math.max(.5f, Math.min(2f, speed)) : 1f;
    }

    private void startPlayer() {
        requested = true;
        if (!prepared) return;
        if (!focus.acquire()) {
            playback("error", "Audio is busy. Try again when the other audio stops.");
            release();
            return;
        }
        player.start();
        player.setPlaybackParams(player.getPlaybackParams().setSpeed(rate).setPitch(1f));
        main.removeCallbacks(tick);
        tick.run();
    }

    private void pausePlayer() {
        if (player == null || !requested) return;
        requested = false;
        abandonFocus();
        if (prepared) {
            try {
                if (player.isPlaying()) player.pause();
                position = player.getCurrentPosition();
            } catch (IllegalStateException e) { failed(); return; }
        }
        playback("paused", null);
    }

    private void command(Runnable work) {
        if (closed) return;
        main.post(() -> {
            if (closed) return;
            try { work.run(); }
            catch (RuntimeException e) { failed(); }
        });
    }

    public synchronized void play(String id, int positionMs, float speed, String playbackToken) {
        command(() -> {
            release();
            currentId = id;
            token = playbackToken;
            position = Math.max(0, positionMs);
            duration = 0;
            rate = safeSpeed(speed);
            requested = true;
            player = new MediaPlayer();
            player.setAudioAttributes(SpeechFocus.ATTRIBUTES);
            player.setOnErrorListener((mp, what, extra) -> {
                if (mp == player) failed();
                return true;
            });
            player.setOnCompletionListener(mp -> {
                if (mp != player) return;
                position = duration;
                playback("ended", null);
                release();
            });
            player.setOnPreparedListener(mp -> {
                if (mp != player) return;
                try {
                    prepared = true;
                    duration = Math.max(0, mp.getDuration());
                    if (position > 0) mp.seekTo(Math.min(position, duration), MediaPlayer.SEEK_CLOSEST);
                    if (requested) startPlayer();
                    else playback("paused", null);
                } catch (RuntimeException e) { failed(); }
            });
            player.setOnSeekCompleteListener(mp -> {
                if (mp == player && prepared && !requested) {
                    try {
                        position = mp.getCurrentPosition();
                        playback("paused", null);
                    } catch (IllegalStateException e) { failed(); }
                }
            });
            try {
                try (FileInputStream in = library.audio(id)) {
                    player.setDataSource(in.getFD());
                }
                player.prepareAsync();
            } catch (IOException e) { failed(); }
        });
    }

    public synchronized void pause() { command(this::pausePlayer); }
    public synchronized void resume() { command(() -> { if (player != null && !requested) startPlayer(); }); }
    public synchronized void seek(int positionMs) {
        command(() -> {
            position = Math.max(0, positionMs);
            if (prepared) player.seekTo(Math.min(position, duration), MediaPlayer.SEEK_CLOSEST);
        });
    }
    public synchronized void speed(float speed) {
        command(() -> {
            rate = safeSpeed(speed);
            if (prepared && requested) player.setPlaybackParams(player.getPlaybackParams().setSpeed(rate));
        });
    }
    public synchronized void stop() { command(this::release); }

    synchronized void stopIfPlaying(String id) {
        command(() -> { if (id != null && id.equals(currentId)) release(); });
    }

    public synchronized void close() {
        if (closed) return;
        closed = true;
        main.removeCallbacksAndMessages(null);
        if (Looper.myLooper() == main.getLooper()) release();
        else main.post(this::release);
    }
}
