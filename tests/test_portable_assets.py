import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import ssl
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("install_speech_assets", ROOT / "scripts/install_speech_assets.py")
assets = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assets)
with patch.dict(sys.modules, {"install_speech_assets": assets}):
    spec = importlib.util.spec_from_file_location("container_entrypoint", ROOT / "scripts/container_entrypoint.py")
    entrypoint = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entrypoint)


class PortableAssetTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.runtime = self.root / "runtime"
        self.payload = b"A small fixture standing in for an independently downloaded voice."
        self.item = {"path": "voices/it.onnx", "url": "https://huggingface.co/example/resolve/abc/model.onnx",
                     "sha256": hashlib.sha256(self.payload).hexdigest(), "size": len(self.payload)}
        self.manifest = self.root / "manifest.json"
        self.manifest.write_text(json.dumps({"files": [self.item]}))

    def install(self, payload=None):
        return assets.install(self.runtime, manifest_path=self.manifest,
                              opener=lambda *args, **kwargs: io.BytesIO(self.payload if payload is None else payload))

    def test_verified_install_is_reusable_offline_and_fast_check_does_not_hash(self):
        self.install()
        target = self.runtime / self.item["path"]
        self.assertEqual(target.read_bytes(), self.payload)
        before = target.stat().st_mtime_ns
        with patch.object(assets, "checksum", side_effect=AssertionError("Startup must not hash model files")):
            self.assertTrue(assets.ready(self.runtime, manifest_path=self.manifest))
        assets.install(self.runtime, manifest_path=self.manifest,
                       opener=lambda *a, **k: self.fail("Valid assets must never be downloaded again"))
        self.assertEqual(target.stat().st_mtime_ns, before)
        self.assertTrue(assets.ready(self.runtime, manifest_path=self.manifest, full=True))

    def test_corruption_requires_repair_and_success_replaces_it(self):
        self.install()
        target = self.runtime / self.item["path"]
        target.write_bytes(b"corrupt")
        self.assertFalse(assets.ready(self.runtime, manifest_path=self.manifest))
        self.install()
        self.assertTrue(assets.ready(self.runtime, manifest_path=self.manifest, full=True))

    def test_failed_download_keeps_existing_file_and_cleans_temporary_files(self):
        target = self.runtime / self.item["path"]
        target.parent.mkdir(parents=True)
        target.write_bytes(b"previous file")
        with patch.object(assets.time, "sleep"), self.assertRaisesRegex(ValueError, "Checksum mismatch"):
            self.install(b"x" * len(self.payload))
        self.assertEqual(target.read_bytes(), b"previous file")
        self.assertEqual(list(target.parent.glob(".download-*")), [])
        self.assertFalse((self.runtime / assets.RECEIPT).exists())

    def test_upgraded_manifest_invalidates_old_receipt(self):
        self.install()
        self.manifest.write_text(json.dumps({"files": [self.item], "revision": 2}))
        self.assertFalse(assets.ready(self.runtime, manifest_path=self.manifest))

    def test_french_upgrade_keeps_previous_receipt_and_checks_offline(self):
        self.check_voice_upgrade("SIWIS", "fr-siwis", "--french", assets.install_french)

    def test_english_upgrade_keeps_previous_receipt_and_checks_offline(self):
        self.check_voice_upgrade("CORI", "en-cori", "--english", assets.install_english)

    def check_voice_upgrade(self, bundle, stem, flag, upgrade):
        self.install()
        receipt = self.runtime / assets.RECEIPT
        before = receipt.read_bytes()
        targets = [item["path"] for item in getattr(assets, bundle)]
        self.assertEqual(targets, [f"voices/{stem}-MODEL_CARD", f"voices/{stem}.onnx.json",
                                   f"voices/{stem}.onnx"])
        fixtures = [{**self.item, "path": target} for target in targets]
        argv = ["install_speech_assets.py", "--runtime", str(self.runtime), flag]
        with patch.object(assets, bundle, fixtures), patch.object(sys, "argv", argv):
            upgrade(self.runtime, opener=lambda *a, **k: io.BytesIO(self.payload))
            self.assertEqual(receipt.read_bytes(), before)
            self.assertTrue(assets.ready(self.runtime, manifest_path=self.manifest))
            with patch.object(assets, "download", side_effect=AssertionError("Must work offline")):
                assets.main()  # A repeat install reuses the verified files.
                argv.append("--check")
                with self.assertRaises(SystemExit) as result:
                    assets.main()
                self.assertEqual(result.exception.code, 0)
                (self.runtime / f"voices/{stem}.onnx").write_bytes(b"x" * len(self.payload))
                with self.assertRaises(SystemExit) as result:
                    assets.main()
                self.assertEqual(result.exception.code, 1)

    def test_failed_optional_upgrade_keeps_portable_setup_usable(self):
        self.install()
        manifest = assets.manifest(self.manifest)
        with patch.object(assets, "manifest", return_value=manifest), \
                patch.object(assets, "download", side_effect=OSError("offline")) as download:
            assets.install(self.runtime)
            self.assertEqual([call.args[0] for call in download.call_args_list], [assets.SIWIS[0], assets.CORI[0]])
            self.assertTrue(assets.ready(self.runtime, full=True))
            self.assertEqual(list((self.runtime / "voices").iterdir()), [self.runtime / self.item["path"]])

    def test_targeted_install_reports_failure_without_publishing_partial_files(self):
        for bundle, upgrade in (("SIWIS", assets.install_french), ("CORI", assets.install_english)):
            with self.subTest(bundle=bundle):
                fixtures = [{**self.item, "path": item["path"]} for item in getattr(assets, bundle)]
                fixtures[-1]["sha256"] = "0" * 64
                with patch.object(assets, bundle, fixtures), patch.object(assets.time, "sleep"), \
                        self.assertRaisesRegex(ValueError, "Checksum mismatch"):
                    upgrade(self.runtime, opener=lambda *a, **k: io.BytesIO(self.payload))
                self.assertEqual(list((self.runtime / "voices").iterdir()), [])

    def test_cori_install_succeeds_after_failed_siwis_and_keeps_jenny(self):
        original = {**self.item, "path": "voices/en.onnx"}
        self.manifest.write_text(json.dumps({"files": [original]}))
        self.install()
        jenny = self.runtime / original["path"]
        before = jenny.stat().st_mtime_ns
        fixtures = [{**self.item, "path": item["path"]} for item in assets.CORI]
        with patch.object(assets, "manifest", return_value=assets.manifest(self.manifest)), \
                patch.object(assets, "install_french", side_effect=OSError("offline")), \
                patch.object(assets, "CORI", fixtures):
            assets.install(self.runtime, opener=lambda *a, **k: io.BytesIO(self.payload))
            self.assertTrue(assets.ready(self.runtime, full=True))
            self.assertTrue(all(assets.valid(self.runtime / item["path"], item) for item in fixtures))
            self.assertEqual(jenny.stat().st_mtime_ns, before)

    def test_asset_destinations_cannot_escape_runtime(self):
        for path in ("../outside", "/tmp/outside"):
            with self.subTest(path=path):
                self.manifest.write_text(json.dumps({"files": [{**self.item, "path": path}]}))
                with self.assertRaisesRegex(ValueError, "destination"):
                    self.install()

    def test_repository_manifest_has_all_required_voices_and_whisper_with_pinned_sources(self):
        files, _ = assets.manifest()
        self.assertEqual(len(files), 14)
        paths = {item["path"] for item in files}
        for voice in ("it", "fr", "en", "it-serena"):
            self.assertTrue({f"voices/{voice}.onnx", f"voices/{voice}.onnx.json", f"voices/{voice}-MODEL_CARD.md"} <= paths)
        self.assertIn("whisper/ggml-small.bin", paths)
        for item in [*files, *assets.SIWIS, *assets.CORI]:
            self.assertRegex(item["url"], r"/resolve/[a-f0-9]{40}/")
            self.assertRegex(item["sha256"], r"^[a-f0-9]{64}$")


