# Gem Teacher · Parliamo

An offline Italian tutor with spoken conversations, French or English support,
and separate learner profiles. Practise with Sofia or Serena, chat in the coffee
room, and keep corrections, vocabulary and reading notes on your own computer.

## Start on Windows or Linux

**[Windows quick start](INSTALL.md#windows)** · **[Linux quick start](INSTALL.md#linux)**

1. Install and start **Docker Desktop** on Windows, or **Docker Engine with Compose** on Linux.
2. [Download the repository ZIP](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip), extract it, then start the app.

| Windows | Linux |
| --- | --- |
| Double-click **`start_windows.cmd`** | Open a terminal in the extracted folder and run **`bash start_portable.sh`** |

The first launch builds the app and downloads the teacher, the six Italian
HPMOR volumes and the local voices. Nicola reads the books, Cori reads English
translations and SIWIS reads French. Audio and word timings are saved as you go.
Keep the terminal open until setup finishes. Later launches reuse those files.
Your browser opens at **http://localhost:18765**.

Use a 64-bit Intel/AMD computer with **16 GB RAM minimum** (32 GB is more
comfortable), **25 GB free disk space**, and internet for the first setup.
CPU mode works without a graphics card; NVIDIA acceleration is optional.
Speed depends on your hardware. The package limits resource use so the tutor
can share your computer with other applications.

Stop with `stop_windows.cmd` or `bash stop_portable.sh`.
Your saved work stays on this computer. The portable package has its own data
and model storage and can coexist with the original native Linux installation.

## What you can do

![Story Time shelf with the two original books and six Italian HPMOR volumes](docs/story-shelf.png)

- Speak or type through guided Italian lessons with feedback and saved recaps.
- Switch between two Italian teacher voices without losing your conversation.
- Discuss books, films and everyday ideas in the coffee room.
- Read **The Little Prince** with local narration, word highlighting and questions.
- Study **The Hitchhiker’s Guide to the Galaxy** with 35 Italian paper lessons
  or [prepare your own PDF](docs/USER_GUIDE.md#digital-hitchhiker-edition) for
  offline reading with Nicola or Giorgio.
- [Read continuously or use Live mode](docs/USER_GUIDE.md#continuous-reading-and-live-mode)
  in any digital book. Answer aloud, ask about a phrase or turn the page by voice.
- [Read Harry Potter e i metodi della razionalità](docs/USER_GUIDE.md#six-volume-italian-hpmor-edition)
  across six Italian volumes and 122 chapters. Setup fetches the PDF and EPUB
  from the [translator's site](https://sites.google.com/site/hpeimdr/).
- Tap **FR** or **EN** beside a page, selection, question or transcript to
  translate it and hear it in that language.
- Choose French or English help and keep independent progress for each learner.
- Enable [phone sharing](INSTALL.md#use-your-phone), then scan the opening
  screen’s offline QR to connect your phone on the same Wi-Fi.

Once setup is complete, lessons, speech and the model run locally. No account,
API key or cloud model is needed. A fresh installation includes the public
reading resources; personal notes, privately imported books and human recordings
from another installation are not part of the repository.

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
