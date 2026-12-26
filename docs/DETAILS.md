# Parliamo in detail

- [Settings of the Docker version](#settings-of-the-docker-version)
- [Backup, restore, remove](#backup-restore-remove)
- [Linux without Docker](#linux-without-docker)
- [The code](#the-code)
- [The Android app](#the-android-app)
- [The recordings](#the-recordings)

## Settings of the Docker version

Options of the start commands:

| Windows | Linux | |
| --- | --- | --- |
| `-Gpu`, `-Cpu` | `--gpu`, `--cpu` | Use the NVIDIA card or only the processor. Remembered. |
| `-PhoneHost ADDRESS` | `--phone-host ADDRESS` | Let phones in at this address. Remembered. |
| `-ComputerOnly` | `--computer-only` | Keep phones out again. |
| `-NoBrowser` | `--no-browser` | Do not open the page. |
| `-Action Status`, `-Action Logs` | `--status`, `--logs` | See what is running, or why it is not. |

The graphics card needs Docker's NVIDIA support: [Windows](https://docs.docker.com/desktop/features/gpu/),
[Linux](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html). Its first start takes
about a minute longer.

To change anything else, write it into a file named `.env` in the same folder:

| Setting | Default | |
| --- | --- | --- |
| `PARLIAMO_PORT` | `18765` | Page on this computer |
| `PARLIAMO_PHONE_PORT` | `19443` | Secure page for phones |
| `PARLIAMO_MODEL` | `gemma4:e2b` | Any Gemma 4 of Ollama; bigger ones need more memory |
| `PARLIAMO_NUM_THREADS`, `PARLIAMO_MODEL_CPUS` | half of the processor, at most 8 | |
| `PARLIAMO_MODEL_MEMORY` | `10g` | Limit for the model |
| `PARLIAMO_APP_CPUS`, `PARLIAMO_APP_MEMORY` | `2`, `2g` | Limits for the app |

Phones use ports 18765 and 19443. Open them in the firewall for the private network only, never on the router. Compose
2.24.4 or newer is needed for phones.

## Backup, restore, remove

Everything you have learned is in the volume `gemma-teacher-portable_app-data`. In the Parliamo folder, with Parliamo running:

```bash
docker compose cp app:/var/lib/parliamo/. ../parliamo-backup
```

To bring it back:

```bash
docker compose cp ../parliamo-backup/. app:/var/lib/parliamo
docker compose run --rm --no-deps --user 0:0 --cap-add CHOWN --cap-add DAC_OVERRIDE --entrypoint chown app -R 10001:10001 /var/lib/parliamo
docker compose restart app
```

The backup holds your conversations and the private key of this computer's certificate: keep it to yourself.

To remove Parliamo but keep what you learned: `docker compose down`, then `docker image rm parliamo-portable:local`.
`docker compose down --volumes` **also deletes everything you learned**, the voices and the model.

## Linux without Docker

With Python 3 and your own [Ollama](https://ollama.com/download) (0.30.9 or newer for the current Gemma 4 packages):

```bash
ollama pull gemma4
./start_teacher.sh          # http://localhost:8765; the voices are installed at the first start
./stop_teacher.sh
./install_desktop.sh        # an icon among your programs; --uninstall removes it
```

It keeps its data in `data/`, apart from the Docker version. Both can live on the same computer.

## The code

Python's standard library on the server and plain JavaScript modules in the pages: there is nothing to build.

| Folder | |
| --- | --- |
| [teacher/](../teacher/) | The server. `engine.py` asks the model, `server.py` answers the pages, `speech.py` and `voices.py` speak, `store.py` remembers, `library.py` keeps the books, `network.py` lets phones in. |
| [web/](../web/) | The teacher's pages. `talk.js` is the conversation, `voice.js` the microphone and the loudspeaker, `words.js` every text in three languages. |
| [web/reader/](../web/reader/) | The books. The same pages run in the Android app, on the teacher's computer and in the browser of an iPhone; `platform.js` is the only file that knows the difference. |
| [mobile/](../mobile/) | The Android app around those pages: playing in the background, downloads, the phone's own voices. |
| [scripts/](../scripts/) | Installing, starting, building. [scripts/narrate/](../scripts/narrate/) makes the recordings. |
| [resources/](../resources/) | The lessons (`course.json`), the list of books (`library.json`), the voices to install (`voices.json`). |

**Why the teacher answers quickly.** One request to the model streams the spoken answer, and each sentence is spoken as
soon as it is complete. Corrections and goals follow in a second request, which gives way when the learner speaks again.
The page sends a recording after a short silence and takes it back if the learner goes on. Gemma 4 hears the recording
itself, so there is no separate speech recognition.

**Tests**

```bash
python3 -m unittest discover -s tests
PLAYWRIGHT_MODULE=/path/to/playwright node tests/pages.cjs
```

The second one uses the pages in a real browser, with a stand-in for the model. GitHub runs both, and the start commands
on Windows and Linux.

## The Android app

```bash
python3 scripts/build_reader.py --image IMAGE     # an image with Gradle 8.9, JDK 17 and Android SDK 35
```

The first build creates a signing key in `data/reader/public-signing`. **Keep a copy of it**: without it, nobody can update
an app that is already installed. Raise `versionCode` in [mobile/app/build.gradle](../mobile/app/build.gradle) for each release.

## The recordings

The voices are synthetic. Each one was designed from a description in words; none imitates a real person. It takes an
NVIDIA card with 8 GB.

1. `voices.py` designs the voices.
2. `cast.py BOOK` decides, with Gemma, who says each line.
3. `render.py BOOK` records the chapters, listens to every clip and repeats those that do not say their text.
4. `align.py` finds the moment of every word in the English podcast.
5. `python3 scripts/build_library.py` puts texts, word times and recordings together. Books named in `PERSONAL` keep their
   recording on this computer.

The last step writes `resources/library.json` and links the files to upload in `data/library/release`. They belong to the
GitHub release named `library`; files are named after their content, so the ones already there never change. Apps look
at the list in that release, so new books appear without a new app. Mark the release with the app, not this one, as the latest.