class PortableReadingTests(unittest.TestCase):
    def test_setup_installs_the_edition_and_italian_narrator_before_finishing(self):
        with patch.object(sys, 'argv', ['container_entrypoint.py', 'setup']), \
                patch.object(entrypoint, 'model_ready'), patch.object(entrypoint, 'link_whisper'), \
                patch.object(entrypoint, 'install', return_value=[]) as install, \
                patch('scripts.install_hpmor.install') as books, \
                patch('teacher.reader_english.install') as english_books, \
                patch('teacher.reader_english.fetch_episode', side_effect=AssertionError('Unexpected podcast download')), \
                patch('scripts.install_story_narrator.install_nicola') as narrator, \
                patch.object(entrypoint, 'pull_model') as pull:
            entrypoint.main()
            install.assert_called_once_with(entrypoint.RUNTIME)
            books.assert_called_once_with()
            english_books.assert_called_once_with()
            narrator.assert_called_once_with(entrypoint.RUNTIME / 'voices/nicola')
            pull.assert_called_once_with()

    def test_update_repairs_books_and_voices_independently_without_replacing_the_model(self):
        with patch.object(sys, 'argv', ['container_entrypoint.py', 'reading']), \
                patch.object(entrypoint, 'pull_model', side_effect=AssertionError('Model already installed')), \
                patch.object(entrypoint, 'install', side_effect=AssertionError('Base assets already installed')), \
                patch.object(assets, 'install_english') as english, \
                patch.object(assets, 'install_french', side_effect=OSError('offline')), \
                patch('scripts.install_hpmor.install', side_effect=ValueError('Existing file differs')), \
                patch('teacher.reader_english.install') as english_books, \
                patch('scripts.install_story_narrator.install_nicola') as narrator, \
                patch('sys.stdout', new_callable=io.StringIO) as log:
            entrypoint.main()
            english.assert_called_once()
            english_books.assert_called_once_with()
            narrator.assert_called_once_with(entrypoint.RUNTIME / 'voices/nicola')
            self.assertIn('Existing file differs', log.getvalue())
            self.assertIn('update_windows.cmd', log.getvalue())
            self.assertNotIn('are ready for offline use', log.getvalue())

    def test_missing_english_edition_does_not_skip_other_reading_assets(self):
        with patch('scripts.install_hpmor.install') as italian, \
                patch('teacher.reader_english.install', side_effect=OSError('offline')), \
                patch('scripts.install_story_narrator.install_nicola') as narrator:
            self.assertEqual(entrypoint.install_reading(), ['HPMOR (6 English volumes)'])
            italian.assert_called_once_with()
            narrator.assert_called_once_with(entrypoint.RUNTIME / 'voices/nicola')

    def test_regular_startup_check_never_downloads_books_or_voices(self):
        with patch.object(sys, 'argv', ['container_entrypoint.py', 'check']), \
                patch.object(entrypoint, 'speech_ready', return_value=True), \
                patch.object(entrypoint, 'model_ready', return_value=True), \
                patch.object(entrypoint, 'install', side_effect=AssertionError('Unexpected setup')), \
                patch.object(entrypoint, 'install_upgrades', side_effect=AssertionError('Unexpected voices')), \
                patch.object(entrypoint, 'install_reading', side_effect=AssertionError('Unexpected books')):
            entrypoint.main()


