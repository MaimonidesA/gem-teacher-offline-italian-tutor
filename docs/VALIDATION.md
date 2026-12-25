# Validation

The repository includes automated Python regressions, isolated browser checks,
and a [GitHub Actions workflow](../.github/workflows/validate.yml).

| Check | What it covers |
| --- | --- |
| Python suite | Learning storage, profiles, lessons, books, audio, HTTP boundaries, downloads and launcher lifecycle |
| Linux image build | Pinned Python/Piper dependencies, compiled Whisper and public teaching resources |
| Windows runner | Actual Windows PowerShell 5.1 parsing and launcher lifecycle, with a fake Docker command |
| Browser checks | Teacher controls, saved drafts, reading, audio separation, phone layouts and HTTPS microphone capture |

Windows tests run `start_phone.cmd`, `start_windows.cmd`, `update_windows.cmd`, `prepare_hpmor_audio.cmd`
and `stop_windows.cmd` from a path containing spaces. They check first setup,
cached starts, optional audio preparation, repairs
for missing books and voices, CPU/GPU choices, resource defaults, phone sharing,
stop and failures. The tests use a simulated Docker command, so Docker Desktop
and its WSL backend still need testing on a Windows computer.
A Linux container cannot simulate Windows desktop behavior.

The Windows job runs the launcher checks
under PowerShell 5.1.
Two speech tests use the locally installed SIWIS and Cori voices. Each skips
if its voice is absent. Browser regressions also cover teacher-guided chapters, selected
passage questions, switching between English and Italian courses, offline
bookmarks, podcast highlighting and mobile layouts.

The complete Docker application is tested separately on Linux with isolated
volumes. Physical Android/iPhone certificate installation, a real microphone,
Windows Docker Desktop setup and Windows GPU passthrough need device testing.
Browser automation uses synthetic microphone input and does not establish those
hardware-specific guarantees.

## Learning English on Android · 25 December 2026

- A fresh English download on Android 11 opened chapter 1. Upgrading
  from reader 1.2 to 1.3 kept the existing download and page 2 bookmark.
  In the emulator, an installed offline eSpeak NG engine started English
  audio with British English selected and also played Italian. The emulator
  had networking disabled for playback. The speech engine is not bundled.
- Each HPMOR edition has 122 offline language tips. The English book
  offers French and Italian explanations. The Italian book offers English
  and French. All 244 expressions were checked against the first two pages
  of their chapter. Browser tests simulate a first install with the phone
  set to French, Italian or English, with no computer connected.
- The optional Perini download matched the desktop reader across 27
  chapters and 112 pages. Its permission record and credits are retained.
- The direct Italian download matched the desktop reader across 122
  chapters, 5,648 pages and 25,684 speaker cues. The JVM regression in
  [EpubBooksTest.java](../mobile/tests/EpubBooksTest.java) covers both
  editions, personal imports, offline restart, pairing and removal.
- Distribution checks cover the contents of the public APK, tracked
  media and credentials, translation attribution and the three guides.

## Offline reader checks on 24 December 2026

The signed public APK installed on Android 11 in the emulator. With no
computer configured, the French home screen downloaded all six English
volumes and opened the first chapter. A separate JVM comparison checked
all 122 chapters and 4,973 pages against the teacher edition. The pairing
dialog matched the disposable computer code and the reader fetched its
catalog over HTTPS without a system certificate. Selecting a sample EPUB
in the Android file picker opened its text in the English reader. Browser tests decode
the displayed QR and check the Android Chrome handoff.

The Android 11 emulator test used a Wi-Fi transfer fixture with a disposable
local HTTPS certificate and the first Italian Guida chapter. The app downloaded
the text, MP3 and word timings. Page 18 sought to the corresponding audio.
After the test server was shut down and the app restarted, playback and word
highlighting resumed offline. Removing only the text left the recording playable.
Physical device speech quality, camera scanning and Google Translate sharing
still need a phone.

