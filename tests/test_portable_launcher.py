"""Exercise launcher lifecycle with a fake Docker executable; never touch Docker."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
FAKE_DOCKER = r'''#!/usr/bin/python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ['FAKE_DOCKER_LOG'], 'a') as log:
    log.write(json.dumps(args) + '\n')
if args[:1] == ['compose'] and args[:2] != ['compose', 'version']:
    with open(os.environ['FAKE_DOCKER_ENV_LOG'], 'a') as log:
        log.write(json.dumps({key: os.environ.get(key) for key in (
            'PARLIAMO_DEFAULT_MODEL_CPUS', 'PARLIAMO_DEFAULT_APP_CPUS',
            'PARLIAMO_MODEL_CPUS', 'PARLIAMO_APP_CPUS', 'PARLIAMO_NUM_THREADS', 'PARLIAMO_PHONE_HOST')}) + '\n')
if args[:2] == ['compose', 'version']:
    if '--short' in args:
        print(os.environ.get('FAKE_COMPOSE_VERSION', '2.32.4'))
    sys.exit(int(os.environ.get('FAKE_COMPOSE_EXIT', '0')))
if args[:1] == ['info']:
    if args[-1] == '{{.NCPU}}':
        print(os.environ.get('FAKE_CPUS', '8'))
        sys.exit(int(os.environ.get('FAKE_CPUS_EXIT', '0')))
    print(os.environ.get('FAKE_OS', 'linux'))
    sys.exit(int(os.environ.get('FAKE_DAEMON_EXIT', '0')))
if args[:2] == ['image', 'inspect']:
    sys.exit(int(os.environ.get('FAKE_IMAGE_EXIT', '0')))
if args[-2:] == ['setup', 'check']:
    sys.exit(int(os.environ.get('FAKE_CHECK_EXIT', '0')))
if args[-2:] == ['setup', 'setup']:
    print('Preparing voices and model')
    sys.exit(int(os.environ.get('FAKE_SETUP_EXIT', '0')))
if 'port' in args:
    print('127.0.0.1:19876')
'''


@unittest.skipUnless(shutil.which('bash') and Path('/usr/bin/python3').exists(), 'Bash launcher test')
class PortableLauncherTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repository with spaces & 'quote'"
        self.repo.mkdir()
        self.bin = Path(self.tmp.name) / 'fake tools'
        self.bin.mkdir()
        for name in ('start_portable.sh', 'stop_portable.sh', 'start_phone.sh'):
            shutil.copyfile(ROOT / name, self.repo / name)
        (self.bin / 'docker').write_text(FAKE_DOCKER)
        (self.bin / 'docker').chmod(0o755)
        self.log = Path(self.tmp.name) / 'docker.jsonl'
        self.env_log = Path(self.tmp.name) / 'docker-environment.jsonl'
        self.env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ['PATH'],
                        FAKE_DOCKER_LOG=str(self.log), FAKE_DOCKER_ENV_LOG=str(self.env_log))

    def run_launcher(self, *args, script='start_portable.sh', **environment):
        result = subprocess.run(['/bin/bash', str(self.repo / script), *args],
                                env=dict(self.env, **environment), cwd=self.tmp.name,
                                capture_output=True, text=True, timeout=10)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
        return result, calls

    def test_fresh_setup_builds_and_waits_before_displaying_actual_port(self):
        result, calls = self.run_launcher('--no-browser', FAKE_IMAGE_EXIT='1', FAKE_CHECK_EXIT='1')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Ready: http://127.0.0.1:19876', result.stdout)
        lifecycle = [call for call in calls if 'build' in call or 'up' in call or 'run' in call]
        self.assertEqual(len(lifecycle), 5)
        self.assertEqual(lifecycle[0][-2:], ['build', 'app'])
        self.assertEqual(lifecycle[1][-1], 'ollama')
        self.assertEqual(lifecycle[2][-2:], ['setup', 'check'])
        self.assertEqual(lifecycle[3][-2:], ['setup', 'setup'])
        self.assertEqual(lifecycle[4][-1], 'app')
        self.assertIn('--wait', lifecycle[4])
        self.assertTrue(all(call[1:5] == ['--project-name', 'gemma-teacher-portable', '--file', 'compose.yaml']
                            for call in lifecycle))

    def test_cached_launch_does_not_build_or_download(self):
        result, calls = self.run_launcher('--no-browser')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any('build' in call or call[-1] in ('setup', 'reading') for call in calls))
        self.assertFalse(any('pull' in call for call in calls))
        self.assertIn('--pull', next(call for call in calls if call[-1] == 'app'))

    def test_cpu_defaults_fit_docker_vm_and_leave_headroom(self):
        for cpus, model, app in [('1', '1', '1'), ('2', '1', '2'), ('3', '1', '2'),
                                 ('4', '2', '2'), ('6', '3', '2'), ('8', '4', '2'), ('24', '4', '2')]:
            with self.subTest(cpus=cpus):
                result, _ = self.run_launcher('--no-browser', FAKE_CPUS=cpus)
                self.assertEqual(result.returncode, 0, result.stderr)
                limits = json.loads(self.env_log.read_text().splitlines()[-1])
                self.assertEqual(limits['PARLIAMO_DEFAULT_MODEL_CPUS'], model)
                self.assertEqual(limits['PARLIAMO_DEFAULT_APP_CPUS'], app)

    def test_cpu_discovery_falls_back_without_replacing_user_limits(self):
        settings = b'PARLIAMO_MODEL_CPUS=1.5\nPARLIAMO_APP_CPUS=1\nPARLIAMO_NUM_THREADS=2\n'
        (self.repo / '.env').write_bytes(settings)
        for cpus, code in [('', '0'), ('unknown', '0'), ('0', '0'), ('-1', '0'), ('2.5', '0'), ('8', '1')]:
            with self.subTest(cpus=cpus, exit=code):
                result, _ = self.run_launcher('--no-browser', FAKE_CPUS=cpus, FAKE_CPUS_EXIT=code,
                                              PARLIAMO_MODEL_CPUS='3', PARLIAMO_APP_CPUS='1.25', PARLIAMO_NUM_THREADS='3')
                self.assertEqual(result.returncode, 0, result.stderr)
                limits = json.loads(self.env_log.read_text().splitlines()[-1])
                self.assertEqual(limits['PARLIAMO_DEFAULT_MODEL_CPUS'], '1')
                self.assertEqual(limits['PARLIAMO_DEFAULT_APP_CPUS'], '1')
                self.assertEqual(limits['PARLIAMO_MODEL_CPUS'], '3')
                self.assertEqual(limits['PARLIAMO_APP_CPUS'], '1.25')
                self.assertEqual(limits['PARLIAMO_NUM_THREADS'], '3')
                self.assertEqual((self.repo / '.env').read_bytes(), settings)

    def test_update_builds_but_retains_existing_data_and_model(self):
        result, calls = self.run_launcher('--update', '--no-browser')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(any(call[-2:] == ['build', 'app'] for call in calls))
        self.assertEqual(sum(call[-2:] == ['setup', 'reading'] for call in calls), 1)
        self.assertFalse(any(call[-2:] == ['setup', 'setup'] or 'down' in call or 'volume' in call for call in calls))

    def test_gpu_selection_is_remembered_and_can_return_to_cpu(self):
        result, calls = self.run_launcher('--gpu', '--no-browser')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.repo / '.portable-mode').read_text().strip(), 'nvidia')
        self.assertTrue(any('compose.gpu.yaml' in call for call in calls))
        self.log.unlink()
        result, calls = self.run_launcher('--no-browser')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(any('compose.gpu.yaml' in call for call in calls))
        self.log.unlink()
        result, calls = self.run_launcher('--cpu', '--no-browser')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any('compose.gpu.yaml' in call for call in calls))

    def test_stop_only_stops_this_project_and_keeps_volumes(self):
        result, calls = self.run_launcher(script='stop_portable.sh')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls[-1], ['compose', '--project-name', 'gemma-teacher-portable', '--file', 'compose.yaml', 'stop'])
        self.assertFalse(any('prune' in call or '--volumes' in call or '-v' in call for call in calls))

    def test_phone_mode_is_remembered_for_update_and_stop_and_can_be_disabled(self):
        settings = b'PARLIAMO_PORT=19876\nPARLIAMO_MODEL_CPUS=2\n'
        (self.repo / '.env').write_bytes(settings)
        result, calls = self.run_launcher('--phone-host', '192.168.1.20', '--gpu', '--no-browser')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('http://192.168.1.20:19876/phone.html', result.stdout)
        self.assertEqual((self.repo / '.portable-phone').read_text().strip(), '192.168.1.20')
        for args, script in [(('--update', '--no-browser'), 'start_portable.sh'), ((), 'stop_portable.sh')]:
            self.log.unlink()
            result, calls = self.run_launcher(*args, script=script)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(all('compose.phone.yaml' in call and 'compose.gpu.yaml' in call
                                for call in calls if '--project-name' in call))
            environment = json.loads(self.env_log.read_text().splitlines()[-1])
            self.assertEqual(environment['PARLIAMO_PHONE_HOST'], '192.168.1.20')
        self.log.unlink()
        result, calls = self.run_launcher('--computer-only', '--no-browser', FAKE_COMPOSE_VERSION='2.23.0')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.repo / '.portable-phone').exists())
        self.assertFalse(any('compose.phone.yaml' in call for call in calls))
        self.assertTrue(any('compose.gpu.yaml' in call for call in calls))
        self.assertIsNone(json.loads(self.env_log.read_text().splitlines()[-1])['PARLIAMO_PHONE_HOST'])
        self.assertEqual((self.repo / '.env').read_bytes(), settings)

    def test_phone_shortcut_auto_selects_wifi_opens_qr_and_rechecks_after_address_change(self):
        ip = self.bin / 'ip'
        ip.write_text('#!/bin/sh\nprintf "%s\\n" "$FAKE_ADDRESSES"\n')
        ip.chmod(0o755)
        browser = self.bin / 'xdg-open'
        browser.write_text('#!/bin/sh\nprintf "%s\\n" "$1" > opened-url\n')
        browser.chmod(0o755)
        settings = self.repo / '.portable-phone'
        settings.write_text('192.168.9.9\n')
        other = ('1: docker0 inet 172.17.0.1/16 scope global docker0\n'
                 '2: tun0 inet 10.1.0.2/24 scope global tun0\n'
                 '3: enp0s3 inet 10.2.0.2/24 scope global dynamic enp0s3\n'
                 '4: wlan0 inet 192.168.0.99/24 scope global secondary wlan0\n')
        for extra, expected in [('5: wlp2s0 inet 192.168.0.5/24 scope global dynamic wlp2s0', '192.168.0.5'),
                                ('', '10.2.0.2')]:
            result, calls = self.run_launcher(script='start_phone.sh', FAKE_ADDRESSES=other + extra)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((self.repo / 'opened-url').read_text().strip(), 'http://127.0.0.1:19876/?phone=1')
            self.assertIn(f'http://{expected}:19876/reader/install/', result.stdout)
            self.assertEqual(settings.read_text().strip(), expected)
            self.assertTrue(any('compose.phone.yaml' in call for call in calls))
            self.assertEqual(json.loads(self.env_log.read_text().splitlines()[-1])['PARLIAMO_PHONE_HOST'], expected)

    def test_phone_shortcut_fails_closed_and_allows_a_manual_override(self):
        ip = self.bin / 'ip'
        ip.write_text('#!/bin/sh\nprintf "%s\\n" "$FAKE_ADDRESSES"\n')
        ip.chmod(0o755)
        settings = self.repo / '.portable-phone'
        settings.write_text('192.168.9.9\n')
        for rows in ('', '1: docker0 inet 172.17.0.1/16\n2: wg0 inet 10.0.0.2/24',
                     '1: wlan0 inet 203.0.113.8/24', '1: wlan0 inet 10.1.1.2/24\n2: wlan1 inet 10.2.2.2/24'):
            result, calls = self.run_launcher('--no-browser', script='start_phone.sh', FAKE_ADDRESSES=rows)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('--phone-host', result.stderr)
            self.assertEqual(calls, [])
            self.assertEqual(settings.read_text().strip(), '192.168.9.9')
        result, calls = self.run_launcher('--computer-only', '--no-browser', script='start_phone.sh')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])
        result, _ = self.run_launcher('--phone-host', '10.1.1.2', '--no-browser', script='start_phone.sh')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(settings.read_text().strip(), '10.1.1.2')
        self.assertIn('http://127.0.0.1:19876/?phone=1', result.stdout)

    def test_phone_accepts_private_ipv4_ranges(self):
        for address in ('10.0.0.2', '172.16.0.2', '172.31.255.2', '192.168.1.2'):
            with self.subTest(address=address):
                result, _ = self.run_launcher('--phone-host', address, '--no-browser', FAKE_COMPOSE_VERSION='2.24.4')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((self.repo / '.portable-phone').read_text().strip(), address)

    def test_phone_rejects_invalid_addresses_before_docker_or_saved_changes(self):
        phone = self.repo / '.portable-phone'
        phone.write_text('192.168.1.20\n')
        for address in ('', '8.8.8.8', '127.0.0.1', '172.15.1.2', '172.32.1.2', '169.254.1.2',
                        '192.169.1.2', '192.168.256.2', '192.168.1', '::1', '192.168.01.2',
                        '192.168.1.2/24', '192.168.1.2\n10.0.0.1'):
            with self.subTest(address=address):
                self.log.unlink(missing_ok=True)
                result, calls = self.run_launcher('--phone-host', address, '--gpu', '--no-browser')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('private IPv4 address', result.stderr)
                self.assertEqual(calls, [])
                self.assertEqual(phone.read_text(), '192.168.1.20\n')
                self.assertFalse((self.repo / '.portable-mode').exists())
        for args in [('--phone-host',), ('--phone-host', '192.168.1.20', '--computer-only')]:
            result, calls = self.run_launcher(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(calls, [])
        phone.write_text('8.8.8.8\n')
        result, calls = self.run_launcher('--no-browser')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])
        result, _ = self.run_launcher('--computer-only', '--no-browser')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(phone.exists())

    def test_old_compose_only_blocks_phone_mode_without_saving_it(self):
        for version in ('2.24.3', '2.23.9', '1.29.2', '', 'unknown'):
            with self.subTest(version=version):
                self.log.unlink(missing_ok=True)
                result, calls = self.run_launcher('--phone-host', '192.168.1.20', '--no-browser', FAKE_COMPOSE_VERSION=version)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('2.24.4', result.stderr)
                self.assertFalse((self.repo / '.portable-phone').exists())
                self.assertFalse(any('up' in call or 'build' in call or 'run' in call for call in calls))
        result, _ = self.run_launcher('--no-browser', FAKE_COMPOSE_VERSION='2.23.0')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_failed_setup_does_not_start_app_or_claim_ready(self):
        result, calls = self.run_launcher('--no-browser', FAKE_CHECK_EXIT='1', FAKE_SETUP_EXIT='8')
        self.assertEqual(result.returncode, 8)
        self.assertNotIn('Ready:', result.stdout)
        self.assertFalse(any('up' in call and call[-1] == 'app' for call in calls))
        self.assertIn('bash stop_portable.sh', result.stderr)

    def test_daemon_and_windows_container_errors_explain_next_step(self):
        result, _ = self.run_launcher('--no-browser', FAKE_DAEMON_EXIT='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Start Docker', result.stderr)
        result, _ = self.run_launcher('--no-browser', FAKE_OS='windows')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Switch Docker to Linux containers', result.stderr)

    def test_missing_docker_gives_install_link(self):
        (self.bin / 'docker').unlink()
        os.symlink(shutil.which('dirname'), self.bin / 'dirname')
        result, calls = self.run_launcher('--no-browser', PATH=str(self.bin))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('https://docs.docker.com/engine/install/', result.stderr)
        self.assertEqual(calls, [])


if __name__ == '__main__':
    unittest.main()