class PortableModelTests(unittest.TestCase):
    def test_portable_serve_exports_the_model_name_used_by_ollama_inventory(self):
        for configured, expected in (("gemma4", "gemma4:latest"), ("gemma4:e2b", "gemma4:e2b"),
                                     ("registry.example:5000/library/gemma4", "registry.example:5000/library/gemma4:latest")):
            with self.subTest(model=configured), patch.object(entrypoint, "MODEL", configured), \
                    patch.dict(os.environ, {"PARLIAMO_MODEL": configured}), \
                    patch.object(sys, "argv", ["container_entrypoint.py", "serve"]), \
                    patch.object(entrypoint, "speech_ready", return_value=True), \
                    patch.object(entrypoint.os, "chdir"), patch.object(entrypoint.os, "execv") as execute:
                entrypoint.main()
                execute.assert_called_once_with(sys.executable, [sys.executable, "-m", "teacher"])
                self.assertEqual(os.environ["PARLIAMO_MODEL"], expected)

    def test_installed_local_model_check_accepts_default_tag_but_rejects_remote_inventory(self):
        with patch.object(entrypoint, "MODEL", "gemma4"), patch.object(entrypoint, "query") as query:
            query.return_value = {"models": [{"name": "gemma4:latest"}]}
            self.assertTrue(entrypoint.model_ready())
            query.return_value = {"models": [{"name": "gemma4:latest", "remote_host": "example.invalid"}]}
            self.assertFalse(entrypoint.model_ready())
            self.assertEqual(query.call_args.args, ("/api/tags",))

    def test_invalid_or_cloud_models_are_rejected_before_network(self):
        for name in ("gemma4:31b-cloud", "https://example.invalid/model", "", "model with spaces"):
            with self.subTest(name=name), patch.object(entrypoint, "MODEL", name), patch.object(entrypoint, "query") as query:
                with self.assertRaisesRegex(ValueError, "local Ollama"):
                    entrypoint.model_ready()
                query.assert_not_called()

    def test_model_pull_skips_download_when_already_installed(self):
        with patch.object(entrypoint, "model_ready", return_value=True), patch.object(entrypoint.OPENER, "open") as opener:
            entrypoint.pull_model()
            opener.assert_not_called()

    def test_pull_uses_same_canonical_name_as_the_running_teacher(self):
        with patch.object(entrypoint, "MODEL", "gemma4"), \
                patch.object(entrypoint, "model_ready", side_effect=[False, True]), \
                patch.object(entrypoint.OPENER, "open", return_value=io.BytesIO(b'{"status":"success"}\n')) as opener:
            entrypoint.pull_model()
            self.assertEqual(json.loads(opener.call_args.args[0].data), {"model": "gemma4:latest", "stream": True})


