# Read offline on your phone

[Français](../DEMARRAGE.md) · [Italiano](../AVVIO.md) · [English](../QUICKSTART.md)

## Install on Android

1. On Android 10 or later, [download Parliamo Reader from GitHub](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/raw/refs/heads/main/resources/reader/Parliamo-Reader.apk).
   Open the APK in Downloads and tap **Install** or **Update**. If prompted,
   check the source before granting [installation permission](https://developer.android.com/distribute/marketing-tools/alternative-distribution#unknown-sources)
   to this browser. Turn it off again after installation. Keep Play Protect on.
2. To learn English, choose **English**. Choose **Français** or
   **Italiano** in the support menu below the tabs. This changes menus and
   explanations while keeping the book text and narrator in English.
   To learn Italian, choose **Italiano** in the top row and **English** or
   **Français** for help.
   Tap **Télécharger les 6 tomes**, **Scarica i 6 volumi** or
   **Get all 6 volumes**. The reader downloads the selected edition from the
   [Italian translator](https://sites.google.com/site/hpeimdr/) or the
   [English EPUB release](https://github.com/hpmor-book/hpmor/releases/tag/v1.2.16).
   It checks the file and opens chapter 1. Repeat on the other tab for both editions.
3. Tap **Écouter**, **Ascolta** or **Play**. If prompted, install an offline
   voice for the book language, then tap Play again. **Aa** also opens the
   language and voice settings. Hold a phrase and tap **Share** to send it
   to a translation app of your choice. Open **Point d’anglais** or **Nota di
   inglese** below an English HPMOR chapter title for a short language tip
   that works offline. The Italian edition has **Italian tip** or **Point d’italien**.
   Answers from Gemma about other selections require the
   running computer and browser HTTPS setup described below.

**Other books.** On the Italian shelf, use **Get Il piccolo principe** for
the [credited Perini translation](../THIRD_PARTY_NOTICES.md#story-time-il-piccolo-principe).
If that cover already appears on a paired phone, tap the cover to download
the text. For *The Hitchhiker’s Guide to the Galaxy* in English or another book, tap
**+ Importer un EPUB en anglais** and select your own unencrypted English EPUB
(up to 32 MiB). Text is stored privately on this phone. The importer skips
images and does not open PDFs. The English *Guide* is not bundled.
The computer's [Italian PDF import](USER_GUIDE.md#digital-hitchhiker-edition)
is a separate feature.

## Connect a computer

For additional books, podcasts and lessons, [start the phone launcher](../INSTALL.md#use-your-phone)
on the same trusted Wi-Fi. Scan **Phone QR** (**QR téléphone**) on your
computer. If you already have the app, skip the download.

- **Android**. Return to the scanned page after installation. Tap **Connect
  this computer** and confirm only if the app and computer show the same code.
  This trusts that computer inside the reader. A personal build already knows
  its computer. If the computer's address changes, scan the new QR again.
- **iPhone and live teacher in a browser**. Follow the HTTPS setup from
  **Preferences → On my phone** on the computer. Only trust a certificate
  from your own computer. Open the secure reader and choose **Add to Home
  Screen**. Open the shortcut before saving books.

The QR setup page can use local HTTP and show a browser warning. Use the
GitHub download above for the app. Book transfers after pairing use HTTPS.
If you see a certificate error on the secure site, recheck the setup on
your computer before proceeding.

## Download or remove books

1. Choose **Italiano** or **English**. Tap a cover or **↓ Download**.
   *The Hitchhiker’s Guide to the Galaxy* is **Guida galattica per gli
   autostoppisti**, beside *Il piccolo principe* on the Italian shelf if imported on your computer.
2. Choose **Text**, **Audio**, or **Text and audio**. In French these are
   **Texte**, **Audio** and **Texte et audio**. Check the size and keep the
   reader open until the transfer finishes. Tap **Open**.
3. To free space, return to **Books**, tap **Manage** (**Gérer**) below
   the cover and choose **Delete** (**Supprimer**) in the appropriate row.
   This keeps your bookmark and the computer’s originals. A shared episode
   can affect two volumes. The app warns you before removal.

No file copying is needed. The computer can be off after downloading.
**Refresh books** checks what is available without downloading the books again.
For manual setup after a change of address, update the HTTPS address under **Aa**.
The app and browser have separate downloads and bookmarks. Removing the app
or clearing site storage erases that device’s copies.

## Listen

- Tap **Play**. Drag the audio slider to seek, tap a word to start there, or
  use **Chapters**. **Continuous** advances automatically. In an English
  chapter, **Podcast** lets you save just one episode.
- With both parts saved, matching recordings play first. For the Italian
  *Guida*, listen to chapter 1, page 18 for Arthur and Prosser or page 28
  for Arthur and Ford. The narrator stays the same between conversations.
  In the live teacher, enable **Character voices** (**Voix des personnages**)
  above the text if you previously chose a single narrator.
- For text alone or passages with no recording, install offline Italian or
  English voices on the phone. On Android use **Aa → Phone voices**. Tap
  the voice name above Play to choose a recording or a device voice.
  Highlighting follows measured words. Missing timings can leave gaps.
- Select a phrase and tap **Share** to use a translation app, or **Copy**.
  **Gemma ↗** needs the computer running on the same Wi-Fi and the browser’s
  one-time HTTPS setup.

## If a book or recording is missing

The shared shelf shows installed editions. For the Italian *Guida* you need
[your own digital copy](USER_GUIDE.md#digital-hitchhiker-edition).
The paper lessons contain no downloadable text. To pick up newly installed
editions or prepared recordings, tap **Refresh books** on your phone.

The following commands are optional. Run them in the project folder for a
native installation. For Docker, replace `python3` with
`docker compose exec app python` while the teacher is running.

| What to prepare on the computer | Command |
| --- | --- |
| All six English books | `python3 scripts/install_english_books.py` |
| English [full-cast podcast](https://hpmorpodcast.com/archive/) with word timings | `python3 scripts/align_english_podcast.py --download` |
| Only the first English episode with timings | `python3 scripts/align_english_podcast.py --download 1` |
| Italian *Guida* with character voices | `python3 scripts/prepare_story_audio.py --book hitchhikers-guide-digital --voice cast` |
| Convert existing Italian recordings for Wi-Fi transfer | `python3 scripts/prepare_reader_audio.py` |

The English recordings take about 4.2 GB. Chapter 11 has no podcast episode
and chapter 64 has excerpts. Italian preparation can take hours. The packer
uses FFmpeg and includes only the pages that match the installed edition.
You can repeat the commands to use previously prepared files.

## Build a personal Android app

This optional developer step pairs a build to the local teacher. A generic
installer is included with the project. On a native computer with phone sharing
enabled, Python 3, JDK 17, Gradle 8.9, Android SDK 35 and Build Tools 35.0.0,
set `ANDROID_HOME` and run `python3 scripts/build_reader.py --personal`.
Keep the signing key for future updates.

The teacher serves `data/reader/Parliamo-Reader-private.apk` ahead of the
generic build. It contains catalog metadata, a local address and the public
teacher certificate. Keep it private. Books, recordings, keys and learner
profiles stay outside the installer. To rebuild the empty generic installer
under `resources/reader/`, omit `--personal`. The public build uses the JDK's
`keytool` to create a dedicated signing identity on its first build. Back up
`data/reader/public-signing/` securely for updates and never share it.
You can verify the public release signer using
`apksigner verify --print-certs resources/reader/Parliamo-Reader.apk`.
Its SHA-256 certificate fingerprint is
`2aa745450a1686006cc8cf82dbb297b7c8a1dcb88b6e5f21923950f6743f4b47`.

The public package (`org.parliamo.books`) and personal build
(`org.parliamo.reader`) have separate storage and signing keys.