The local library has all 144 English podcast recordings. Their timing indexes
contain 572,999 matched words. The reader downloads an index alongside each
chosen recording. The generic Android installer contains an empty catalog.

## Portable reading checks on 20 December 2026

The optional Italian dialogue reader preserved the text indexes and phoneme
mapping across all 5,648 HPMOR sections. Six sample pages rendered with real
voice durations and complete word timings. The phone browser checks cover
switching between recorded and local voices, resuming after a switch, and
opening an external episode link without losing the reading position.

An isolated setup verified the source PDF and EPUB and opened all six Italian
HPMOR volumes. All 122 chapters and 5,648 sections contained text and exercises.
An offline playback test generated Italian speech with Paola, British English
with Cori and a narrated page with Nicola. It checked the duration and word
timings against the WAV file and replayed all three clips from the local cache.

## British English speech checks on 20 December 2026

- Cori produced 588 clips from 98 words and short phrases at six speeds.
  Each had a timed, quiet cut before the requested words, audible speech
  and 120 ms of silence at both file edges. Listening checks included
  “when”, “put back”, “through” and full sentences.
- Mobile Chromium played the English translation of “sbadigliò” and its
  replay to the end. A sample French explanation translated into English
  switched to Italian for the example and back to English. All three
  audio segments reached their full duration.
- Desktop HTTP and Wi-Fi HTTPS returned identical recordings of a word,
  a short phrase and two sentences, including a slower sentence replay.

## Selected text and French speech checks on 20 December 2026

- With a temporary learner profile, mobile Chromium selected an Italian word
  and played real French and English explanations from local Gemma and Piper.
  Tests cover repeated or incomplete answers, retention of the original
  transcript on retry and exclusion of failed replies from reading history.
- At 320 and 390 pixels wide, mobile Chromium displayed an English translation
  inside the selection popup and restored the original French reply. Tests
  cover the Italian examples and their voices, retry after a failed translation,
  changing the selection mid-request and keeping reading history unchanged.
  Desktop HTTP and Wi-Fi HTTPS both translated a sample explanation of
  “sbadigliò” and marked the word for the Italian voice between English phrases.
- The local SIWIS voice produced 438 isolated word clips across six speeds.
  Each had a timed, quiet cut before the word and audible speech afterward.
  Listening checks included “Remis”, “ou”, “yeux” and complete sentences.
- Desktop HTTP and Wi-Fi HTTPS returned identical audio for “Remis”, its
  slower replay and a full sentence. Mobile Chromium played all three to
  the end using the app's audio player. This check used a phone-sized browser
  on the host computer.

## Live reading checks on 19 December 2026

- An isolated phone browser test read across the last two chapters, reused
  the same audio element and stopped at the end of the book. Disabling continuous
  reading mid-page restored the next teacher prompt. Skipped exercises stayed open.
- Mobile Chromium used a simulated microphone and the real capture code, WAV
  validation and command parser. The fixture supplied transcripts and replies.
  It covered page turns, word highlighting, exercise answers, clarifications,
  late permission grants, silence, cancellation and hiding the tab.
- A separate check on the computer’s Wi-Fi HTTPS address used the installed
  Guida narration, the French teacher and local Gemma. Chromium’s simulated
  microphone played “Page suivante” and “Continua” in separate tests. Each
  advanced one page and resumed highlighting. Short commands can be misheard.
  These checks used no physical phone or microphone.

## Installation and reading checks

The December 2026 validation used a fresh, isolated Docker installation with
downloaded voices, Whisper and `gemma4:e2b`. It checked:

- Both books: 27 Little Prince chapters and 35 Hitchhiker paper-book lessons.
- Actual Italian, French and English speech, both Italian teacher voices,
  Whisper recognition and Gemma audio input.
- A real selected-word translation, spoken introductions for both books and
  a 37.7-second narrated section with 107 aligned words in a mobile-size browser.
- Saved notes across restart and the documented backup/restore commands,
  including restored file ownership.
- HTTPS on the computer's Wi-Fi address, verified against the installation's
  certificate authority, with unrelated Host/Origin requests rejected.