class PortableHealthTests(unittest.TestCase):
    def app_response(self):
        return io.BytesIO(json.dumps({"online": True, "voices": {"it": True, "fr": True, "en": True},
                                     "whisper": True}).encode())

    def test_computer_only_health_never_opens_tls_or_reads_private_ca(self):
        with patch.dict(os.environ, {"PARLIAMO_LAN": "0"}), \
                patch.object(entrypoint.OPENER, "open", return_value=self.app_response()), \
                patch.object(entrypoint.ssl, "create_default_context") as tls:
            entrypoint.health()
            tls.assert_not_called()

    def test_phone_health_uses_persistent_ca_and_checks_https_listener(self):
        with patch.dict(os.environ, {"PARLIAMO_LAN": "1", "PARLIAMO_DATA": "/test/private-data"}), \
                patch.object(entrypoint.OPENER, "open", return_value=self.app_response()), \
                patch.object(entrypoint.ssl, "create_default_context") as tls, \
                patch.object(entrypoint.urllib.request, "build_opener") as make_opener:
            make_opener.return_value.open.return_value = io.BytesIO(b'{"enabled": true}')
            entrypoint.health()
            tls.assert_called_once_with(cafile="/test/private-data/tls/phone-ca.crt")
            handler = make_opener.call_args.args[1]
            self.assertIs(handler._context, tls.return_value)
            make_opener.return_value.open.assert_called_once_with("https://127.0.0.1:9443/api/network", timeout=8)

    def test_phone_health_does_not_ignore_certificate_errors(self):
        with patch.dict(os.environ, {"PARLIAMO_LAN": "1"}), \
                patch.object(entrypoint.OPENER, "open", return_value=self.app_response()), \
                patch.object(entrypoint.ssl, "create_default_context", side_effect=ssl.SSLError("Untrusted certificate")), \
                self.assertRaises(ssl.SSLError):
            entrypoint.health()


if __name__ == "__main__":
    unittest.main()
