#!/usr/bin/env python3
"""Download pinned speech assets once; normal startup only checks local receipts."""
import argparse
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "resources/portable-assets.json"
RECEIPT = ".portable-assets.json"

# Keep both upgrades separate so existing base receipts stay valid offline.
PIPER_BASE = ("https://huggingface.co/rhasspy/piper-voices/resolve/"
              "d5de91c972ba5a13cea0e77a63fda1623faac2c1/")
SIWIS_BASE = PIPER_BASE + "fr/fr_FR/siwis/medium/"
SIWIS = (
    {"path": "voices/fr-siwis-MODEL_CARD", "url": SIWIS_BASE + "MODEL_CARD", "size": 284,
     "sha256": "bd8b8d079d4d3d2c4cc20345889bbcd586d72f021a132f93357a763eb5232cce"},
    {"path": "voices/fr-siwis.onnx.json", "url": SIWIS_BASE + "fr_FR-siwis-medium.onnx.json", "size": 4875,
     "sha256": "39479916c2db192b5ac9764daddd0c744d83e023ad890c6976c0633ae4df8959"},
    {"path": "voices/fr-siwis.onnx", "url": SIWIS_BASE + "fr_FR-siwis-medium.onnx", "size": 63_201_294,
     "sha256": "641d1ab097da2b81128c076810edb052b385decc8be3381814802a64a73baf99"},
)
CORI_BASE = PIPER_BASE + "en/en_GB/cori/medium/"
CORI = (
    {"path": "voices/en-cori-MODEL_CARD", "url": CORI_BASE + "MODEL_CARD", "size": 474,
     "sha256": "38d76dfde845837b184668f8bab1c6426ad740b1af0fcebc349037822739e536"},
    {"path": "voices/en-cori.onnx.json", "url": CORI_BASE + "en_GB-cori-medium.onnx.json", "size": 4966,
     "sha256": "e262c16d7f192f69d4edd6b4ef8a5915379e67495fcc402f1ab15eeb33da3d36"},
    {"path": "voices/en-cori.onnx", "url": CORI_BASE + "en_GB-cori-medium.onnx", "size": 63_531_379,
     "sha256": "1899f98e5fb8310154f3c2973f4b8a929ba7245e722b3d3a85680b833d95f10d"},
)


def manifest(path=MANIFEST):
    raw = Path(path).read_bytes()
    result = json.loads(raw)
    for item in result["files"]:
        relative = Path(item["path"])
        if relative.is_absolute() or ".." in relative.parts or not relative.parts:
            raise ValueError("Invalid asset destination in the manifest.")
        if not item["url"].startswith("https://huggingface.co/"):
            raise ValueError("Asset downloads must use the pinned upstream HTTPS source.")
        if len(item["sha256"]) != 64 or item["size"] <= 0:
            raise ValueError("Every asset needs a SHA-256 checksum and byte size.")
    return result["files"], hashlib.sha256(raw).hexdigest()


def checksum(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def valid(path, item):
    return (path.is_file() and path.stat().st_size == item["size"]
            and checksum(path) == item["sha256"])


def ready(runtime, *, manifest_path=MANIFEST, full=False):
    """Fast startup: the receipt is only written after all checksums pass."""
    runtime = Path(runtime)
    try:
        files, digest = manifest(manifest_path)
        receipt = json.loads((runtime / RECEIPT).read_text())
        if receipt["manifest_sha256"] != digest:
            return False
        for item in files:
            path = runtime / item["path"]
            stat = path.stat()
            recorded = receipt["files"][item["path"]]
            if stat.st_size != item["size"] or stat.st_mtime_ns != recorded["mtime_ns"]:
                return False
            if full and not valid(path, item):
                return False
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def download(item, target, *, opener=urllib.request.urlopen):
    """Publish a complete verified file atomically, retaining good existing files."""
    target.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        handle, temporary = tempfile.mkstemp(prefix=".download-", dir=target.parent)
        temporary = Path(temporary)
        try:
            digest, received, last_report = hashlib.sha256(), 0, 0
            with os.fdopen(handle, "wb") as output:
                request = urllib.request.Request(item["url"], headers={"User-Agent": "Parliamo-setup/1"})
                with opener(request, timeout=60) as response:
                    while chunk := response.read(1024 * 1024):
                        output.write(chunk)
                        digest.update(chunk)
                        received += len(chunk)
                        if received > item["size"]:
                            raise ValueError(f"Unexpected download size: {item['path']}")
                        if received - last_report >= 32 * 1024 * 1024:
                            print(f"  {received // 1048576}/{item['size'] // 1048576} MiB", flush=True)
                            last_report = received
            if received != item["size"] or digest.hexdigest() != item["sha256"]:
                raise ValueError(f"Checksum mismatch: {item['path']}. No replacement was installed.")
            temporary.replace(target)
            return
        except (OSError, ValueError):
            if attempt == 2:
                raise
            print(f"Retrying {item['path']} ({attempt + 2}/3)…", flush=True)
            time.sleep(attempt + 1)
        finally:
            temporary.unlink(missing_ok=True)


def install_voice(runtime, files, name, *, opener):
    """Verify every file before publishing the new voice, model last."""
    runtime = Path(runtime)
    missing = [item for item in files if not valid(runtime / item["path"], item)]
    if missing:
        (runtime / "voices").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=runtime / "voices") as staging:
            for item in missing:
                print(f"Downloading {item['path']}…", flush=True)
                download(item, Path(staging) / item["path"], opener=opener)
            for item in missing:
                (Path(staging) / item["path"]).replace(runtime / item["path"])
    print(f"{name} voice verified and ready for offline use.", flush=True)


