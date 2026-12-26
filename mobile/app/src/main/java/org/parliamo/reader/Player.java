package org.parliamo.reader;

import android.app.Activity;
import android.app.Notification;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.drawable.Icon;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.media.MediaMetadata;
import android.media.MediaPlayer;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.util.function.Consumer;

/**
 * Plays a queue of recordings, with the screen off too, and tells the page where it is.
 * Everything here runs on the main thread.
 */
final class Player implements AudioManager.OnAudioFocusChangeListener {
    static final AudioAttributes SPEECH = new AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build();
    private static final int IDLE = 10 * 60 * 1000;

    private final Activity app;
    private final Store store;
    private final Consumer<JSONObject> emit;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final AudioManager audio;
    private final AudioFocusRequest focus;
    private final MediaSession session;
    private JSONArray queue = new JSONArray();
    private int index, base, duration;
    private float rate = 1;
    private MediaPlayer player;
    private Mp3 frames;
    private Sound source;
    private boolean prepared, wanted, resume, lastOnly;
    private Bitmap cover;
    private String art = "";

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (!prepared || !wanted) return;
            tell("playing");
            main.postDelayed(this, 200);
        }
    };
    private final Runnable sleep = this::pause, rest = () -> Keep.stop(Keep.PLAYING);
    private final BroadcastReceiver unplugged = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) { pause(); }
    };

    Player(Activity app, Store store, Consumer<JSONObject> emit) {
        this.app = app;
        this.store = store;
        this.emit = emit;
        audio = app.getSystemService(AudioManager.class);
        focus = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN).setAudioAttributes(SPEECH)
                .setWillPauseWhenDucked(true).setOnAudioFocusChangeListener(this, main).build();
        session = new MediaSession(app, "Parliamo");
        session.setSessionActivity(PendingIntent.getActivity(app, 0, new Intent(app, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE));
        session.setCallback(new MediaSession.Callback() {
            @Override public void onPlay() { resume(); }
            @Override public void onPause() { pause(); }
            @Override public void onStop() { pause(); }
            @Override public void onSeekTo(long position) { seek((int) position); }
            @Override public void onSkipToNext() { skip(1); }
            @Override public void onSkipToPrevious() { if (position() > 5000) seek(0); else skip(-1); }
            @Override public void onFastForward() { seek(position() + 15000); }
            @Override public void onRewind() { seek(position() - 15000); }
        }, main);
        app.registerReceiver(unplugged, new IntentFilter(AudioManager.ACTION_AUDIO_BECOMING_NOISY));
    }

    /**
     * `items`: [{id, file, size, seconds, exact, title, book}], where `exact` marks an MP3 that needs {@link Mp3}.
     * `size` and `seconds` are those of the complete recording, which may still be arriving.
     */
    void play(JSONArray items, int first, int position, float speed, String image) {
        queue = items;
        rate = safe(speed);
        if (image != null && !image.equals(art)) {
            art = image;
            byte[] data = Base64.decode(image.substring(image.indexOf(',') + 1), Base64.DEFAULT);
            cover = BitmapFactory.decodeByteArray(data, 0, data.length);
        }
        open(first, position);
    }

    private JSONObject item() { return queue.optJSONObject(index); }

    private void open(int which, int position) {
        release();
        if (which < 0 || which >= queue.length()) return;
        boolean same = frames != null && which == index;
        index = which;
        wanted = true;
        base = duration = 0;
        try {
            String name = item().optString("file");
            boolean whole = store.has(name);
            java.io.File file = whole ? store.file(name) : store.part(name);
            long size = whole ? file.length() : item().optLong("size");
            player = new MediaPlayer();
            player.setAudioAttributes(SPEECH);
            player.setWakeMode(app, PowerManager.PARTIAL_WAKE_LOCK);
            int from = Math.max(0, position);
            if (item().optBoolean("exact")) {
                if (!same || !frames.file.equals(file) || !frames.covers(from)) frames = new Mp3(file, size);
                duration = whole ? frames.duration() : item().optInt("seconds") * 1000;
                source = frames.at(Math.min(from, frames.duration() - 200));
                base = source.start;
                from = 0;
                player.setDataSource(source);
            } else {
                frames = null;
                if (whole) player.setDataSource(file.getPath());
                else player.setDataSource(source = new Sound(file, size, 0, 0));
            }
            int seek = from;
            player.setOnErrorListener((mp, what, extra) -> { if (mp == player) fail(); return true; });
            player.setOnCompletionListener(mp -> { if (mp == player) finished(); });
            player.setOnPreparedListener(mp -> {
                if (mp != player) return;
                prepared = true;
                if (frames == null) duration = Math.max(0, mp.getDuration());
                if (seek > 0) mp.seekTo(Math.min(seek, duration), MediaPlayer.SEEK_CLOSEST);
                describe();
                if (wanted) start(); else tell("paused");
            });
            player.prepareAsync();
        } catch (IOException | RuntimeException unreadable) {
            fail();
        }
    }

    private void start() {
        if (audio.requestAudioFocus(focus) != AudioManager.AUDIOFOCUS_REQUEST_GRANTED) { tell("paused"); return; }
        wanted = true;
        main.removeCallbacks(rest);
        player.start();
        player.setPlaybackParams(player.getPlaybackParams().setSpeed(rate).setPitch(1));
        session.setActive(true);
        main.removeCallbacks(tick);
        tick.run();
        show();
    }

    void resume() {
        resume = false;
        if (prepared && !wanted) start();
    }

    void pause() {
        halt();
        audio.abandonAudioFocusRequest(focus);
    }

    private void halt() {
        main.removeCallbacks(tick);
        if (!wanted) return;
        wanted = false;
        if (prepared && player.isPlaying()) player.pause();
        tell("paused");
        show();
        main.postDelayed(rest, IDLE);
    }

    void stop() {
        release();
        frames = null;
        session.setActive(false);
        audio.abandonAudioFocusRequest(focus);
        Keep.stop(Keep.PLAYING);
    }

    void seek(int position) {
        if (!prepared) return;
        position = Math.max(0, Math.min(position, duration - 200));
        if (frames != null) {
            boolean playing = wanted;
            open(index, position);
            wanted = playing;
        } else {
            player.seekTo(position, MediaPlayer.SEEK_CLOSEST);
            emit.accept(event(wanted ? "playing" : "paused", position));
        }
    }

    void speed(float speed) {
        rate = safe(speed);
        if (prepared && wanted) player.setPlaybackParams(player.getPlaybackParams().setSpeed(rate));
    }

    /** Pause after some minutes, or with 0 at the end of this recording. Negative: keep playing. */
    void sleepAfter(int minutes) {
        main.removeCallbacks(sleep);
        lastOnly = minutes == 0;
        if (minutes > 0) main.postDelayed(sleep, minutes * 60_000L);
    }

    private void skip(int step) {
        if (index + step >= 0 && index + step < queue.length()) open(index + step, 0);
    }

    private void finished() {
        int old = index;
        emit.accept(event("ended", duration));
        if (!lastOnly && old + 1 < queue.length()) {
            index = old + 1;
            if (store.has(item().optString("file"))) open(index, 0);
            else fail();                // the page starts it as soon as enough of it has arrived
            return;
        }
        lastOnly = false;
        stop();
    }

    private void fail() {
        emit.accept(event("error", 0));
        stop();
    }

    private void release() {
        main.removeCallbacks(tick);
        main.removeCallbacks(rest);
        prepared = wanted = resume = false;
        try { if (source != null) source.close(); } catch (IOException closed) { /* nothing left to do */ }
        source = null;
        if (player != null) player.release();
        player = null;
    }

    private int position() { return prepared ? base + player.getCurrentPosition() : base; }

    private JSONObject event(String state, int position) {
        JSONObject item = item();
        return Store.event("type", "audio", "id", item == null ? "" : item.optString("id"), "state", state,
                "at", position, "of", duration, "rate", rate);
    }

    private void tell(String state) {
        int at = position();
        emit.accept(event(state, at));
        long can = PlaybackState.ACTION_PLAY | PlaybackState.ACTION_PAUSE | PlaybackState.ACTION_PLAY_PAUSE
                | PlaybackState.ACTION_SEEK_TO | PlaybackState.ACTION_FAST_FORWARD | PlaybackState.ACTION_REWIND
                | PlaybackState.ACTION_SKIP_TO_PREVIOUS | (index + 1 < queue.length() ? PlaybackState.ACTION_SKIP_TO_NEXT : 0);
        session.setPlaybackState(new PlaybackState.Builder().setActions(can).setState(
                wanted ? PlaybackState.STATE_PLAYING : PlaybackState.STATE_PAUSED, at, wanted ? rate : 0).build());
    }

    private void describe() {
        JSONObject item = item();
        session.setMetadata(new MediaMetadata.Builder()
                .putString(MediaMetadata.METADATA_KEY_TITLE, item.optString("title"))
                .putString(MediaMetadata.METADATA_KEY_ARTIST, item.optString("book"))
                .putLong(MediaMetadata.METADATA_KEY_DURATION, duration)
                .putBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART, cover).build());
    }

    private void show() {
        JSONObject item = item();
        if (item == null) return;
        Keep.show(app, Keep.PLAYING, Keep.builder(app).setContentTitle(item.optString("title"))
                .setContentText(item.optString("book")).setLargeIcon(cover == null ? null : Icon.createWithBitmap(cover))
                .setStyle(new Notification.MediaStyle().setMediaSession(session.getSessionToken())));
    }

    @Override public void onAudioFocusChange(int change) {
        if (change == AudioManager.AUDIOFOCUS_GAIN) {
            if (resume) resume();
        } else if (change == AudioManager.AUDIOFOCUS_LOSS) {
            pause();
        } else if (wanted) {
            halt();
            resume = true;              // a call or a spoken direction: carry on afterwards
        }
    }

    void close() {
        stop();
        main.removeCallbacksAndMessages(null);
        app.unregisterReceiver(unplugged);
        session.release();
    }

    static float safe(float value) { return Float.isFinite(value) ? Math.max(.5f, Math.min(2f, value)) : 1; }
}
