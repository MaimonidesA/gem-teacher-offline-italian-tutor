#!/usr/bin/env python3
"""Download pinned speech assets once; normal startup only checks local receipts."""
import argparse
import hashlib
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=Path(os.environ.get("PARLIAMO_RUNTIME", ROOT / "runtime")))
    parser.add_argument("--check", action="store_true", help="Verify all installed checksums without downloading")
    args = parser.parse_args()
    if args.check:
        raise SystemExit(0 if ready(args.runtime, full=True) else 1)
    install(args.runtime)


if __name__ == "__main__":
    main()
