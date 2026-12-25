# Install Parliamo

**Android** · [Français](DEMARRAGE.md) · [Italiano](AVVIO.md) · [English](QUICKSTART.md)

To read and listen in Italian or English on Android, start with the reader alone. The following
steps add the teacher, shared library and browser access on a computer.

Use a 64-bit Intel or AMD computer with at least **16 GB RAM**, **25 GB free
space** and internet access for the first setup. A graphics card is optional.

## Windows

1. **[Install Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/)**.
   Choose **WSL 2** and **Linux containers**. Follow any prompts to update WSL,
   enable virtualization or restart Windows. Open Docker Desktop and wait for
   the engine to start.
2. **[Download Parliamo ZIP](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip)**.
   Right-click the ZIP, choose **Extract All**, then open the extracted project
   folder. For a phone on your trusted home Wi-Fi, double-click **`start_phone.cmd`**
   (shown as **start_phone** if file extensions are hidden). For a computer-only
   first setup, double-click **`start_windows.cmd`** instead.

**Leave the window open** during the first download of several gigabytes.
Your browser opens automatically. If it doesn't, open
[localhost:18765](http://localhost:18765) once the window says **Ready**.
For a phone, [scan the QR code](#use-your-phone). You can type or allow
microphone access to speak.

**To learn English**, choose **English** beside the flag and **Français** or
**Italiano** for help. Open **Offline books** to start reading.

**To read in Italian**, open **Lire ensemble / Story Time**, choose **I metodi
della razionalità** and press **Écouter / Listen**. Setup downloads all six
HPMOR volumes in both Italian and English. **Nicola** narrates in Italian,
**Cori** reads British English and **SIWIS** reads French. Audio is generated
locally as you read. If a book or voice is missing, connect to the internet
and double-click **`update_windows.cmd`**.

**Optional** — To prepare all Italian HPMOR audio in advance, keep Parliamo
running and double-click **`prepare_hpmor_audio.cmd`**. Allow several hours and about
16 GB of extra space for the original audio and phone copies. You can already read offline without this step.

## Linux

1. Install Docker Engine and the Compose plugin for [Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
   or [Debian](https://docs.docker.com/engine/install/debian/). Confirm `docker info` and `docker compose version`
   work from your user account. See Docker’s
   [Linux access instructions](https://docs.docker.com/engine/install/linux-postinstall/)
   if access is denied.
2. [Download and extract Parliamo](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip).
   Open a terminal in that folder. For a phone on your trusted home Wi-Fi,
   run **`bash start_phone.sh`**. For a computer-only first setup,
   run **`bash start_portable.sh`**.

Keep the terminal open for the first download. Linux gets the same books and
voices. Both installations include Python, Piper, Whisper and Ollama.

## Every day

Choose **English** or **Italiano** beside the flag, then choose your support
language. Open **Offline books** (**Livres hors ligne** or **Libri offline**)
for the [standalone reader and optional English podcast](docs/READER.md).

| Action | Windows | Linux |
| --- | --- | --- |
| Start | Open Docker Desktop, then `start_windows.cmd` | `bash start_portable.sh` |
| Stop and free model memory | `stop_windows.cmd` | `bash stop_portable.sh` |
| Open the tutor | [localhost:18765](http://localhost:18765) | [localhost:18765](http://localhost:18765) |

Later starts reuse the installed files and work without internet. Closing the
browser leaves the tutor running. **Stop** stops its containers and keeps your
notes and downloaded models. Existing native installations keep using port 8765.

## Use your phone

1. Connect both devices to the same **trusted private Wi-Fi**. Other people
   on that network can access the teacher and profiles. Phone sharing needs
   Docker Compose 2.24.4 or newer. If prompted by a firewall, allow the
   program only on your private network (default ports **18765** and **19443**).
2. Run **`start_phone.cmd`** on Windows or **`bash start_phone.sh`** on Linux.
   The launcher finds the computer’s address and opens the installation QR.
   If necessary, choose **Phone QR** (**QR téléphone**) beside **Offline books**.
3. **Android books**. Scan with your camera, install the app if needed, then
   return to the page and tap **Connect this computer**. Check the code in
   the app against the one on the computer. Cancel if they differ.
   [Download or remove books](docs/READER.md#download-or-remove-books).
4. **iPhone or live lessons**. Use **Preferences → On my phone** on the
   computer. Follow the HTTPS setup for your own computer, open the secure
   site and allow microphone access. Keep the computer awake for lessons.

Sharing stays on for later starts. Run the phone launcher again if your
address changes. If it finds several networks, use the computer’s Wi-Fi IPv4
address in place of the example below, in a terminal in the extracted folder.

| Action | Windows | Ubuntu / Debian |
| --- | --- | --- |
| Select an address | `.\start_phone.cmd -PhoneHost 192.168.1.20` | `bash start_phone.sh --phone-host 192.168.1.20` |
| Turn off sharing | `.\start_windows.cmd -ComputerOnly` | `bash start_portable.sh --computer-only` |

Existing native Linux users can keep their [current phone setup](docs/USER_GUIDE.md#use-your-phone-on-the-same-wi-fi).

## Update

Stop Parliamo, then download and extract the latest ZIP. Before starting it,
copy any existing `.env`, `.portable-mode` and `.portable-phone` files from the
old folder to the new one to retain custom settings, GPU and phone choices.
Run the update from the new folder to rebuild the app and check for missing
books and voices.

| Windows | Linux terminal |
| --- | --- |
| Double-click **`update_windows.cmd`** | `bash start_portable.sh --update` |

Updates need internet. The named Docker volumes retain your learning data and
models even when the extracted folder changes. Keep the default project name.
For a complete backup before updating, follow the
[backup instructions](docs/PORTABLE.md#backup-and-restore).

## If something does not start

- **Docker unavailable:** start Docker Desktop or the Docker Engine service, then retry.
- **Download interrupted:** run Start again; completed downloads are reused.
- **Browser did not open:** visit [http://localhost:18765](http://localhost:18765).
- **Slow replies or insufficient memory:** close other heavy applications;
  see [resource settings and optional NVIDIA acceleration](docs/PORTABLE.md).
- **Microphone blocked:** use the localhost address and allow microphone access
  in the browser. Headphones help prevent the teacher hearing its own voice.

More details: [portable setup](docs/PORTABLE.md) ·
[using the tutor](docs/USER_GUIDE.md) · [test coverage](docs/VALIDATION.md).
