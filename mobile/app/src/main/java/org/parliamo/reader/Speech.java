package org.parliamo.reader;

import android.content.Context;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;

import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.function.Consumer;

/** The phone's own offline voices, for books without a recording. Speaks one sentence at a time. */
final class Speech {
    private final Context context;
    private final Consumer<JSONObject> emit;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final AudioManager audio;
    private final AudioFocusRequest focus;
    private final Runnable quiet;
    private TextToSpeech engine;
    private boolean ready, failed;
    private Runnable waiting;
    private long sequence;
    private String speaking;

    Speech(Context context, Consumer<JSONObject> emit) {
        this.context = context;
        this.emit = emit;
        audio = context.getSystemService(AudioManager.class);
        focus = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN).setAudioAttributes(Player.SPEECH)
                .setWillPauseWhenDucked(true).setOnAudioFocusChangeListener(change -> {
                    if (change != AudioManager.AUDIOFOCUS_GAIN && speaking != null) { stop(); tell("paused", 0); }
                }, main).build();
        quiet = () -> audio.abandonAudioFocusRequest(focus);
    }

    private void tell(String state, int offset) {
        emit.accept(Store.event("type", "speech", "state", state, "offset", offset));
    }

    private void heard(String id, String state, int offset) {
        main.post(() -> {
            if (!id.equals(speaking)) return;
            if (!state.equals("word")) {
                speaking = null;
                main.postDelayed(quiet, 600);       // the next sentence usually follows at once
            }
            tell(state, offset);
        });
    }

    /** `voice` numbers the character: different people get different voices when the phone has several. */
    void speak(String text, String language, int voice, float pitch, float rate) {
        if (!ready) {
            waiting = () -> speak(text, language, voice, pitch, rate);
            if (engine == null) engine = new TextToSpeech(context, status -> main.post(() -> begin(status)));
            return;
        }
        List<Voice> voices = failed ? List.of() : voices(language);
        if (voices.isEmpty() || engine.setVoice(voices.get(voice % voices.size())) != TextToSpeech.SUCCESS) {
            tell("missing", 0);
            return;
        }
        main.removeCallbacks(quiet);
        if (audio.requestAudioFocus(focus) != AudioManager.AUDIOFOCUS_REQUEST_GRANTED) { tell("paused", 0); return; }
        engine.setPitch(Player.safe(pitch));
        engine.setSpeechRate(Player.safe(rate));
        speaking = Long.toString(++sequence);
        if (engine.speak(text, TextToSpeech.QUEUE_FLUSH, new Bundle(), speaking) != TextToSpeech.SUCCESS)
            heard(speaking, "error", 0);
    }

    private void begin(int status) {
        ready = true;
        failed = status != TextToSpeech.SUCCESS;
        if (!failed) {
            engine.setAudioAttributes(Player.SPEECH);
            engine.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                @Override public void onStart(String id) { }
                @Override public void onRangeStart(String id, int start, int end, int frame) { heard(id, "word", start); }
                @Override public void onDone(String id) { heard(id, "ended", 0); }
                @Override public void onError(String id) { heard(id, "error", 0); }
                @Override public void onError(String id, int code) { heard(id, "error", 0); }
            });
        }
        Runnable next = waiting;
        waiting = null;
        if (next != null) next.run();
    }

    /** Installed offline voices, the best standard accent first. */
    private List<Voice> voices(String language) {
        List<Voice> found = new ArrayList<>();
        Set<Voice> all = engine.getVoices();
        if (all != null) for (Voice v : all) {
            if (v.getLocale().getLanguage().equals(new Locale(language).getLanguage()) && !v.isNetworkConnectionRequired()
                    && !v.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED)) found.add(v);
        }
        found.sort(Comparator.comparingInt((Voice v) -> List.of("IT", "GB", "US").contains(v.getLocale().getCountry()) ? 0 : 1)
                .thenComparingInt(v -> -v.getQuality()).thenComparing(Voice::getName));
        return found;
    }

    void stop() {
        speaking = null;
        waiting = null;
        if (engine != null) engine.stop();
        quiet.run();
    }

    /** After a visit to the voice settings, look again. */
    void reload() {
        if (engine != null) engine.shutdown();
        engine = null;
        ready = false;
    }

    void close() {
        stop();
        reload();
        main.removeCallbacksAndMessages(null);
    }
}