- App/model restart and real teacher replies on an internal Docker network with
  no internet route. These checks ran inside the container because Docker's
  internal network does not publish host ports; normal published-port startup
  was tested separately.

The existing native installation's 103 human recordings and timings remained
available across all 27 chapters. A browser check verified the actual narrator,
normal/slow playback, highlighting and exact pause/resume with separate teacher
audio. Isolated fixture tests cover guided progression and selected-text races
without changing live learner records.

The phone QR regression independently decodes rendered canvas pixels with jsQR.
It checks native and portable addresses, custom ports, Wi-Fi address changes,
320/390/844-pixel layouts and generation without internet. Network polling
preserves unsaved settings and does not request model health or learner state.
The QR generator is bundled locally; the decoder is only a test dependency.

Floating reading controls are checked in a mobile browser with real audio
elements and synthetic microphone input. Tests verify exact teacher/narrator
pause positions, interruption before microphone permission resolves, queued
speech cancellation, contextual French/Italian clarification, small viewports
and controls that remain reachable while scrolling. These checks do not replace
testing a physical phone's keyboard or microphone.
Selected-word playback tests check measured seek positions before first play,
reuse of the same recording, slow playback, dismissal outside the selection
and honest handling of audio without reliable word timing.
Selection tests also verify that translations, explanations and spoken or
typed questions stay beside the quote without moving the page. They exercise
Italian playback, both translation voices, transcript correction and replay
after a browser blocks audio. Python tests check that a failed local runner
gets one CPU retry within the original timeout.
The seek browser fixture serves real WAV files through the app's byte-range
handler. An additional native check sought the saved human narration to exactly
17.2 seconds at normal and 0.8 speed, with no learner-history writes. Audio is
streamed in bounded chunks instead of loading the whole recording into memory.

Language-curriculum checks cover 215 passage-specific prompts across both Little
Prince editions, the 27 chapter question pairs, exact bundled-text quotations,
and preservation of original answers under revised questions. Isolated browser
tests verify the answer archive, notebook, guided sequence and French/English
layouts. Four checks with the installed `gemma4:latest` confirm correct French
and English meanings, an original Italian example, and correction of a wrong
meaning; they use disposable learner data.

Page-navigation tests use real temporary storage. They cover previous/next pages,
chapter boundaries, paper-book chapters, answer drafts and bookmarks, failed-save
recovery, disabled audio controls during a pending save, and cancellation of old
audio requests. Turning pages does not award completion. The controls fit 320px
and 390px mobile viewports. Touch-selection tests also cover browsers retaining
an unchanged native text selection after a tap elsewhere, while preserving taps
on the selected text and its adjustment handles.

Mixed-language speech checks cover French/Italian/English ordering, complete
feedback text, Markdown cleanup, saved replay, guided replay, long responses and
pause/cancellation between voice segments. The browser test uses real temporary
storage and the speech HTTP handler. Local Gemma checks include selected phrases
absent from its formatting examples; actual Piper WAV generation verifies all
three installed voices. Language annotations still come from the teacher model:
these checks verify routing and sampled replies, not every possible explanation.
Plain translations have a separate prompt and use one target voice throughout.

## Italian series and library checked on 19 December 2026

- The translator’s EPUB yielded 122 ordered chapters in six volumes. All 5,648
  pages preserved the extracted words, with three exercises per page and two
  review questions per chapter. The quoted exercises matched the corresponding
  pages. All 122 PDF links matched chapter headings in the 2,304-page PDF.
- A phoneme check for Nicola and Giorgio covered 652,511 spoken tokens in each
  voice. Actual WAV checks covered 400 Nicola pages and 637 Giorgio pages,
  including the first two pages of every chapter where present. Every stored
  marker matched the text in order and stayed within the clip. Remaining pages
  render locally when needed. These checks do not rate accent or expressiveness.
- Mobile Chromium loaded all six volumes over the host’s Wi-Fi HTTPS address.
  Three seeks on each opening page highlighted the requested word. An isolated
  phone test also swiped through the shelf, checked automatic next-page
  preparation and verified that it leaves the bookmark and completion alone.
