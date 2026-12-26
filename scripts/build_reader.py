#!/usr/bin/env python3
"""Build the Android app: resources/reader/Parliamo-Reader.apk.

    python3 scripts/build_reader.py --image <local image with Gradle 8.9, JDK 17 and Android SDK 35>

--personal builds the variant with the ID and key of the first private installations instead, so
that a phone which already has it can be updated in place.
"""
import argparse
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / 'data/reader'
PUBLIC_APK, PERSONAL_APK = ROOT / 'resources/reader/Parliamo-Reader.apk', PRIVATE / 'Parliamo-Reader-private.apk'
BROWSER_ONLY = shutil.ignore_patterns('sw.js', 'install.*', 'manifest.webmanifest')


def signing_key():
    """Android only accepts updates signed with the same key: keep a backup of this folder."""
    folder = PRIVATE / 'public-signing'
    if not folder.exists():
        folder.mkdir(parents=True, mode=0o700)
        password = folder / 'password'
        password.write_text(secrets.token_hex(32))
        password.chmod(0o600)
        subprocess.run(['keytool', '-genkeypair', '-keystore', str(folder / 'release.p12'), '-storetype', 'PKCS12',
                        '-storepass:file', str(password), '-keyalg', 'RSA', '-keysize', '3072', '-validity', '12000',
                        '-alias', 'parliamo', '-dname', 'CN=Parliamo Reader'], check=True)
    if not (folder / 'release.p12').is_file() or not (folder / 'password').is_file():
        raise SystemExit(f'The signing key in {folder} is incomplete. Restore it from your backup.')
    return folder


def gradle(project, signing, image):
    command = ['gradle', '--no-daemon', '--max-workers=4', ':app:assembleRelease']
    if not image:
        subprocess.run(command, cwd=project, check=True, env={**os.environ, **({'PARLIAMO_SIGNING_DIR': str(signing)} if signing else {})})
        return
    cache, home = ROOT / 'artifacts/android-gradle', PRIVATE / 'android-home'
    for folder in (cache, home):
        folder.mkdir(exist_ok=True, parents=True, mode=0o700)
    folders = {project: '/app', cache: '/gradle', home: '/home/reader', **({signing: '/signing'} if signing else {})}
    variables = {'HOME': '/home/reader', 'ANDROID_USER_HOME': '/home/reader/.android', 'GRADLE_USER_HOME': '/gradle',
                 **({'PARLIAMO_SIGNING_DIR': '/signing'} if signing else {})}
    subprocess.run(['docker', 'run', '--rm', '--user', f'{os.getuid()}:{os.getgid()}', '-w', '/app',
                    *(part for source, target in folders.items() for part in ('-v', f'{source}:{target}')),
                    *(part for name, value in variables.items() for part in ('-e', f'{name}={value}')),
                    image, *command, '-Duser.home=/home/reader'], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--personal', action='store_true')
    parser.add_argument('--image')
    args = parser.parse_args()
    target, signing = (PERSONAL_APK, None) if args.personal else (PUBLIC_APK, signing_key())
    with tempfile.TemporaryDirectory(dir=PRIVATE) as folder:
        project = Path(folder) / 'mobile'
        shutil.copytree(ROOT / 'mobile', project, ignore=shutil.ignore_patterns('.gradle', 'build', 'assets', 'local.properties'))
        assets = project / 'app/src/main/assets/reader'
        shutil.copytree(ROOT / 'web/reader', assets, ignore=BROWSER_ONLY)
        shutil.copy(ROOT / 'resources/library.json', assets)
        gradle(project, signing, args.image)
        built = project / 'app/build/outputs/apk/release/app-release.apk'
        with zipfile.ZipFile(built) as apk:
            names = {name.removeprefix('assets/reader/') for name in apk.namelist() if name.startswith('assets/')}
        if names != {str(p.relative_to(assets)) for p in assets.rglob('*') if p.is_file()}:
            raise SystemExit(f'Unexpected files in the app: {sorted(names)}')
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_suffix('.part')
        shutil.copyfile(built, part)
        part.replace(target)
    print(target, f'{target.stat().st_size / 1e3:.0f} kB')


if __name__ == '__main__':
    main()
