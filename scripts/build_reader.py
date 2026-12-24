#!/usr/bin/env python3
"""Package a local, standalone Android reader without including any learner data."""
import argparse
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from teacher import config, network, reader


def release_signing(folder):
    """Keep the signing identity across public releases, outside source and build output."""
    key, password = folder / 'release.p12', folder / 'password'
    if key.is_file() and password.is_file():
        return folder.resolve()
    if folder.exists():
        raise RuntimeError(f'Restore the incomplete Android signing directory at {folder}')
    with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
        stage = Path(temp)
        pw = stage / password.name
        pw.write_text(secrets.token_hex(32), encoding='ascii')
        pw.chmod(0o600)
        subprocess.run(['keytool', '-genkeypair', '-keystore', str(stage / key.name), '-storetype', 'PKCS12',
                        '-storepass:file', str(pw), '-keyalg', 'RSA', '-keysize', '3072', '-validity', '12000',
                        '-alias', 'parliamo', '-dname', 'CN=Parliamo Reader'], check=True)
        (stage / key.name).chmod(0o600)
        stage.rename(folder)
    return folder.resolve()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--personal', action='store_true', help='Connect the reader to this computer over Wi-Fi')
    parser.add_argument('--image', help='Use a local Docker builder with Gradle 8.9, JDK 17 and Android SDK 35')
    parser.add_argument('--offline', action='store_true', help='Use a populated Gradle cache')
    args = parser.parse_args()
    base = config.DATA / 'reader'
    base.mkdir(parents=True, exist_ok=True)
    target = (base / reader.PERSONAL_APK if args.personal
              else ROOT / 'resources/reader/Parliamo-Reader.apk')
    target.parent.mkdir(parents=True, exist_ok=True)
    signing = None if args.personal else release_signing(base / 'public-signing')
    env = os.environ.copy()
    env.pop('PARLIAMO_SIGNING_DIR', None)
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        project = Path(tmp) / 'mobile'
        shutil.copytree(ROOT / 'mobile', project, ignore=shutil.ignore_patterns(
            '.gradle', 'build', 'assets', 'local.properties', '*.apk', '*.keystore', '*.jks'))
        assets = project / 'app/src/main/assets/reader'
        interfaces = network.interfaces() if args.personal else []
        host = str(interfaces[0].ip) if interfaces else network.local_name() if args.personal else ''
        books = reader.export_assets(assets, personal=args.personal,
                                     teacher_url=f'https://{host}:{config.PHONE_PORT}' if host else '')
        for path in (ROOT / 'web/reader').iterdir():
            if path.suffix in ('.html', '.js', '.css', '.webmanifest', '.svg') and path.stem not in ('sw', 'install'):
                shutil.copyfile(path, assets / path.name)
        gradle = ['gradle', '--no-daemon', '--max-workers=2', ':app:assembleRelease']
        if args.offline:
            gradle.append('--offline')
        if args.image:
            cache = Path(os.environ.get('PARLIAMO_ANDROID_CACHE', ROOT / 'artifacts/android-gradle')).resolve()
            home = base / 'android-home'
            for folder in (cache, home):
                folder.mkdir(exist_ok=True, parents=True, mode=0o700)
            command = ['docker', 'run', '--rm', '--user', f'{os.getuid()}:{os.getgid()}',
                       '-v', f'{project}:/app', '-v', f'{cache}:/gradle', '-v', f'{home}:/home/reader',
                       '-w', '/app', '-e', 'HOME=/home/reader', '-e', 'ANDROID_USER_HOME=/home/reader/.android',
                       '-e', 'GRADLE_USER_HOME=/gradle']
            if signing:
                command.extend(['-v', f'{signing}:/signing:ro', '-e', 'PARLIAMO_SIGNING_DIR=/signing'])
            if args.offline:
                command.extend(['--network', 'none'])
            command.extend([args.image, *gradle, '-Duser.home=/home/reader'])
        else:
            command = gradle
            if signing:
                env['PARLIAMO_SIGNING_DIR'] = str(signing)
        subprocess.run(command, cwd=project, check=True, env=env)
        apk = project / 'app/build/outputs/apk/release/app-release.apk'
        with zipfile.ZipFile(apk) as archive:
            files = set(archive.namelist())
            for key in ('index.html', 'reader.js', 'data/catalog.json', 'library.js'):
                if 'assets/reader/' + key not in files:
                    raise RuntimeError(f'Missing APK asset {key}')
            if any(f.endswith(('.mp3', '.wav', '.key', '.sqlite3')) or
                   (f.startswith('assets/reader/') and f.endswith('.json') and
                    f != 'assets/reader/data/catalog.json') for f in files):
                raise RuntimeError('Unexpected media or data in installer')
            if not args.personal and (books['books'] or books['teacher'] or 'assets/reader/teacher-ca.crt' in files):
                raise RuntimeError('Private configuration in the public installer')
        with tempfile.TemporaryDirectory(dir=target.parent) as staged:
            ready = Path(staged) / target.name
            shutil.copyfile(apk, ready)
            ready.replace(target)
        print(f"{len(books['books'])} catalog entries · {target}")


if __name__ == '__main__':
    main()
