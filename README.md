# Gem Teacher · Parliamo

**[🇫🇷 Démarrage rapide en français](DEMARRAGE.md)** · **[Télécharger l’application Android](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/raw/refs/heads/main/resources/reader/Parliamo-Reader.apk)**

Pour lire et écouter en anglais, installez **Parliamo Reader** sur Android 10 ou plus récent.
Touchez **Télécharger les 6 tomes** de *Harry Potter and the Methods of Rationality*,
puis **Écouter**. Pour *The Hitchhiker’s Guide to the Galaxy*, importez votre EPUB
anglais sans DRM. Vous pouvez lire hors connexion avec la voix anglaise du téléphone.

## Start on your phone

1. [Download the Android app](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/raw/refs/heads/main/resources/reader/Parliamo-Reader.apk)
   and open the APK. Android may ask for permission to install from your browser.
2. On the **English** shelf, download all six volumes (1.7 MB) or import your own
   English EPUB. Tap **Play**. For offline listening, install an English voice under **Aa → Phone voices** if needed.

No computer or account is required for these books. For the optional full-cast
recordings, the Italian shelf, or iPhone, see the [phone guide](docs/READER.md).

## Add a teacher on your computer

Learn English with French or Italian help, or Italian with French or English
help. Practise speaking with Gemma. Keep corrections, vocabulary and reading
notes in separate learner profiles on your computer.


**[Windows quick start](INSTALL.md#windows)** · **[Linux quick start](INSTALL.md#linux)**

1. Install and start **Docker Desktop** on Windows, or **Docker Engine with Compose** on Linux.
2. [Download the repository ZIP](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip), extract it, then start the app.

| Start from the extracted folder | Windows (double-click) | Ubuntu / Debian (terminal) |
| --- | --- | --- |
| Computer and phone on trusted home Wi-Fi | **`start_phone.cmd`** | **`bash start_phone.sh`** |
| Computer alone on first setup | `start_windows.cmd` | `bash start_portable.sh` |

For the phone, scan the QR code that opens on the computer. Tap **Connect this
computer** on Android and compare the two codes before accepting. [Phone sharing](INSTALL.md#use-your-phone)
also makes learner profiles accessible on your network and stays enabled until you switch it off.

The first launch builds the app and downloads the teacher, all six HPMOR
volumes in both Italian and English, and local voices. On the computer, Nicola
narrates in Italian, Cori speaks British English and SIWIS speaks French.
Keep the terminal open until setup finishes. Later launches reuse those files.
Your browser opens at **http://localhost:18765**.

Use a 64-bit Intel/AMD computer with **16 GB RAM minimum** (32 GB is more
comfortable), **25 GB free disk space**, and internet for the first setup.
CPU mode works without a graphics card. NVIDIA acceleration is optional.
Speed depends on your hardware. The package limits resource use so the tutor
can share your computer with other applications.

Stop with `stop_windows.cmd` or `bash stop_portable.sh`.
Your saved work stays on this computer. The portable package has its own data
and model storage and can coexist with the original native Linux installation.

## What you can do

![Story Time shelf with the two original books and six Italian HPMOR volumes](docs/story-shelf.png)

- Speak or type through guided Italian or [English lessons](docs/USER_GUIDE.md#learn-english-with-french-or-italian-support)
  with feedback and saved recaps.
- Switch between two Italian teacher voices without losing your conversation.
- Discuss books, films and everyday ideas in the coffee room.
- Read **The Little Prince** with local narration, word highlighting and questions.
- Study **The Hitchhiker’s Guide to the Galaxy** with 35 Italian paper lessons
  or [prepare your own PDF](docs/USER_GUIDE.md#digital-hitchhiker-edition) for
  offline reading with Nicola, Giorgio or changing character voices.
- [Read continuously or use Live mode](docs/USER_GUIDE.md#continuous-reading-and-live-mode)
  in any digital book. Answer aloud, ask about a phrase or turn the page by voice.
- [Read Harry Potter e i metodi della razionalità](docs/USER_GUIDE.md#six-volume-italian-hpmor-edition)
  across six Italian volumes and 122 chapters. Setup fetches the PDF and EPUB
  from the [translator's site](https://sites.google.com/site/hpeimdr/).
- Tap **FR** or **EN** beside a page, selection, question or transcript to
  translate it and hear it in that language.
- Select a passage in the [offline reader](docs/READER.md) to share it with a
  translation app or ask Gemma about it over your home Wi-Fi.
- Enable [phone sharing](INSTALL.md#use-your-phone), then scan the opening
  screen’s offline QR to connect your phone on the same Wi-Fi.

Once setup is complete, lessons, speech and the model run locally. No account,
API key or cloud model is needed. A fresh installation includes the public
reading resources. Personal notes, privately imported books and recordings
from your computer stay out of the repository.

## Guides

- [Install, start, stop and update](INSTALL.md)
- [Portable settings, storage, backup and troubleshooting](docs/PORTABLE.md)
- [Detailed usage and original native Linux setup](docs/USER_GUIDE.md)
- [Third-party components and book attribution](THIRD_PARTY_NOTICES.md)

Existing native Linux users can keep using `./start_teacher.sh` and
`./stop_teacher.sh` at port 8765. Portable installation does not change those
launchers, their data, or the system Ollama service.
[Optional phone sharing](INSTALL.md#use-your-phone) uses the same books and
teacher over your Wi-Fi, with HTTPS for microphone access.

## Development

The server uses Python’s standard library; the browser needs no JavaScript build.
Speech dependencies are installed inside the portable image.

```bash
python3 -m unittest discover -s tests -v
node --check web/app.js
node --check web/story.js
```

[Validation notes](docs/VALIDATION.md) distinguish Linux container tests from
Windows launcher tests. Application source and original artwork use the
[MIT license](LICENSE); external models, voices and book materials keep their
[separate licenses](THIRD_PARTY_NOTICES.md).
