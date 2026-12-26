# Parliamo: the guide

[Français](DEMARRAGE.md) · [Italiano](AVVIO.md) · **English**

- [The app on your phone](#the-app-on-your-phone): books read aloud, without a computer or an account
- [The teacher on your computer](#the-teacher-on-your-computer): speak Italian or English with Gemma, without the internet
- [Both together](#both-together)
- [When something does not work](#when-something-does-not-work)

## The app on your phone

You need Android 10 or newer.

1. **[Download the app](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/releases/latest/download/Parliamo-Reader.apk)** with your phone, open the file and tap **Install**. If Android asks, allow your browser to install apps.
2. Choose the language of the app, then the one you want to learn. You can change both at any time, at the top of the screen.
3. Open a book and tap **▶**. The audio arrives chapter by chapter while you listen.

**While you read**

- The spoken word lights up. **Tap a word** to listen from there.
- **Press and hold** a word or a passage to hear it, or to translate it with the phone's translation app.
- The name of the character who is speaking appears above the buttons. The **1×** button sets the speed, the moon stops the reading after a while.
- With Bluetooth headphones the sound can lag behind the word: correct it in **Settings → Bluetooth headphone delay**.

**Without a connection.** On the page of a book, **Download all** keeps the audio on the phone. Allow about 170 MB per volume in Italian and 700 MB in English. **Free up** gives the space back without losing your place.

**Your own books.** **Add an EPUB book** opens a file without copy protection (DRM). The phone's own voice reads it, word by word too. If that voice is missing, the app offers to install it.

## The teacher on your computer

Sofia and Serena listen to you, answer aloud and correct your sentences with an explanation in English. Everything happens on your computer: no account, nothing is sent over the internet.

You need a 64-bit Intel or AMD computer with **16 GB of memory** and **25 GB of free space**. The first start downloads about 8 GB; after that you need no connection.

**Windows**

1. Install [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) with the settings it proposes (WSL 2), then open it once.
2. [Download Parliamo](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip). Right-click the file, **Extract All**.
3. In the folder, double-click **`start_windows.cmd`**. Leave the window open while it downloads: your browser opens when everything is ready.

**Linux**

1. Install Docker Engine and Compose for [Ubuntu](https://docs.docker.com/engine/install/ubuntu/) or [Debian](https://docs.docker.com/engine/install/debian/), and [allow your account to use it](https://docs.docker.com/engine/install/linux-postinstall/).
2. [Download Parliamo](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip) and extract it.
3. In that folder, run **`bash start_portable.sh`**.

| From then on | Windows | Linux |
| --- | --- | --- |
| Start | `start_windows.cmd` | `bash start_portable.sh` |
| Stop and free the memory | `stop_windows.cmd` | `bash stop_portable.sh` |
| Open the page | [localhost:18765](http://localhost:18765) | [localhost:18765](http://localhost:18765) |

**A good start**

- **Lessons** are short, with three goals. **Coffee** is a free conversation about anything you like.
- Tap the microphone and speak: the teacher hears the end of your sentence without a second tap. With **Hands-free** the microphone opens again after every answer.
- Stuck? **A hint** suggests an answer, **Simpler** says it in easier words.
- Tap a sentence to hear it again, slowly too, to translate it or to keep it in your **Notebook**. The notebook brings it back for review at the right moment.
- In the settings: your language, your level, the voice, its speed and your wishes for the teacher. Everyone in the house can have a profile.

**Updating.** Stop Parliamo, download and extract the new version, then run `update_windows.cmd` or `bash start_portable.sh --update` from the new folder. Your conversations and words are kept. If the old folder holds `.env`, `.portable-mode` or `.portable-phone`, copy them into the new one: they are your settings.

## Both together

Linked to the computer, the phone talks with the teacher, asks for help with a passage and finds your personal books. Books you have downloaded can be read anywhere.

1. Connect both devices to the same Wi-Fi, at home: everyone who uses it will be able to open the teacher and the profiles.
2. On the computer, run **`start_phone.cmd`** (Windows) or **`bash start_phone.sh`** (Linux). If a firewall asks, allow the private network only.
3. With the phone's camera, scan the code on the screen. Install the app if you need to, then tap **Link the app** and check that both codes match.

In a book, select a passage and tap **Ask Gemma**, or tap **Talk about it with Gemma** at the end of a chapter.

**iPhone and iPad.** The same page explains how to open the teacher and the books in Safari, with your computer's certificate for the microphone.

To keep phones out again: `start_windows.cmd -ComputerOnly` or `bash start_portable.sh --computer-only`.

## When something does not work

| Problem | What helps |
| --- | --- |
| WhatsApp or another messenger blocks the download | Open the link in Chrome. |
| “App not installed” | An older version, installed in another way, is still there. Uninstall it first. |
| Docker does not answer | Open Docker Desktop, wait until it is ready, then start again. |
| The first download stopped | Start again: what has arrived is kept. |
| The answers are slow | Close heavy programs. With an NVIDIA card: `start_windows.cmd -Gpu` or `bash start_portable.sh --gpu`. |
| The microphone does not work | Open the page through `localhost` and allow the microphone in the browser. Headphones keep the teacher from hearing herself. |
| The phone no longer finds the computer | Its address may have changed: run `start_phone` again and scan the code once more. |
| The computer has several networks | Give its Wi-Fi address: `start_phone.cmd -PhoneHost 192.168.1.20` or `bash start_phone.sh --phone-host 192.168.1.20`. |

[Advanced settings, backup and code](docs/DETAILS.md) · [Sources and licences](THIRD_PARTY_NOTICES.md)
