# Parliamo

**Learn Italian or English with books that are read aloud word by word, and with a teacher who lives on your own computer.**

| [Français](DEMARRAGE.md) | [Italiano](AVVIO.md) | [English](QUICKSTART.md) |
| :---: | :---: | :---: |
| **[Télécharger l’app](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/releases/latest/download/Parliamo-Reader.apk)** | **[Scarica l’app](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/releases/latest/download/Parliamo-Reader.apk)** | **[Download the app](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/releases/latest/download/Parliamo-Reader.apk)** |
| 1. Ouvre le fichier, touche **Installer**. | 1. Apri il file, tocca **Installa**. | 1. Open the file, tap **Install**. |
| 2. Choisis tes langues. | 2. Scegli le tue lingue. | 2. Choose your languages. |
| 3. Ouvre un livre, touche **▶**. | 3. Apri un libro, tocca **▶**. | 3. Open a book, tap **▶**. |

Android 10 or newer. No account, no computer needed.

<p align="center">
  <img src="docs/shelf.webp" width="260" alt="The bookshelf of the app, in French">
  &nbsp;&nbsp;
  <img src="docs/reading.webp" width="260" alt="A chapter being read aloud: the spoken word is lit up">
</p>

## The books

| Book | Language | Read by |
| --- | --- | --- |
| *Harry Potter e i metodi della razionalità*, 6 volumes | Italian | A voice for every character, recorded for this app |
| *Il piccolo principe* | Italian | A voice for every character, recorded for this app |
| *Harry Potter and the Methods of Rationality*, 6 volumes | English | The [official podcast](https://hpmorpodcast.com/) with its full cast, downloaded from its publisher |
| Your own EPUB books | Italian or English | The voice of your phone |

The word being spoken lights up, and a tap on any word starts the voice there. Listen while the audio arrives, or
download it for the road. The app speaks French, English and Italian and changes language at a tap.

## The teacher

![A lesson with Sofia: the learner's sentence, its correction and the reason](docs/teacher.webp)

Sofia and Serena talk with you in Italian or English, correct you gently and explain in French, English or Italian. They
answer by voice, within a second or so on a good graphics card. [Gemma](https://ollama.com/library/gemma4) does the
thinking on your computer: after the first start it works without the internet, and what you say stays with you.

You need Windows or Linux with Docker, 16 GB of memory and 25 GB of free space.
[Download Parliamo](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip), extract it, then

| | Windows | Linux |
| --- | --- | --- |
| Start the teacher | `start_windows.cmd` | `bash start_portable.sh` |
| Start it and link your phone | `start_phone.cmd` | `bash start_phone.sh` |

Every step is in the guide: [Français](DEMARRAGE.md) · [Italiano](AVVIO.md) · [English](QUICKSTART.md).

## More

- [Settings, backup, native Linux, and how the code is made](docs/DETAILS.md)
- [Sources and licences](THIRD_PARTY_NOTICES.md) of the books, the voices and the programs
- The code of Parliamo is under the [MIT licence](LICENSE).
