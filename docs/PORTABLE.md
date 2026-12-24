# Portable setup details

The portable package runs the same Linux application on Docker Engine or Windows
Docker Desktop. The browser stays on your computer. Docker Desktop supplies the
Linux environment on Windows; it does not turn a Linux container into Windows.
Use the [short installation guide](../INSTALL.md) for normal setup.

## Isolation and storage

The Compose project is **`gemma-teacher-portable`**. It owns three Docker volumes:

| Volume | Contents |
| --- | --- |
| `gemma-teacher-portable_app-data` | Learner profiles, notes, books, conversations and saved audio |
| `gemma-teacher-portable_speech-assets` | Downloaded voices and speech recognition model |
| `gemma-teacher-portable_ollama-data` | Local language model |

No source folder or existing native data directory is mounted into the app.
Ollama is private to the Compose network. By default only the app port is
published, on `127.0.0.1:18765`. Optional
[phone sharing](../INSTALL.md#use-your-phone) publishes the setup and HTTPS ports
on the detected private address as well as loopback. Use `start_phone.cmd`
or `bash start_phone.sh` to enable it and open the QR code. Host and Origin
checks remain active in both modes. Use a trusted network since devices on
it can access profiles.

You can keep the original native Linux app running on port 8765. The portable
copy starts with its own learner profiles and downloads; it does not import your
existing book recordings or notes automatically. Public lesson resources are
included. Model and voice downloads are verified and retained for offline use.

## Italian books and voices

First setup downloads the [translator’s PDF and EPUB](https://sites.google.com/site/hpeimdr/)
and the Nicola narration model (about 335 MB together). It checks the files
and prepares six volumes with 122 chapters for **Story Time**. The first
listen generates each page and its word timings on your computer. Replays
use the saved audio. Sofia uses Paola for Italian explanations and examples.
Serena is also included.

If a download fails, [run Update](../INSTALL.md#update) while online to
retry missing books and voices. Normal starts reuse the local files.
See [reading and optional audio preparation](USER_GUIDE.md#six-volume-italian-hpmor-edition)
to prepare the entire series in advance.

## British English voice

Setup and Update install **Cori**. To install only this voice while the app
is running, run the following command from the extracted folder.

```bash
docker compose exec app python scripts/install_speech_assets.py --english
```

The download is about 64 MB. Add `--check` to verify it offline. If the
download fails, you can keep using Jenny and retry later.

## French voice

Setup and Update install **SIWIS**. To install only this voice while the app
is running, run the following command from the extracted folder.

```bash
docker compose exec app python scripts/install_speech_assets.py --french
```

The download is about 63 MB. Add `--check` to verify it offline. If the
download fails, you can keep using UPMC and retry later.

## CPU and NVIDIA GPU

The default is CPU mode with the smaller **`gemma4:e2b`** local model. It supports
audio input; Whisper is also installed for transcription fallback. The native
installation retains its existing model choice.

The launchers give the app up to 2 CPU cores / 2 GB RAM. Ollama gets half the
CPU cores available to Docker (at least 1, at most 4) and a 10 GB RAM limit.
One model and one generation run at a time. Speech uses
two processing threads and the model becomes idle after five minutes. These are
limits, not reserved allocations. CPU replies can be slower than GPU replies.
Container swap is disabled to prevent heavy model paging from slowing the whole
computer; a model that exceeds its limit needs a smaller model or more memory.

For NVIDIA acceleration:

1. Install a supported NVIDIA driver. On Linux, also configure the official
   [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).
   On Windows, use Docker Desktop’s
   [WSL 2 GPU support](https://docs.docker.com/desktop/features/gpu/).
2. From the extracted folder, run `.\start_windows.cmd -Gpu` on Windows or
   `bash start_portable.sh --gpu` on Linux.

The choice is remembered in `.portable-mode`. Return to CPU with `-Cpu` or
`--cpu`. AMD/Intel GPU acceleration is not configured by these launchers.

Advanced overrides can be placed in an ignored `.env` beside `compose.yaml`:

```dotenv
PARLIAMO_PORT=18765
PARLIAMO_MODEL=gemma4:e2b
PARLIAMO_MODEL_CPUS=4
PARLIAMO_MODEL_MEMORY=10g
PARLIAMO_APP_CPUS=2
PARLIAMO_APP_MEMORY=2g
```

Stop and start after changing limits. A different model needs a one-time
download; existing learners keep their selected model until changed in
**Preferences**. Larger models need larger limits and more available RAM/VRAM.
Docker Desktop’s own VM memory limit must also leave enough room for both
containers. Leave memory for Windows and your other applications.

## Backup and restore

**Export my data** in the app saves a readable JSON record for the current
learner. For a complete restorable backup, including all profiles and audio:

1. Stop Parliamo with the Stop launcher. It retains the container needed for
   copying. Do not remove its data volume.
2. From the repository folder run:

   ```bash
   docker compose cp app:/var/lib/parliamo/. ../parliamo-backup
   ```

3. This creates `parliamo-backup` beside the repository folder. Keep it private
   and use a new destination name for each backup. Model and voice downloads can be
   recreated; back up all three named volumes if you need a fully offline move.

To restore, first prepare a fresh portable installation, stop it, and run these
commands from its repository folder, with `parliamo-backup` beside that folder:

```bash
docker compose cp ../parliamo-backup/. app:/var/lib/parliamo
docker compose run --rm --no-deps --user 0:0 --cap-add CHOWN --cap-add DAC_OVERRIDE --entrypoint chown app -R 10001:10001 /var/lib/parliamo
```

The second command gives the restored files back to the app's user; Docker's
copy command otherwise creates root-owned files. Start again. Restore only
your own trusted backup; it replaces files of the same name. Keep the whole
backup directory together, including the profile database.
See Docker's [copy behavior](https://docs.docker.com/reference/cli/docker/container/cp/).

## Phone sharing

The optional `compose.phone.yaml` publishes HTTP setup on 18765 and HTTPS on
19443. The launchers validate and remember the computer's private IPv4 address in
`.portable-phone`. Docker cannot reliably discover the host Wi-Fi address, so
repeat the phone command when that address changes. Native Linux phone sharing
continues to discover Wi-Fi changes automatically.

The certificate authority and private keys stay in the app-data volume. Reusing
that volume preserves phone trust across updates and address changes. The
browser setup page explains how to install/trust the certificate; bypassing a
certificate warning alone does not enable microphone access. Use a trusted
network: learners on that network can access the shared profiles.

Set `PARLIAMO_PHONE_PORT` in `.env` if 19443 is occupied. `--computer-only` /
`-ComputerOnly` removes the saved phone choice and recreates the app with its
loopback-only port. Stop retains that choice for the next start.

## Updating and removal

Use the [Update steps](../INSTALL.md#update) after downloading new code. Normal
starts never rebuild the image or refresh an installed model automatically.
Keep a backup before updating. Do not change the Compose project name if you
want to keep using its existing volumes.

To remove containers while retaining saved work:

```bash
docker compose down
```

To remove this installation **and permanently delete its learning data, voices
and models**, run `docker compose down --volumes`, then
`docker image rm parliamo-portable:local`. These commands target this project;
do not use global Docker prune commands as an uninstall step.

## Troubleshooting and diagnostics

Run these commands from the extracted repository folder:

```bash
docker compose ps
docker compose logs --tail 60 app ollama
docker compose exec app python -m teacher doctor
```

If the port is occupied, set a free `PARLIAMO_PORT` in `.env`, then restart.
If the browser cannot record, use `http://localhost:PORT` on the same computer;
an ordinary HTTP LAN address does not grant microphone access.
If a model exits for lack of memory, choose a smaller model or raise its limit
only when your computer and Docker VM have enough available memory.

First setup needs Docker Hub, Python/Debian package servers, Hugging Face,
GitHub and Ollama’s model registry. A proxy/firewall that blocks these downloads
can prevent setup; normal use needs none of those external services.
See [component attribution](../THIRD_PARTY_NOTICES.md) and
[validation coverage](VALIDATION.md).
