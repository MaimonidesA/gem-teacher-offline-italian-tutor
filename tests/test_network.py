"""Phones on the home network: the certificate that they trust, and who may come in."""
from ipaddress import ip_interface
from unittest import mock
import os
import shutil
import ssl
import subprocess
import unittest
import support
from teacher import config, network

HERE, MOVED = (ip_interface("192.168.1.20/24"),), (ip_interface("192.168.1.21/24"),)


@unittest.skipUnless(shutil.which("openssl"), "needs openssl")
class Phones(unittest.TestCase):
    def test_the_certificate_follows_the_address_and_the_authority_stays(self):
        network.prepare_tls(HERE)
        trusted, first = network.CERTIFICATE.read_bytes(), (network.FOLDER / "server.crt").read_bytes()
        network.prepare_tls(HERE)
        self.assertEqual((network.FOLDER / "server.crt").read_bytes(), first)
        network.prepare_tls(MOVED)
        self.assertEqual(network.CERTIFICATE.read_bytes(), trusted)
        about = subprocess.check_output(["openssl", "x509", "-in", network.FOLDER / "server.crt", "-noout", "-ext", "subjectAltName,extendedKeyUsage"], text=True)
        self.assertRegex(about, "192.168.1.21")
        self.assertRegex(about, "TLS Web Server Authentication")
        subprocess.run(["openssl", "verify", "-CAfile", network.CERTIFICATE, network.FOLDER / "server.crt"], check=True, capture_output=True)
        for key in ("ca.key", "server.key"):
            self.assertEqual((network.FOLDER / key).stat().st_mode & 0o77, 0)
        self.assertRegex(network.pairing()["code"], "^[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}$")
        self.assertNotIn(b"PRIVATE", network.CERTIFICATE.read_bytes())

    def test_half_a_certificate_is_not_replaced(self):
        network.prepare_tls(HERE)
        lost = (network.FOLDER / "ca.key").rename(network.FOLDER / "lost")
        self.addCleanup(lost.rename, network.FOLDER / "ca.key")
        with self.assertRaisesRegex(ValueError, "backup"):
            network.prepare_tls(HERE)

    def test_only_this_computer_and_the_home_network(self):
        allowed = lambda address: network.client_allowed(address, HERE)
        self.assertEqual([*map(allowed, ("127.0.0.1", "192.168.1.9", "192.168.2.9", "8.8.8.8"))], [True, True, False, False])
        with mock.patch.object(config, "CONTAINER", True):          # there everything comes through the bridge of Docker
            self.assertEqual([*map(allowed, ("172.18.0.1", "8.8.8.8"))], [True, False])

    def test_a_new_address_is_noticed(self):
        found, moved = iter([HERE, OSError(), MOVED]), []
        with mock.patch.object(network, "interfaces", side_effect=found), mock.patch.object(network.time, "sleep"), self.assertLogs() as log:
            with self.assertRaises((StopIteration, RuntimeError)):
                network.follow(HERE, moved.append)
        self.assertEqual((moved, len(log.output)), ([MOVED], 1))

    def test_the_choice_is_kept(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("PARLIAMO_LAN", None)
            self.assertFalse(network.enabled())
            network.save_enabled(True)
            self.assertTrue(network.enabled())
        network.save_enabled(False)


if __name__ == "__main__":
    unittest.main()
