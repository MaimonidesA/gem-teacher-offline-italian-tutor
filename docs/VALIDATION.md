# Validation

The repository includes automated Python regressions, isolated browser checks,
and a [GitHub Actions workflow](../.github/workflows/validate.yml).

| Check | What it covers |
| --- | --- |
| Python suite | Learning storage, profiles, lessons, books, audio, HTTP boundaries, downloads and launcher lifecycle |
| Linux image build | Pinned Python/Piper dependencies, compiled Whisper and public teaching resources |
| Windows runner | Actual Windows PowerShell 5.1 parsing and launcher lifecycle, with a fake Docker command |
| Browser checks | Teacher controls, saved drafts, reading, audio separation, phone layouts and HTTPS microphone capture |

Windows launcher tests run from a path containing spaces and cover first setup,
cached starts, updates, CPU/GPU choices, resource defaults, phone sharing, stop,
and failures. They do **not** install Docker Desktop or simulate its WSL backend.
A Linux container cannot simulate Windows desktop behavior.

The complete Docker application is tested separately on Linux with isolated
volumes. Physical Android/iPhone certificate installation, a real microphone,
Windows Docker Desktop setup and Windows GPU passthrough need device testing.
Browser automation uses synthetic microphone input and does not establish those
hardware-specific guarantees.

## Performance sample

On the development computer, limiting Piper's CPU pools and disabling idle
spinning reduced worker threads from **47 to 5** with three voices loaded.
For five warm Italian samples of roughly four seconds of audio, median synthesis
time changed from **0.180 to 0.158 seconds**; median process CPU time from
**2.99 to 0.28 seconds**. This measures speech synthesis, not AI response latency,
and is a one-machine sample rather than a speed guarantee.

Model metadata caching avoids repeat `/api/show` requests while still checking
the installed inventory, changed model digests and cloud-model restrictions.
Health refreshes preserve unsaved settings. Portable CPU limits adapt to
Docker's available cores, and model generation remains serialized.

## Repeat checks

Run these commands from the repository folder:

```bash
python3 -m unittest discover -s tests -q
bash -n start_portable.sh stop_portable.sh
node --check web/app.js
node --check web/story.js
docker compose config --quiet
```

On Windows:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/test_portable_windows.ps1
```

Browser scripts use an externally supplied Playwright/Chromium installation;
it is a development tool, not an application dependency. See the
[detailed test commands](USER_GUIDE.md#validation). Temporary Docker tests must
remove their own containers, volumes, images and builder; never prune unrelated
Docker resources.