- On the test computer a new 100-word page in chapter 122 took 14 seconds
  with Nicola and 2 seconds with Giorgio. Reusing the saved recordings took
  under 10 ms. While Nicola rendered, the teacher returned a short French
  speech clip in 0.65 seconds. Hardware, load and text length affect these times.

## Offline narration and page choices checked on 17 December 2026

- Both learner profiles found all 408 digital Guida pages ready for both
  narrators. Each set of timings matched all 47,088 spoken tokens in order,
  within its WAV files. Nicola ran for 320.2 minutes and Giorgio for 320.7.
  Coverage alone cannot verify pronunciation or perceived expressiveness.
- At 1,060 paragraph breaks followed by dialogue, the median quiet interval
  measured 520 ms with Nicola and 419 ms with Giorgio. Measurements used
  5 ms audio windows below −40 dBFS near the word boundaries.
- A touch-enabled Chromium viewport at 390 × 844 used a temporary learner
  with real recordings. Checks covered word tracking, a French page prompt,
  opening a single question, continuing playback, changing pace and switching
  narrators while playing and paused. The local Wi-Fi HTTPS service returned
  byte ranges for both voices and for the imported Little Prince recording.
  These checks used the host computer. A physical phone was not tested.
- Isolated browser tests also check that selecting text suspends automatic
  page turns and skipping exercises preserves the learner’s completion record.

## Private editions checked on 15 December 2026

- The native PDF import preserved the ordered narrative text of the 35 chapters,
  including the prologue. All 408 passage questions matched their section hashes.
  No book text, audio or learner records are in the test fixtures.
- Both profiles played the same 408 local Giorgio clips at normal and slow speeds
  without resynthesis. The 47,088 spoken tokens had measured phoneme boundaries.
  This checks timing coverage. Pronunciation was sampled on three passages.
- Across the 103 local Little Prince recordings, 12,913 of 13,148 spoken tokens
  received automatic markers, up from 12,413. Coverage does not establish that
  every timestamp is accurate.
- Chromium used the computer’s Wi-Fi HTTPS address and real recordings to
  check playback, three seek positions per book, highlighting and pause. The
  separate phone regression restores a bookmark saved before digital import,
  checks that the book opens with text and synchronized audio, and tests
  deliberate switches to paper. It also checks separate notes and bookmarks
  when the digital file disappears and returns, translation targets and replay.
  Local Gemma checks covered page, selection, exercise and transcript translations
  in French and English and voice changes for Italian examples.

## Performance sample

On the development computer, limiting Piper's CPU pools and disabling idle
spinning reduced worker threads from **47 to 5** with three voices loaded.
For five warm Italian samples of roughly four seconds of audio, median synthesis
time changed from **0.180 to 0.158 seconds**; median process CPU time from
**2.99 to 0.28 seconds**. This measures speech synthesis, not AI response latency,
and is a one-machine sample rather than a speed guarantee.

Model metadata caching avoids repeat `/api/show` requests while still checking
the installed inventory, changed model digests and cloud-model restrictions.
Health refreshes preserve unsaved settings. Portable CPU limits adapt to
Docker's available cores, and model generation remains serialized.

In one CPU-only portable run, 11 UI state requests during a real teacher reply
averaged **3.6 ms**, with a **5.6 ms** maximum. This checks server responsiveness
on the development computer; it does not measure phone network latency.

## Repeat checks

Run these commands from the repository folder:

```bash
python3 -m unittest discover -s tests -q
bash -n start_portable.sh stop_portable.sh
node --check web/app.js
node --check web/story.js
docker compose config --quiet
```

On Windows:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/test_portable_windows.ps1
```

Browser scripts use an externally supplied Playwright/Chromium installation;
it is a development tool, not an application dependency. See the
[detailed test commands](USER_GUIDE.md#validation). Temporary Docker tests must
remove their own containers, volumes, images and builder; never prune unrelated
Docker resources.