def install_french(runtime, *, opener=urllib.request.urlopen):
    install_voice(runtime, SIWIS, "French SIWIS", opener=opener)


def install_english(runtime, *, opener=urllib.request.urlopen):
    install_voice(runtime, CORI, "British English Cori", opener=opener)


def install_upgrades(runtime, *, opener=urllib.request.urlopen):
    """Keep working base voices if an optional voice server is unavailable."""
    missing = []
    for language, upgrade in (("French SIWIS", install_french), ("English Cori", install_english)):
        try:
            upgrade(runtime, opener=opener)
        except (OSError, ValueError, HTTPException) as exc:
            missing.append(language)
            print(f"{language} unavailable ({exc}). Keeping the original voice.", flush=True)
    return missing


def install(runtime, *, manifest_path=MANIFEST, opener=urllib.request.urlopen):
    runtime = Path(runtime)
    runtime.mkdir(parents=True, exist_ok=True)
    files, digest = manifest(manifest_path)
    missing = [item for item in files if not valid(runtime / item["path"], item)]
    required = sum(item["size"] for item in missing) + 128 * 1024 * 1024
    if missing and shutil.disk_usage(runtime).free < required:
        raise ValueError(f"Speech setup needs {required // 1048576} MiB free in Docker storage.")
    for item in missing:
        print(f"Downloading {item['path']}…", flush=True)
        download(item, runtime / item["path"], opener=opener)
    receipt = {"manifest_sha256": digest, "files": {
        item["path"]: {"sha256": item["sha256"], "size": item["size"],
                       "mtime_ns": (runtime / item["path"]).stat().st_mtime_ns}
        for item in files}}
    handle, temporary = tempfile.mkstemp(prefix=".receipt-", dir=runtime)
    try:
        with os.fdopen(handle, "w") as output:
            json.dump(receipt, output, indent=2)
        Path(temporary).replace(runtime / RECEIPT)
    finally:
        Path(temporary).unlink(missing_ok=True)
    print("Speech assets verified and ready for offline use.", flush=True)
    return install_upgrades(runtime, opener=opener) if manifest_path == MANIFEST else []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=Path(os.environ.get("PARLIAMO_RUNTIME", ROOT / "runtime")))
    voice = parser.add_mutually_exclusive_group()
    voice.add_argument("--french", action="store_true", help="Install or verify only the French SIWIS voice")
    voice.add_argument("--english", action="store_true", help="Install or verify only the British English Cori voice")
    parser.add_argument("--check", action="store_true", help="Verify base assets or the selected voice offline")
    args = parser.parse_args()
    if args.check:
        files = SIWIS if args.french else CORI if args.english else None
        ok = (all(valid(args.runtime / item["path"], item) for item in files) if files
              else ready(args.runtime, full=True))
        raise SystemExit(0 if ok else 1)
    try:
        if args.french:
            install_french(args.runtime)
        elif args.english:
            install_english(args.runtime)
        else:
            install(args.runtime)
    except (OSError, ValueError, HTTPException) as exc:
        raise SystemExit(f"Speech setup failed ({exc})") from exc


if __name__ == "__main__":
    main()
