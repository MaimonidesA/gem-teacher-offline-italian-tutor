# Install Parliamo

Use a 64-bit Intel or AMD computer with at least **16 GB RAM**, **25 GB free
space** and internet access for the first setup. A graphics card is optional.

## Windows

1. **[Install Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/)**.
   Choose **WSL 2** and **Linux containers**. Follow any prompts to update WSL,
   enable virtualization or restart Windows. Open Docker Desktop and wait for
   the engine to start.
2. **[Download Parliamo ZIP](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip)**.
   Right-click the ZIP, choose **Extract All**, then open the extracted project
   folder. Double-click **`start_windows.cmd`** (shown as **start_windows** if
   Windows hides file extensions).

**Leave the window open** during the first download of several gigabytes.
Your browser opens automatically. If it doesn't, open
[localhost:18765](http://localhost:18765) once the window says **Ready**.
You can type or allow microphone access to speak.

**To start reading**, open **Lire ensemble / Story Time**, choose **I metodi
della razionalità** and press **Écouter / Listen**. Setup downloads all six
Italian HPMOR volumes and the voices. **Nicola** narrates in Italian,
**Cori** reads British English and **SIWIS** reads French. Audio is generated
locally as you read. If a book or voice is missing, connect to the internet
and double-click **`update_windows.cmd`**.

**Optional** — To prepare every page in advance, keep Parliamo running and
double-click **`prepare_hpmor_audio.cmd`**. Allow several hours and about
13 GB of extra space. You can already read offline without this step.

## Linux

1. Install [Docker Engine and the Compose plugin](https://docs.docker.com/engine/install/)
   for your distribution. Confirm `docker info` and `docker compose version`
   work from your user account; see Docker’s
   [Linux access instructions](https://docs.docker.com/engine/install/linux-postinstall/)
   if access is denied.
2. [Download and extract Parliamo](https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/archive/refs/heads/main.zip).
   Open a terminal in that folder and run

   ```bash
   bash start_portable.sh
   ```

Keep the terminal open for the first download. Linux gets the same books and
voices. Both installations include Python, Piper, Whisper and Ollama.

## Every day

| Action | Windows | Linux |
| --- | --- | --- |
| Start | Open Docker Desktop, then `start_windows.cmd` | `bash start_portable.sh` |
| Stop and free model memory | `stop_windows.cmd` | `bash stop_portable.sh` |
| Open the tutor | [localhost:18765](http://localhost:18765) | [localhost:18765](http://localhost:18765) |

Later starts reuse the installed files and work without internet. Closing the
browser leaves the tutor running. **Stop** stops its containers and keeps your
notes and downloaded models. Existing native installations keep using port 8765.

## Use your phone

1. Connect the phone and computer to the same trusted Wi-Fi. Find the computer's
   **IPv4 address** in its Wi-Fi/network settings (for example `192.168.1.20`).
2. From the extracted folder, enable phone sharing using **your** address:

   | Windows terminal | Linux terminal |
   | --- | --- |
   | `.\start_windows.cmd -PhoneHost 192.168.1.20` | `bash start_portable.sh --phone-host 192.168.1.20` |

3. Scan the **QR on Parliamo’s opening screen** with your phone camera, or open
   the printed **phone setup address**. The QR is also in Preferences → On my
   phone and is generated locally without internet. Follow the page’s one-time
   certificate installation/trust instructions for Android or iPhone, then open
   the secure address and allow the microphone. The books, teacher discussions,
   answers and notes use the same learning profile as the computer.

Keep the computer awake with Parliamo running. Bookmark the secure page or add it
to your home screen. If the firewall asks, allow access on your private network;
the default ports are **18765 and 19443**. Phone sharing needs Compose 2.24.4+.
It is remembered on later starts. If your Wi-Fi address changes, repeat step 2.
The saved certificate authority is retained.

To return to computer-only access, run `.\start_windows.cmd -ComputerOnly` or
`bash start_portable.sh --computer-only`. Existing native Linux users can keep
their [current phone setup](docs/USER_GUIDE.md#use-your-phone-on-the-same-wi-fi).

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
