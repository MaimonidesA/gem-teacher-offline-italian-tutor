# Parliamo usage and native Linux reference

Android · [Français](../DEMARRAGE.md) · [Italiano](../AVVIO.md) · [English](../QUICKSTART.md) · [Windows or Linux with a phone](../INSTALL.md#use-your-phone)

This detailed reference describes the original native Linux installation.
For the portable Windows/Linux package, start with [INSTALL.md](../INSTALL.md).
Run the commands below from the repository folder, not the `docs` folder.

Parliamo is a local language tutor. Practise with Sofia or Serena in guided
lessons or the coffee room. Your computer runs Gemma and keeps the profiles,
conversations and notebooks for your household.

## Learn English with French or Italian support

1. Select **English** in the top bar beside the flag.
2. Choose **Français** or **Italiano** in the support menu. This sets the
   language of instructions, hints, translations and new feedback.
3. Tap the English phrase or its translation on the home page to hear it.
   Pick a topic to start a guided lesson, or open the coffee room to chat.
   Type a reply or tap the microphone to speak. Tap again to send.
4. Use **Écouter FR** or **Ascolta IT** under an English sentence to hear the
   translation. Save useful phrases in your notebook. Each of the eight
   lessons includes three goals, a grammar note and a spoken English example.
5. For books, open **Livres hors ligne** or **Libri offline**. When connected
   to your teacher, select a passage and open it in the tutor. You can listen,
   translate, request an explanation or ask a question by text or voice.
   The teacher receives the selection when you ask and keeps it out of your
   conversation history. The microphone on a phone needs HTTPS and permission.

Both teachers share the installed English voice. In preferences you can
choose a different default correction language. Switch the flag back to
**Italiano** to return to your Italian course. Each course remembers its
support choice, working level, progress and notebook for your profile.

## Two Italian voices, one conversation

Choose **Sofia** or **Serena** in the teacher bar. Use **Listen to a sample**
to hear the same Italian example before selecting either teacher. Your choice is
saved separately for each learner. Switching changes the teacher's name, manner
and Italian voice while retaining the current conversation, draft, lesson progress
and shared learning notes. Older messages keep their original teacher label.

Under an Italian sentence or correction, **Another voice / Autre voix** lets
the other teacher read the exact same text. It only synthesizes speech:
no extra Gemma request, translation, progress award or change to your main teacher.
Regular and slow replay retain the original speaker when that voice is available.
Both teachers share the same French and English voices.

Sofia retains Paola. Serena uses
[committa's Serena high-quality Italian Piper model](https://huggingface.co/committa/it_IT-serena-high),
documented as a female Standard Italian voice trained on synthetic Italian speech.
It uses the model's supplied pronunciation settings, including noise scale 0.6
and noise width 0.4. Neither teacher is advertised as Roman or Sicilian.

The old Aurora and Leonardo voices were removed after poor listening results.
Saved preferences for those teachers fall back to Sofia. Historical messages keep
their names and all learning data; their replay uses your current teacher, with
a visible notice. The installer no longer downloads the rejected models.
Riccardo was also evaluated but not enabled because its Italian transcription
check performed worse. Automated transcription is only a screening check, so
use the sample buttons to judge clarity before a lesson.

After preparing Piper, install Serena once (about 114 MB):

```bash
python3 scripts/install_teacher_voices.py
```

This explicit installation step needs internet access. It downloads a pinned ONNX
model and its matching configuration, checks both SHA-256 hashes, and saves attribution under
`runtime/voices/`. Normal teacher switching and playback work entirely offline.
Unavailable voices are disabled in the teacher bar. During normal app use, speech runs on CPU in
one worker, with at most three loaded voices and a shared 150 MB conversation
audio cache. Story Time narration is retained separately for offline reading.
Gemma remains the single shared GPU model.
Previously downloaded `serena.onnx`, `serena.onnx.json`, and `serena-MODEL_CARD.md`
can instead be installed offline using `--source-dir /path/to/files`.

## Install from source

The repository contains the application, artwork, launchers and tests. Model
weights, speech runtimes and personal learning records are **not included**.

Requirements:

- Linux and Python 3.10 or newer. The application server uses the standard library.
- A local Ollama service on `127.0.0.1:11434` with an installed Gemma model.
  The default model tag is `gemma4:latest`; the app never downloads it automatically.
  Direct microphone input needs a model and Ollama version that support audio.
- A recent browser. The optional desktop window uses Brave, Chrome or Chromium;
  dock installation targets GNOME. A GPU with enough memory is recommended.

```bash
git clone https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor.git
cd gem-teacher-offline-italian-tutor
./start_teacher.sh
```

Open `http://127.0.0.1:8765`. Typed conversations work with the local model;
disable **Écouter les réponses de Sofia / Play Sofia’s replies** in preferences
until speech assets are installed. Use `./run_teacher.sh doctor` to check them.
No Python package installation or JavaScript build is needed for the server.

For spoken output, prepare these local files before enabling voice playback:

```text
runtime/piper/                 Piper Python package and its dependencies
runtime/voices/it.onnx         Italian Piper voice
runtime/voices/it.onnx.json    matching voice configuration
runtime/voices/fr.onnx         French fallback (UPMC, speaker 0)
runtime/voices/fr.onnx.json    matching voice configuration
runtime/voices/en.onnx         English Piper voice
runtime/voices/en.onnx.json    matching voice configuration
```

The tested Piper runtime is 1.4.2 and must match the Python interpreter running
the app. Keep its license notices and each voice's model card with the assets.
See [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) for the tested components.
Whisper is optional: only its fallback mode needs `runtime/whisper/bin/whisper-cli`,
`runtime/whisper/lib/` and `runtime/whisper/ggml-small.bin`. Native Gemma audio
does not use Whisper. Asset installation may need an internet connection once;
the prepared application runs offline.

`scripts/bootstrap_local.py` is an optional copy helper for the author's existing
local asset layout, documented below. It is not a general dependency installer.
You can supply compatible assets directly without installing GemRadio or Voice
Typing. Desktop installation is optional: run `./install_desktop.sh` after setup.

### British English voice

Parliamo uses **Cori** for English translations and explanations. Adjust
**Speaking speed** in Settings to change the pace for all teacher voices.
To add Cori to an older native installation,
run this once while online (about 64 MB). Docker users can follow the
[portable instructions](PORTABLE.md#british-english-voice).

```bash
python3 scripts/install_speech_assets.py --english
```

Add `--check` to verify the files offline. The original Jenny voice remains
available if Cori is missing.

### French voice

Parliamo prefers **SIWIS** for French translations, explanations and lessons.
To add it to an existing native installation, run this once while online
(about 63 MB). Docker users can follow the [portable instructions](PORTABLE.md#french-voice).

```bash
python3 scripts/install_speech_assets.py --french
```

The installer checks the voice, configuration and model card before saving
them under `runtime/voices/`. Add `--check` to verify the files offline.
If SIWIS is unavailable, the original UPMC voice still works.

## Start

After running `./install_desktop.sh`, **Gem Teacher** appears in the applications
menu and GNOME side dock. Click its green book-and-speech icon to start the tutor
in its own window. The window uses a dedicated browser profile, separate from
your normal browser. It starts the local server automatically.

```bash
./open_teacher.sh             # open the dedicated desktop window
./install_desktop.sh          # install/reinstall the launcher and pin it
./install_desktop.sh --uninstall  # remove the shortcut; keep learning data
```

Closing the window leaves the lightweight local server available; the model
keeps its normal idle timeout. Right-click the dock icon and choose **Stop teacher
service**, or run `./stop_teacher.sh`, to stop the service.

The original browser/terminal launchers are also available:

```bash
./start_teacher.sh       # starts the local service and opens your browser
./stop_teacher.sh        # stops only Parliamo and its speech worker
```

Open **http://127.0.0.1:8765**. By default, the application is bound to loopback.
Optional Wi-Fi sharing is described below. A recent Chromium-based browser is
recommended for microphone capture. Grant microphone permission when you want
to speak. The app also works with typed replies.

Other commands:

```bash
./run_teacher.sh          # foreground server; Ctrl-C to stop
./run_teacher.sh doctor   # actual model, GPU placement and speech availability
./start_teacher.sh --no-browser
python3 scripts/launcher.py status
```

The existing system Ollama service must be running on `127.0.0.1:11434`.
No API key, online account, Python package installation, JavaScript build, CDN,
or internet connection is required to run the prepared project.

## Use your phone on the same Wi-Fi

On the computer, enable the saved LAN setting:

```bash
./stop_teacher.sh
./start_teacher.sh --lan --no-browser
```

For **Android books**, use [Phone QR](READER.md#connect-a-computer) to pair
the reader. For **live lessons in a browser**, open **Preferences → On my
phone** on the computer and enter the displayed
setup address in your phone's browser. It looks like
`http://COMPUTER_WIFI_IP:8765/phone.html`. The setup page explains how to download
and trust this computer's **Gem Teacher Local CA** certificate on iPhone/iPad or
Android. This is a one-time step on each phone. Then open and bookmark the secure
address shown there, `https://COMPUTER_WIFI_IP:9443`, choose your profile, and allow
the microphone. Typing, recordings, hands-free conversation and local speech use
the same backend as the desktop. If the browser blocks playback, **Tap to listen**
resumes the prepared audio.

For later sessions, open **Gem Teacher** from the computer's dock, then open the
secure bookmark on your phone. Wi-Fi sharing stays enabled; no special command
is needed. Closing the desktop window leaves the server running, but after a
computer restart you must open Gem Teacher again. To start just the server without
opening its window, run `./start_teacher.sh --no-browser`.

The HTTP desktop address remains available. Phone microphone capture needs a
trusted HTTPS origin; simply bypassing a certificate warning is not the setup.
See [MDN's microphone requirements](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia),
[Apple's certificate trust instructions](https://support.apple.com/102390) and
[Google's certificate installation instructions](https://support.google.com/pixelphone/answer/2844832).

Wi-Fi sharing uses Linux `ip` and `openssl`, creates its certificates locally,
and contacts no certificate service. The private CA and keys stay under ignored
`data/tls/` with restricted file permissions. Keep that folder in private backups
to preserve existing phone trust. The server checks for Wi-Fi/Ethernet changes
every five seconds, including when it starts before Wi-Fi is ready or the computer
wakes from sleep. Its server certificate renews for a new address while retaining
the same CA, without restarting the teacher or loading another model. The phone
addresses in Preferences update automatically. If your bookmark uses an old IP,
open the new address shown there; no certificate reinstall is needed.

Only the local Wi-Fi/Ethernet subnets are accepted; VPN and virtual-network
interfaces are excluded. Host and Origin checks still apply. Profiles are shared
with devices on that network, without account passwords. No router port forwarding
is needed. Keep the computer awake and both devices on the same non-guest Wi-Fi.
If a host firewall is enabled, allow TCP 8765 and 9443 from your Wi-Fi subnet.

When Avahi is available, Preferences and phone setup also show a stable
`https://COMPUTER_NAME.local:9443` bookmark. This name follows DHCP/router address
changes, and is included in the existing locally signed certificate; the trusted
CA is preserved. No extra model, server, or GPU memory is used. On networks that
block mDNS, use the current numeric address displayed alongside it. Start the
desktop app before connecting, keep the computer awake, and avoid guest/client
isolation or VPN settings that block local devices. An old numeric bookmark
cannot follow a change of router.
If a browser sends ordinary HTTP to the secure port, the server redirects GET/HEAD
navigation to HTTPS instead of dropping the connection. Learning data and
microphone access continue to use the secure connection.

Both listeners run in one process, sharing one speech worker and the same Ollama
model. No second model or extra GPU allocation is created. Model calls are
serialized, so a second device waits or receives a busy message while the first
is generating; it does not compete with another teacher generation. Wi-Fi adds
transport latency, which depends on the network. A microphone selection saved on
the desktop falls back to the phone's default microphone if that device is absent.

To return to computer-only access, stop the service and run
`./start_teacher.sh --localhost`. `--lan`/`--localhost` are remembered in
`data/network.json`; `PARLIAMO_LAN=1` and `PARLIAMO_HTTPS_PORT` provide process-level
overrides for isolated testing. Neither mode exposes the Ollama service itself.

## Local learner profiles

Click the profile name at the top (or at the bottom of the sidebar), then
**Ajouter un profil / Add a profile**. Enter a name and choose French or English
support. There is no fixed profile limit, and no online account or password is
needed. Profiles separate learning records on this computer; they are not
password-protected logins.

Your original history belongs to **Mon profil**. Use **Renommer mon profil /
Rename my profile** to give it your name. New profiles start with their own empty
history, notebook and teacher memory, Italian at A1, and independent preferences.
Conversations, corrections, XP, streaks, levels, review schedules, feedback and
exports stay with their learner. Returning to a profile restores its last chat;
an unsent reply is kept while switching profiles in the same window. The browser
remembers the last selected profile when reopened. Separate open windows keep
their own active profile, and an ongoing reply always saves to its original
learner. Finish or stop a reply before switching in that window.

All profiles share the installed model and voices, so adding learners does not
duplicate model files or require more GPU memory. One model response runs at a
time, as before.

## Learning

- Italian is selected initially. Switch to French or English at the top.
  Each language has separate practice progress, notebook and working level.
- Choose one of eight topics: introductions, cafés, directions, food,
  daily life, travel, storytelling and free conversation. Every topic is open.
- French is the default support language. Switch support in the top bar
  or preferences. Italian learners can choose French or English. English
  learners can choose French or Italian. The next reply uses the new choice,
  including in resumed chats and the coffee room. Your unsent draft stays
  in place and earlier messages keep their original language. In Italian
  lessons with French support, **Help in English** offers temporary help.
  **Plus simple** revisits the basics and **Un petit indice** provides a hint.
- A completed learner reply earns 10 XP; lesson openings and help actions do not.
  Every guided lesson shows **three concrete objectives** above the conversation.
  The existing phrase reviewer also checks the current objective, using a quote
  from your actual reply. Clear meaning with small errors can count; unrelated
  answers, hints, and unavailable feedback do not. These remain model judgments,
  not certification. The app gives the next unfinished task after the review,
  so the role-play cannot keep asking for variants of an already completed task.
  Once all goals are demonstrated, the teacher **announces completion aloud**
  (when automatic speech is enabled), saves the recap, and offers continued chat,
  the recap and vocabulary, or the next unexplored topic. Open-microphone mode
  pauses at this milestone; you can turn it back on to continue talking.
- **Finish this session / Terminer la séance** saves an early stopping point
  after your first reply. Unmet goals remain visible and do not count as a
  successful lesson. **Resume the goals / Reprendre les objectifs** reopens
  that same lesson and keeps its checked goals. Completion and vocabulary review
  never add extra XP. Failed or incomplete generations earn no XP. Practice
  streaks follow the computer's local date. Previous lesson completions retain
  their credit and are labelled as predating detailed objective tracking.
- Each Italian lesson includes a short **grammar break**, with an example tied
  to the topic and the session's working level (A0/A1 or A2 and above). Examples
  include singular/plural forms, articles, polite requests, agreement, and tenses.
  Both French and English explanations are available immediately, offline.
- **My notebook → My lessons & vocabulary** keeps each lesson's recap, evidence,
  grammar note and up to **12 topic or conversation expressions**. Practise them
  with reveal-and-recall cards, listen to them, or save individual expressions to
  the notebook's spaced reviews. Lesson-card practice records remembered/needs
  practice per day without awarding XP. Vocabulary and the completion recap stay
  fixed when you continue chatting; the conversation's separate notes keep
  updating. All lesson resources belong to the selected learner profile.
  No extra model inference is needed for checklists, grammar cards, completion
  announcements, or vocabulary practice.
- When a lesson finishes, the teacher creates a **What we learned / Ce que nous
  avons appris** summary: skills demonstrated, useful phrases, grammar reminders,
  actual corrections, and one next step. It is saved in the conversation and the
  recap, and read aloud when automatic speech is enabled. **Listen to the summary**
  replays it later. A single local model call runs at the end of the lesson;
  reopening or replaying the saved summary does not regenerate it. Early endings
  distinguish unfinished goals. Older lessons offer **Prepare the teacher’s
  summary**. A summary uses the lesson boundary, excluding later free conversation.
  If generation is unavailable, a recap assembled from saved learning is kept.
- Each new learner reply receives a written feedback card beneath the sentence:
  a score out of 5, meaning clarity, a corrected phrase when needed, and a short
  explanation. **Default correction language** in preferences
  sets the language of new feedback. Correct
  phrases receive 5/5. Replay a correction using its speaker button. Scores are
  model estimates based on the typed phrase or audio transcript, not acoustic
  pronunciation measurements. Historical replies without ratings stay unrated.
  Each card offers reading and listening in both available support languages.
  Reading changes the displayed explanation. Listening shows and speaks
  the explanation in that language. The original language is
  read directly; the other language is translated locally once and cached per
  message and language. Earlier feedback keeps its original language until you
  select another version. Scores and progress never change when reading or listening.
- **Le fil avec Sofia** shows a compact summary, strengths, points to revisit and
  a next practice step. Notes carry into later lessons and update as you talk.
  Resume completed conversations from progress history or the lesson recap.
  The home page prioritizes unfinished lessons and unexplored topics.
- Sofia adjusts task difficulty using recent responses and carries relevant
  corrections into later lessons. A lesson can suggest a different working
  level; you choose whether to adopt it. These are practice estimates, not CEFR
  certification or an objective pronunciation test.
- **Garder** opens an editable phrase card with translations and a note.
  **Traduire cette expression avec Sofia** runs a focused local translation
  into your support language, independently of the lesson response.
  Notebook reviews use intervals of 1, 3, 7, 14 and 30 days for remembered
  expressions; missed expressions remain due.
- **Une touche d’humour** enables occasional gentle humor; it is on initially.
- **Ce que Sofia devrait retenir** supplies persistent teaching preferences.
  **Une remarque** saves feedback alongside a response. Export includes both
  for future lesson design with a better model.

## Coffee room

Open **Le salon café** in the sidebar or from the home page. Enter any topic in
French, English or Italian, choose a conversation starter, or simply join Sofia
and begin talking. Discuss your mathematics books, a novel, cinema, an idea or
your day. This is an open conversation at your chosen language level, without a
lesson agenda or completion target.

Sofia follows the content while the existing phrase feedback, corrections,
translations, microphone, notebook and compact memory remain available. **Changer
de sujet** starts a new thread of discussion inside the same saved chat. Subject
selection and switching are not graded and earn no XP; actual replies count as
language practice, without increasing the number of completed lessons. **Les
autres tables** returns to the coffee-room entrance, where previous chats can be
resumed. Guided lessons remain in the normal learning path.

## Voice conversation

Click the microphone, speak, then click again to send. **Voix ouverte** sends
your turn after a short pause (650 ms by default; adjustable). The mic pauses
while Sofia generates and speaks, then reopens. The stop button interrupts the
response/playback and disables open-mic mode. Use headphones for the best sound.
Switching tabs or hiding the browser pauses microphone capture.

Ordinary replies speak the target language. Lesson introductions and requested
help can speak French or English. **Écouter FR** and **Listen EN** beneath each
Italian sentence translate and play that exact sentence when clicked, with the
translation also displayed. Translations are cached locally. Automatic translation
playback is off initially and can be enabled in preferences. Replaying Sofia also
respects this setting; the small language speaker button plays a selected segment
explicitly.

For a single French word, the voice can read it at the end of a phrase and
use the pause to isolate it. You hear just the word. To slow down all teacher
speech, choose **Preferences → Speaking speed → A little slower** (**Débit de
la voix → Un peu plus lent** in French).

**Slow IT / IT lent** repeats the original Italian sentence with slower local
speech synthesis. It is also available beside corrected Italian phrases. This
does not change the voice-speed preference, score or conversation. The ordinary
Italian replay and French/English translation buttons remain available.

```text
microphone → local 16 kHz mono WAV → Gemma native audio input
                                         ↓
                         transcript + streamed teaching sentences
                              ↓                         ↓
                    local phrase review       persistent Piper worker
                              ↓                         ↓
                    score + correction             browser playback
```

Gemma receives one bounded utterance, not repeated overlapping buffers.
Clips stop at 28 seconds, below the model's 30-second limit. Text and complete
sentences stream progressively; Piper can speak the first sentence while Gemma
finishes the response. A short, separate local Gemma review evaluates the current
phrase after the dialogue streams, so it can overlap speech playback. Audio is transported through Ollama's `images` field,
as supported by the installed runtime. The app verifies the selected model's
`audio` capability rather than assuming all models accept it.

The optional **Whisper puis Gemma** mode uses the copied multilingual Whisper
small model. This installed Whisper build runs on CPU. Running both listeners
simultaneously is intentionally not part of the default pipeline: it would
increase contention and create competing interpretations of your turn.

Gemma generates text; **Piper** supplies the Italian, French and English voices.
Piper runs on CPU, leaving GPU memory for Gemma. There is no browser/cloud speech
recognition or remote speech synthesis. This is turn-based voice conversation,
not full-duplex continuous audio streaming.

## Model and measured performance

The default is the existing local **`gemma4:latest`**, reported by Ollama as
**8.0B Q4_K_M**. No model was downloaded, replaced, or silently substituted.
The installed model digest begins `c6eb396dbd59`; the local Ollama version is
`0.30.7`. The `latest` tag is not automatically refreshed from the internet.

On this RTX 4070 Laptop GPU (8 GB), Ollama reported **100% GPU model placement**
with the tutor's 4,096-token context. Requests explicitly set `think:false`,
bound conversation history, and keep the model warm for 15 minutes. Other
applications can still contend for resources; close them yourself for the most
consistent performance. Parliamo does not stop other apps or unload their models.

Validation on 15 October 2026 with phrase feedback enabled: warm text replies
started streaming a complete teaching segment in about **1.0–1.2 seconds**;
full responses including the separate phrase review took about **5.9–6.4 seconds**
in the sampled conversation. Generation was around 56–58 tokens/s. The focused
review itself took approximately 1.4–2.3 seconds in isolated checks.

These are sample measurements, not latency guarantees. They exclude recording,
silence detection, synthesis and playback. A cold model takes longer. The UI shows
first-token and complete-turn timings, including review, for each turn. A complete
sentence takes longer than the first token because synthesis needs its text.

## Data and independence

```text
teacher/              Python standard-library server, model, speech and SQLite
web/                  HTML, CSS, JS, local SVG artwork and audio worklet
runtime/              Piper packages, installed voices, Whisper binary/libs/model
data/learning.sqlite3  conversations, progress, phrases, reviews and preferences
data/speech/          generated voice cache, capped at approximately 150 MB
data/server.log       local service request log (no request bodies)
scripts/              launcher, one-time bootstrap and opt-in validation
tests/                persistence, streaming, audio and HTTP boundary tests
```

No runtime code imports Voice Studio or GemRadio, and no app code points into
either checkout. The system Ollama service/model store, Python and OS libraries
are normal shared runtimes. Speech packages and model files are copied, not
symlinked. This prepared runtime is for this Linux/Python installation; copying
it to a different operating system may require compatible native packages.

On a computer with the author's existing asset layout, rebuild the speech
runtime with:

```bash
python3 scripts/bootstrap_local.py
```

Only that bootstrap reads the installed assets in `~/piper-gpu`,
`~/Voice_typing/piper_voices`, and `~/whisper.cpp`. After copying, those source
projects are not needed by the tutor. `runtime/` and personal `data/` are ignored
by Git. Keep `runtime/` when making an offline copy of the prepared application.

Recordings are processed in memory; the Whisper fallback uses temporary files
that are deleted after processing. Transcripts and conversations persist in
SQLite. Teaching memory replaces a fixed-size note (at most 1,700 characters of
JSON per language and session; up to 1,000 characters supplied to the model).
Only eight recent messages enter the bounded model context. The conversation UI
loads the latest 80 messages; older exchanges stay in SQLite and in the export.
The complete lifetime transcript is never loaded into the model. Speech output
is cached locally. Browser localStorage remembers the selected profile and each
profile's last session ID; sessionStorage keeps drafts when switching profiles.
HTTP requests to Ollama bypass proxy environment variables;
cloud models are rejected. Application requests are limited to loopback or the
explicitly enabled LAN interfaces, with matching Host and Origin checks.

Use **Exporter mes données** for a portable JSON export of the current learner,
including their profile name and ID. The original profile stays in
`data/learning.sqlite3`; the profile directory is `data/profiles.sqlite3`, and
additional learners have separate databases in `data/profiles/`. For a complete
backup, stop the app and copy these files and directory together; restore them
while the app is stopped. Keep private learning data out of shared source copies.

## Validation

```bash
python3 -m unittest discover -s tests -v
node --check web/app.js
```

Real model checks deliberately use an isolated learner profile:

```bash
PARLIAMO_DATA=/tmp/parliamo-validation PARLIAMO_PORT=8766 ./start_teacher.sh --no-browser
python3 scripts/live_smoke.py --url http://127.0.0.1:8766
PARLIAMO_DATA=/tmp/parliamo-validation PARLIAMO_PORT=8766 ./stop_teacher.sh
```

Optional browser checks use an already installed Playwright/Chromium runtime;
neither is an application dependency. Set `PLAYWRIGHT_MODULE` and
`CHROMIUM_PATH`, then run `node scripts/browser_check.cjs` (clean main profile)
or `node scripts/browser_flow.cjs` (isolated test server and generated test WAV).
The continuity checks use a separate test server at port 8767:
`python3 scripts/live_continuity.py --url http://127.0.0.1:8767`, followed by
`node scripts/browser_continuity.cjs`. The microphone check accepts
`PARLIAMO_TEST_URL=http://127.0.0.1:8767 node scripts/browser_voice_check.cjs`.
For the coffee-room flow, start an isolated profile on port 8768, then run
`node scripts/browser_coffee.cjs` with the same Playwright environment variables.
Support-language checks use an isolated profile on port 8769:
`node scripts/browser_support_language.cjs` verifies both directions, English help,
existing chats, preferences, draft preservation and mobile layout.
Profile checks use an empty isolated data directory on port 8770:
`node scripts/browser_profiles.cjs` checks three learners, account switching,
separate memories/progress/preferences, exports, multiple windows and mobile layout.
Phone validation uses isolated HTTP port 8771 and HTTPS port 9444 with
`PARLIAMO_DATA=/tmp/parliamo-phone-validation PARLIAMO_PORT=8771 PARLIAMO_HTTPS_PORT=9444 ./start_teacher.sh --lan --no-browser`.
`scripts/browser_phone.cjs` exercises slower Italian replay, English explanation
audio, blocked-playback recovery, layouts from 320 to 1440 pixels, and a synthetic
HTTPS microphone conversation. It expects a synthetic input WAV at
`/tmp/parliamo-phone-microphone.wav`. Browser certificate errors are ignored only
in this isolated browser test; certificate-chain and IP validation are checked
separately using the generated CA with a verifying TLS client. Real phones must
complete the trust steps themselves.
Reports/screenshots are saved under ignored `artifacts/`.

`scripts/browser_teachers.cjs` uses an isolated instance on port 8772 with a saved
Italian conversation containing a correction. It checks real local playback,
teacher switching without losing a draft, speaker labels in history, separate
learner preferences, a real Gemma identity reply, and 320–1440 pixel layouts.
Run it with the same `PLAYWRIGHT_MODULE` and `CHROMIUM_PATH` variables as the other
browser checks. The unittest suite also verifies cache separation between voices,
unchanged progress after replay, and rejection of unknown teacher IDs.

The lesson-goal and vocabulary checks use an isolated server on port 8773:

```bash
PARLIAMO_DATA=/tmp/parliamo-lessons-validation PARLIAMO_PORT=8773 ./start_teacher.sh --no-browser
python3 scripts/live_lessons.py --url http://127.0.0.1:8773
node scripts/browser_lessons.cjs  # with PLAYWRIGHT_MODULE and CHROMIUM_PATH set
PARLIAMO_DATA=/tmp/parliamo-lessons-validation PARLIAMO_PORT=8773 ./stop_teacher.sh
```

The live check creates its own test learner. It exercises unrelated replies,
all three café goals, the spoken completion, continued conversation with a frozen
recap, and early finishing without false completion credit. Browser checks cover
French/English goals, listening, vocabulary practice saved across reloads,
resuming unfinished goals, next-lesson navigation, and phone widths down to 320px.

For lesson summaries and bilingual correction controls, use a separate instance:
`PARLIAMO_DATA=/tmp/parliamo-summary-validation PARLIAMO_PORT=8774 ./start_teacher.sh --no-browser`,
then `python3 scripts/live_summaries.py` and `node scripts/browser_summaries.cjs`
with the same browser environment variables. These check real local summaries,
saved correction examples, separate text/audio controls, both languages, cached
recaps, automatic/manual summary playback, and phone layouts. Stop that test
instance with the same data and port variables when finished.

## Technical references and attribution

- [Google Gemma 4 model card](https://ai.google.dev/gemma/docs/core/model_card_4)
  and [native audio guidance](https://ai.google.dev/gemma/docs/capabilities/audio).
- [Ollama Gemma 4 model library](https://ollama.com/library/gemma4).
- Local Voice Studio translation flow inspired explicit language handling and
  streamed responses. GemRadio inspired the native audio adapter, small explicit
  context, `think:false`, and isolated persistent Piper worker.
- See [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) for component attribution.

The interface and artwork are original; Parliamo is not affiliated with
Duolingo or Talkpal.

## License

The application source and original artwork are available under the
[MIT License](../LICENSE). External model weights, voices and runtime packages
retain their own licenses and are not distributed in this repository.

Related projects by the same author:
[GemRadio](https://github.com/MaimonidesA/gemradio-offline-ai-radio) and
[Voice Typing / Voice Studio](https://github.com/MaimonidesA/open-source-voice-typing-and-text-to-speech-linux-ubuntu22-gui).

## Story Time · Lire ensemble

Open **Lire ensemble / Story Time** beside the coffee room. Swipe the shelf
or use its arrows, then tap a cover. A gold bookmark shows your current book.
Read in **Italian** with French support and optional English. Book selections,
chapter positions, answers, discussion history and recordings are independent
for each book and learner. Changing books stops the reader, teacher and microphone.
Hitchhiker includes **35 paper-book lessons**, aimed at **B1+/B2**, for reading from
your own Italian copy. Each has an original preparation prompt, a short chapter
context, questions about comprehension and interpretation, and a language exercise.
No novel text or audiobook is bundled for it. The lessons follow the standard first
novel's numbered chapters; compare chapter numbers with your printed edition.

In a paper lesson, read one or two sentences aloud to the teacher, pause for
feedback, answer by typing or speaking, and discuss what you read. French support
and optional English apply to questions and explanations. The teacher listens to
your actual recording; it has no digital book passage to compare against and does
not grade missing words against the short teaching summary. Pronunciation feedback
requires actual audio evidence; transcription-only feedback concerns words and
meaning. Brief context is available separately after reading to limit spoilers.

Your chapter answers, teacher exchanges, completion and **notebook notes** are
saved locally for the active learner. Save notes before leaving; print the current
lesson or the whole notebook from the paper lesson to keep a worksheet or PDF with
your questions, answers and feedback. Printing does not complete lessons. The
notebook works without requesting a new model response, and its stored data is
included in the existing export. The PDF workflow below preserves paper lessons.
Using **Add an edition** with the paper book selected can replace those lessons.
Review the replacement warning before continuing.

### Six-volume Italian HPMOR edition

The [portable installation](../INSTALL.md) downloads the six books and Nicola
automatically. For an older installation or an interrupted book download,
[run the update](../INSTALL.md#update) while online.

On **native Linux**, run this once from the project folder with internet access.

```bash
python3 scripts/install_hpmor.py --voice nicola
```

Open **Story Time** on your computer or phone. Choose **I metodi della
razionalità** for volume one and tap **Listen**. Use **Start guided lesson**
to work with your teacher.

The [translator’s Italian edition](https://sites.google.com/site/hpeimdr/)
has six volumes and 122 chapters. Chapter numbers restart in each volume.
Tap the **PDF** link above the text to open the corresponding chapter in the
combined PDF. If your phone’s viewer ignores page links, use the displayed
chapter number. **EPUB ↓** saves the whole book to your device. The installer
keeps the original `italiano.pdf` and `italiano.epub` in
`data/story/downloads/hpmor/` (the portable app’s data volume on Docker).
It uses the EPUB for selectable text. Wording can vary slightly from the newer
PDF. Each volume has its own bookmark, answers and notebook.

Nicola and Giorgio are local Italian voices. The
[original podcast](https://hpmorpodcast.com/) is in English. After setup the
computer can read any page offline. A first listen may take a moment. While
you listen, the computer prepares the next page and saves the audio and word
timings.

**To hear different voices**, open **Narration** and select **Dialogues · IA /
Dialogue · AI**. Try volume 1, chapter 1, page 7 for an exchange between Harry
and his mother. This optional offline mode uses the Italian Nicola and Sara
voices. It infers speakers from dialogue tags and nearby pages, so it can
occasionally assign a line to the wrong speaker. Choose **Nicola** to return
to one voice. Switching between timed voices keeps your place in the text.
If you imported an untimed page recording, switching voices restarts that page.

If Dialogue is missing, [update the portable installation](../INSTALL.md#update)
or repeat the native Nicola command above. The extra voice file is about 510 KiB.

**YouTube · Italian auto-dub** appears under the chapter heading for episodes
where an Italian track was found in the [original cast playlist](https://www.youtube.com/playlist?list=PLgJhb0Q9X1Qzw3bG9ZmcCKLIVwMawh6MM).
Open a link and choose **Settings → Audio track → Italiano** in YouTube.
These online dubs are automatic translations of the English performance. Some
episodes cover only part of a chapter. The words can differ from the Italian
edition, so the link pauses local playback and opens separately without
highlighting. Return to Parliamo to resume your place. Availability can change.

To add Giorgio on native Linux, repeat the command with
`--voice giorgio`. On Docker, run
`docker compose exec app python scripts/install_hpmor.py --voice giorgio`.

**Optional full audio preparation** takes several hours and about 13 GB per
voice. To prepare all six books with Nicola, start Parliamo. On **Windows**,
double-click `prepare_hpmor_audio.cmd` in the extracted folder. On **Linux
with Docker**, run this in a terminal in the extracted folder.

```bash
docker compose exec app python scripts/prepare_story_audio.py --book hpmor --voice nicola --workers 1
```

On **native Linux**, run
`python3 scripts/prepare_story_audio.py --book hpmor --all-profiles`.
For one volume use `--book hpmor-1` through `--book hpmor-6`.
You can interrupt preparation and rerun the same command to reuse completed
recordings. Add `--verify-only` to check stored pages without generating audio.

### Digital Hitchhiker edition

For listening with the computer off, [install Parliamo Reader](READER.md).
Choose **Italiano → Guida galattica per gli autostoppisti → Text and audio**.

Once the digital edition is installed, tap **Guida galattica per gli autostoppisti**
on the shelf to bring the Italian text into view. Tap **Écouter / Listen** in the
floating bar to hear the narrator and follow the highlighted words.

**Voix des personnages / Character voices** is on by default when Nicola
and Sara are installed. If you previously chose a single narrator, tick the
box above the text. Try chapter 1, page 18 for Arthur and Prosser or page 28
for Arthur and Ford. The voices work offline. Speaker changes are inferred
from the text, so an unmarked reply can be assigned to the wrong character.

Untick the box to choose a single narrator. Adjust **Vitesse / Speed** from
0.75× to 1.2× while listening or paused. Switching between timed voices keeps
your place at the current word. The browser remembers the voice and pace for
this book and learner.

Choose [Continuous reading or Live mode](#continuous-reading-and-live-mode)
beside the speed control. You can still pause, select words and ask for help.

Refresh a phone that last opened Guida before the digital edition was added.
It will now open the digital book. Choose **Livre papier / Paper book** for
the printed-book lessons. The browser remembers that choice. Tap **Voir le
texte / Open text** to return to the digital page. Each edition keeps separate
notes, answers and bookmarks. The first digital chapter includes the prologue.

For a **new native installation**, use your own numbered Italian Laura Serra
PDF with selectable text and Poppler’s `pdftotext` on your PATH. The converter
checks the title, translator, page footers and all 35 chapter headings. It
expects the layout of the 154-page Urania edition. It leaves out the cover,
credits, translator’s footnote and closing marker.

Run these commands in the repository after installing the local speech tools
and starting Ollama. Each narrator needs internet once for installation. The question
generator uses the local model. It saves progress so you can rerun it.

```bash
python3 scripts/import_story_pdf.py --input "/path/to/guida.pdf" --output data/story/editions/guida-source.json
python3 scripts/prepare_story_questions.py --source data/story/editions/guida-source.json --output data/story/editions/guida-questions.json --import-output data/story/editions/hitchhikers-guide-digital.json
python3 scripts/install_story_narrator.py --voice nicola
python3 scripts/prepare_story_audio.py --book hitchhikers-guide-digital --all-profiles
python3 scripts/prepare_story_audio.py --book hitchhikers-guide-digital --all-profiles --verify-only
```

Nicola needs about 311 MiB for the voice plus space for the recordings.
The Nicola installer includes Sara's voice for dialogue. The commands above
prepare character voices automatically for Guida. For HPMOR, add `--voice cast`
when preparing audio to select character voices. To
add the smaller Giorgio voice as a second choice, run these commands too.

```bash
python3 scripts/install_story_narrator.py --voice giorgio
python3 scripts/prepare_story_audio.py --book hitchhikers-guide-digital --voice giorgio --all-profiles
```

Refresh the library after preparation. Every local learner can use the edition.
Keep a private backup of `data/story/editions/hitchhikers-guide-digital.json`
with its text and questions, plus `data/story/audio/` and `data/story/timings/`.
The PDF converter refuses to overwrite an existing file. For a text-only
import with standard exercise prompts, omit `--output` from the first command
and skip the question generation step.

### Continuous reading and Live mode

Open a digital book and choose either or both checkboxes above the text.

- **Lecture continue / Continuous reading** reads through chapter breaks
  to the end of this book or volume. It stops if the next chapter is missing.
  Skipped questions stay available. The browser remembers this choice for
  the current learner and book.
- Leave it **unchecked** for a choice at each page. Tap **Page suivante /
  Keep reading** or **Questions**. At a chapter break you can also review
  the chapter.
- **Mode direct / Live mode** lets you answer by voice. Allow the microphone
  when prompted. Wait for **Je vous écoute / Listening**, then speak.
  A short pause sends your reply. After each spoken prompt or live reply the
  teacher listens again. With both boxes checked the narrator keeps reading
  until you interrupt with **Parler / Speak** or open an exercise.

| English | Français | Italiano |
| --- | --- | --- |
| Continue | Continue | Continua |
| Previous page | Page précédente | Pagina precedente |
| Next page | Page suivante | Pagina successiva |
| Replay this page | Relis cette page | Rileggi questa pagina |
| Questions | Les questions | Le domande |
| Next question | Question suivante | Prossima domanda |
| Translate the question | Traduis la question | Traduci la domanda |

You can answer an exercise directly or ask “Che cosa significa …?” about a
word on the page. Try “Traduis la page en anglais” for an English translation.
A matching phrase is highlighted while the teacher explains it. **Continue**
resumes a paused passage or starts the next page after a page break or exercise.

Tap **Cancel recording** to discard a turn. After about eight seconds of
silence the microphone closes. Tap **Speak** to try again. Hiding the tab
releases the live mic. Switching books, switching learners or reloading
turns Live mode off. Audio is processed on your teacher computer. Only a
short list of complete spoken requests can control the reader. A teacher
reply cannot run a command on your computer.

### Reading and listening

The bundled Little Prince's **27 chapters** are included as chapter lessons, divided into **112 short
reading sections**. Each section has a precise question about the passage or its
language, a vocabulary-in-context prompt and a short Italian sentence to invent.
Chapter endings combine comprehension with practical Italian: asking politely,
describing a place, expressing a need or using a useful verb form. Meaning questions
allow French or English; sentence-writing tasks practise Italian. Literary discussion
remains available through **Discuss** and **Ask**.

These exercises also apply to the separately installed human-narrated edition
(103 sections), with passage-specific questions matched to that edition's exact text.
After a question revision, **My answers to earlier questions** keeps your previous
answers and feedback beside their original prompts; these are also in the chapter
notebook. Revised exercises have separate answer slots. Existing completion, notes,
reading position, recordings and timing stay intact. No reimport or download is needed.
Written answers, teacher feedback, reading position and completion
are saved separately for each learner. Story completion is separate from the
conversation lesson XP and daily-goal counters.

Choose **Start guided lesson** in any book to hear your teacher introduce the
chapter and explain what to do. Listen to the narrator or read your paper copy,
then answer one Italian question at a time by typing or using **Answer your
teacher**. The guide waits for your answer and feedback. **Continue with your
teacher** moves to the next question, unfinished section, or final chapter
exercise. **Listen to your teacher again** replays the current step. Paper-book
reading goals, chapter notes, language focus and French/English help also have
listen buttons.

In digital books, **Page questions** and **Chapter questions** start closed.
Open either panel and tap a number to choose a question. Use **Next question**
to work through them in order. Tap the panel heading again to hide it. At a
chapter ending you can review the last page or the chapter. Continuing to
another page leaves skipped questions available and does not mark them done.

Use **‹ / ›** in the floating bar to turn pages. The counter shows the reading
section within the chapter. At a chapter boundary, the arrows open the next
or previous chapter. Paper lessons move by chapter. Turning a page saves
written answer drafts and pauses audio. Mark a section complete separately.

Starting or replaying a step explicitly plays its voice. Outside Live mode,
spoken page prompts and feedback follow **Listen to teacher replies** in
settings (`auto_speak`). Opening a chapter by itself keeps the mic and voice off.
**Stop guidance** pauses audio and releases the microphone. Manual reading and
help controls remain available. Your answers and progress stay saved. If the
phone blocks playback, tap the on-screen audio permission button to continue.

A floating bar stays within reach while you scroll through any book. It shows
whether the narrator or teacher is speaking. **Pause / Resume** keeps that
speaker's exact place; **Speak** interrupts playback immediately and records your
question. Tap **Send** to finish, or **Cancel recording** to discard it.
**Ask** opens a small question box without returning to the top of the page.
You can ask in Italian or French, including about a French explanation you did
not understand. **Simpler French** asks the teacher to rephrase the quoted words
with familiar vocabulary. **Resume the book** returns to the paused narrator.
Clarification does not complete an exercise or advance the lesson.

**Listen** brings the passage into view. The highlighted word follows the audio.
Scroll away to take control of the page. Select a word and use **Read from here**
to follow it again. **From the start** replays the section. Slow reading uses
the same audio and word markers.

Automatic narration prefers an imported recording for the matching text,
then character voices for the digital Guida. Other fallbacks are Nicola,
Giorgio and your local teacher, in that order.
Choose **Teacher voice** to override it. The first listen stores any missing
audio in `data/story/`. Nicola and Giorgio supply speech durations directly. For other
voices, local Whisper and `ffmpeg` can measure matching words. Missing or
uncertain timestamps can leave gaps in highlighting. Playback works without
a timing model.

To prepare the entire book before reading, using only the installed local models:

```bash
python3 scripts/prepare_story_audio.py --all-profiles --workers 3
python3 scripts/prepare_story_audio.py --all-profiles --verify-only
```

For a legacy import made over a paper lesson, add `--book hitchhikers-guide` to both commands.
Its preparation report is `data/story/offline-preparation-hitchhikers-guide.json`.
Offline status in the library describes the selected book only. Paper lessons use
the physical book: audio preparation skips them, and they are never counted as
downloaded narration or timed text. Their original questions and lesson notes are
available locally; the teacher still uses the installed local models.

This prepares each learner's edition with their selected teacher and speed,
sharing identical recordings across profiles. It is safe to rerun: existing audio
and word timings are reused. The preparation report is saved to
`data/story/offline-preparation.json`; `data/story/audio/` and `data/story/timings/`
retain the actual files. The book panel shows the number of stored recordings
and sections with measured word timing. If a voice, reading speed, or edition
changes, new recordings can still be generated entirely offline; rerun the
command to prepare them ahead of time. Keep Parliamo and local Ollama running
for translations, questions, and feedback. No internet connection is required
once the local model and voices are installed.

Select a word or passage in any digital book. On a phone, long-press a word
and adjust the handles. The popup keeps your Italian quote and the reply together.

- **Italiano** reads just the selection with the local Italian teacher voice.
- **Read from here** starts the book narrator at the selected word. If timing is
  missing, the reader identifies the nearest timed word or explains why it cannot start.
- **FR** or **EN** translates the selection. **Listen to translation** reads just
  that translation. You can switch back without waiting for another translation.
- **Explain** asks Gemma for a fresh explanation in your **Help language**.
  It uses the highlighted words and the current page.
- **Ask** lets you type a question or tap the microphone and speak. Pause to
  send the recording automatically, tap **Send** to finish, or **Cancel** to discard it.
  The teacher receives the quote and page with your question.

For a French explanation, tap **Traduire en anglais** (**Translate to English**)
under the reply. **Listen to translation** reads the English version, switching
to Italian for marked examples. Tap **Voir en français** (**Show French**) to
return to the original. You can switch between both versions instantly while
the reply is open. This leaves your **Help language** unchanged and adds
no extra entry to your reading history.

Successful requests and answers go into your local reading history. Gemma
doesn't need that history to explain a selection. If it repeats the selection
or returns an incomplete answer, the app asks again once. Failed attempts
stay out of your history.

Use **Listen** beside the transcript to hear what the teacher understood.
Choose **IT**, **FR** or **EN** to change its voice, or translate the transcript
with **FR** or **EN**. If the question box was empty, you can correct the
transcript there and send it again. A separate typed draft stays intact.

Asking for help pauses the narrator. Tap **×**, press **Escape** or tap outside
the popup to dismiss it. **Resume** continues from the same position.
If the local model fails to load on the GPU, Story Time retries on the CPU.
That first reply can take longer. The **Italiano** button works without Gemma.

Explanations use the selected French or English voice and switch to Italian
for Italian terms and examples identified by the teacher. Emphasis stays
visible without reading its formatting marks aloud. Saved answer feedback keeps
these voice switches when replayed. Older feedback without language labels keeps
its original support voice; ask for a fresh explanation to hear mixed languages.
The floating pause and microphone controls work throughout the explanation.

Each listening section stops at a breakpoint. Translate the passage or questions
into French/English, ask for an explanation, answer the questions, or discuss the
passage with the local teacher. Questions and discussion accept typed or spoken
answers. Select a phrase to translate or explain just that part. Feedback follows
your automatic speech setting; translations follow the separate translation
speech setting. **Read aloud** records one or two sentences,
stopping after a pause or 29 seconds. Native audio first transcribes the actual recording and gathers any clear sound
observations, then a separate local text pass compares the reading with the passage; the Whisper fallback explicitly
provides transcript comparison only. Neither path claims calibrated pronunciation
scores. Microphone recordings remain in memory and are not saved. Feedback and
heard words are retained as text. Stop/change sections or leave Story Time to
release the microphone; backgrounding the page pauses it as well.

The bundled text is **Franco Perini's 2016 translation**, credited to Italian Wikisource
under **CC BY-SA 3.0**, with the linked Wikimedia permission record. It may differ
from another printed Italian edition. The book resource has a separate license
from this MIT application; see [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).
Images and dedication are omitted. `scripts/import_prince_source.py` is an explicit
online maintenance command that refreshes the 27 attributed chapter texts.
`scripts/prepare_story_questions.py` prepares missing comprehension questions with
the installed local model. Questions are saved with passage hashes, so a different
imported edition does not inherit questions tied to the bundled wording.

Human narration uses a separate reader; the selected teacher handles explanations,
discussion and questions. **Ask your teacher** pauses the narrator without losing
the playback position. Ask by typing or speaking in Italian, French or English,
or select a phrase to translate/explain it; **Resume** continues the same recording.
Teacher speech stops when narration resumes. Every section/chapter question has a
listen button. With automatic speech enabled, the teacher asks whether to keep
reading or practise before opening any question. Automatic transcripts, when imported, are
explicitly labeled.

[Giuseppe Di Grande offers his own complete 27-chapter Italian narration](https://www.digrande.it/it/Blogs/audiobooks/antoine-de-saint-exupery-il-piccolo-principe-audiolibro-completo).
Its wording differs from the bundled Perini translation, so a recorded edition
needs its matching text, word timings and fresh questions. Downloaded originals,
reference text, documented wording adjustments and prepared clips stay under
ignored `data/story/`; they are not bundled with this application's source.
The locally prepared Di Grande edition uses the **Nini Bompiani Bregoli**
translation, with documented adjustments where the recording differs.
To add an individual matching recording, open **Add a recording for this section**.
Import MP3/WAV excerpts up to 15 MB and three minutes.
Optional JSON word timings use `{text, index, start, end}`, with zero-based word
indices and seconds; otherwise the local aligner attempts matching. The imported
recording is retained locally. Choose **Teacher voice** to return to synthesis.

For a complete prepared recording, first retain matching MP3 chapters locally as
`chapter01.mp3` through `chapterNN.mp3`. The resumable local transcription command
preserves full recognition evidence and checks hashes before reusing a chapter:

```bash
python3 scripts/transcribe_story_recording.py INPUT_MP3_DIRECTORY EDITION --workers 3
```

The default is 27 chapters for Little Prince; use `--chapters N` for another edition.
Audio episodes must first be mapped to the matching text chapters. The tool does
not assume that an audiobook's episode boundaries are the book's chapter boundaries.

`scripts/prepare_story_recording.py EDITION`
builds `book.json` and clips from checked reference text and retained chapter word
timings. It partitions every original audio sample once, and stops on uncertain
section boundaries. The edition directory also needs `canonical-text.json` and
`corrections.json`, including the reference hash and review status. Run preparation
once to write `book.json`; a pending report and exit code 1 are expected until
review and question generation are complete. Then prepare matching questions:

```bash
python3 scripts/prepare_story_questions.py --source EDITION/book.json --output EDITION/questions.json
python3 scripts/prepare_story_recording.py EDITION
python3 scripts/import_story_recording.py EDITION/manifest.json --verify-only
```

Only a fully reviewed complete edition with all matching questions produces a
final manifest. With the app stopped, `--all-profiles --install` activates it.
Installation backs up each profile's database and resolved original chapters under
`data/story/backups/` before replacing that edition's progress. Reinstalling the
identical edition, or improving its audio/timing without changing lesson text and
questions, preserves subsequent progress and discussions. A focused recognition
retry can be recorded in `timing-supplements.json`; preparation verifies the exact
section audio and reference text before using its measured word spans. Prepared audio
is shared across profiles; their selected teacher and support language stay intact.
For another book, `canonical-text.json` includes `book_id`, `edition_id` and
`recording_source: {title, narrator, url, rights}` alongside `chapters`. The generated
manifest declares the exact `chapter_count`; installation and backups are scoped
to that book and preserve the other book's learning records.

**Add an edition** accepts UTF-8 TXT or JSON, a whole book with standalone chapter
headings in Roman or Arabic numerals, or individual chapter text. Little Prince has
27 chapters; another imported book uses its own chapter count. JSON accepts
`{book_id, chapters: [{number: 1, text: "…"}], source: {title, url, rights}}`.
Replacing existing text requires the explicit replacement checkbox and resets
that chapter's progress. Imports are validated together before saving.

To prepare a purchased, unencrypted Italian EPUB locally:

```bash
python3 scripts/import_story_epub.py --book hitchhikers-guide --input /path/to/book.epub --output data/story/editions/hitchhikers-guide/book.json
python3 scripts/prepare_story_questions.py --source data/story/editions/hitchhikers-guide/book.json --import-output data/story/editions/hitchhikers-guide/library-import.json
```

Review the converted chapters, then select Hitchhiker and load `library-import.json`
in **Add an edition**. This includes passage-specific questions bound to the exact
text. The converter reads EPUB navigation and spine order, refusing encrypted or
ambiguous books; it does not fetch files or change learner data. Keep ebook files
and converted copyrighted text under ignored `data/`, outside bundled resources.
The [single-volume Kobo Italian edition](https://www.kobo.com/it/it/ebook/guida-galattica-per-gli-autostoppisti)
is listed as EPUB3 DRM-Free, translated by Laura Serra. A separate digital file is
needed for synchronized digital read-along. Paper lessons need no ebook.

[Rai lists Valerio Aprea as narrator](https://www.radiocorrieretv.rai.it/wp-content/uploads/2020/03/RDTV-N13_download.pdf#page=17).
All 15 historical episode downloads returned HTTP 403 when checked on
2026-12-17. The digital workflow supports Nicola and Giorgio offline.
You can still supply matching recordings that you have permission to use.

For an existing Italian human recording with automatic Whisper timings,
you can optionally refine the word markers. Put `model.int8.onnx` and
`vocab.json` from [parseh/aligner-it](https://huggingface.co/parseh/aligner-it/tree/e2785517cb23ef5825e64fa87ca7a75546401731)
in a local folder. Use the original recording manifest with mono 16 kHz WAVs.

```bash
python3 scripts/refine_story_timings.py /path/to/manifest.json --model-dir /path/to/aligner-it
```

The tool checks both files, leaves the original audio and timings in place,
and stores new markers only for clips with at least 90% word coverage.
Manual timings take precedence. Playback needs no alignment model.

**Export all my data** includes progress, text imported through the web interface
and references to imported narration. Back up `data/story/editions/`,
`data/story/audio/` and `data/story/timings/`
separately to preserve imported recordings, prepared narration, and word timing. The browser check
`scripts/browser_story.cjs` uses real isolated storage with deterministic model and
narration responses; backend behavior is covered in `tests/test_story.py` and
`tests/test_story_audio.py`. `scripts/browser_story_library.cjs` checks book switching,
import, isolated learning state, delayed replies, media cleanup and mobile layout.
`scripts/browser_story_paper.cjs` covers the paper lessons, saved notebook, teacher
reading breakpoints, profile isolation, and printable lesson records.

`scripts/browser_story_guided.cjs` checks spoken introductions, answer-by-answer
guidance, both book modes, microphone answers, final reflections, saved completion,
audio separation, automatic speech settings and cancelled or delayed playback.

`scripts/browser_story_selection.cjs` checks native text selection, in-place
translations, typed and spoken questions, transcript playback and correction,
mobile controls, narrator resume and delayed replies using the real HTTP routes.
