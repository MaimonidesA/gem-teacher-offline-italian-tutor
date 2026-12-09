"""The portable bridge must not weaken native Host/Origin checks."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from teacher import config, network
from teacher.server import Handler
from teacher.server import allowed_hosts, refresh_phone


class PortableNetworkTest(unittest.TestCase):
    def test_phone_address_and_ports_are_explicit_and_private(self):
        with patch.object(config, "PHONE_HOST", "192.168.1.23"), \
                patch.object(config, "PUBLIC_PORT", 18765), patch.object(config, "PHONE_PORT", 19443), \
                patch.object(network, "local_name", return_value=""):
            interfaces = network.container_phone_interfaces()
            plain = SimpleNamespace(server_port=8765, local_interfaces=(), container=True, scheme="http")
            secure = SimpleNamespace(server_port=9443, local_interfaces=(), container=True, scheme="https")
            refresh_phone(plain, secure, interfaces)
            self.assertEqual(plain.phone["urls"], ["https://192.168.1.23:19443"])
            self.assertEqual(plain.phone["setup_urls"], ["http://192.168.1.23:18765/phone.html"])
            self.assertTrue(plain.phone["portable"])
            self.assertIn("192.168.1.23:19443", allowed_hosts(secure))
            self.assertNotIn("192.168.1.23:18765", allowed_hosts(secure))
            self.assertIn("192.168.1.23:18765", allowed_hosts(plain))
            self.assertNotIn("192.168.1.23:19443", allowed_hosts(plain))
        for invalid in ("", "8.8.8.8", "127.0.0.1", "::1", "example.com", "192.168.1.3:19443"):
            with self.subTest(address=invalid), patch.object(config, "PHONE_HOST", invalid):
                with self.assertRaises(ValueError):
                    network.container_phone_interfaces()

    def request(self, address="172.20.0.1", host="localhost:18765", origin=None,
                container=True, cross_site=False):
        headers = {"Host": host}
        if origin:
            headers["Origin"] = origin
        if cross_site:
            headers["Sec-Fetch-Site"] = "cross-site"
        request = SimpleNamespace(
            server=SimpleNamespace(server_port=8765, local_interfaces=(),
                                   scheme="http", container=container),
            client_address=(address, 12345), headers=headers, command="POST")
        with patch.object(config, "PUBLIC_PORT", 18765):
            return Handler.safe_request(request)

    def test_loopback_publish_accepts_bridge_with_exact_host_and_origin(self):
        for address in ("172.20.0.1", "192.168.65.1", "127.0.0.1"):
            self.assertTrue(self.request(address=address, origin="http://localhost:18765"))
        self.assertTrue(self.request(host="127.0.0.1:18765", origin="http://127.0.0.1:18765"))
        self.assertTrue(self.request(address="127.0.0.1", host="127.0.0.1:8765"))

    def test_public_clients_wrong_hosts_and_cross_site_writes_stay_blocked(self):
        self.assertFalse(self.request(address="8.8.8.8"))
        self.assertFalse(self.request(host="evil.example:18765"))
        self.assertFalse(self.request(host="192.168.1.50:18765"))
        self.assertFalse(self.request(host="localhost:18766"))
        self.assertFalse(self.request(origin="https://evil.example"))
        self.assertFalse(self.request(origin="http://localhost:8765"))
        self.assertFalse(self.request(cross_site=True))

    def test_native_install_does_not_trust_docker_bridge_or_port(self):
        self.assertFalse(network.client_allowed("172.20.0.1", []))
        self.assertFalse(self.request(container=False))
        self.assertFalse(self.request(container=False, address="127.0.0.1"))
        self.assertTrue(self.request(container=False, address="127.0.0.1", host="localhost:8765"))


if __name__ == "__main__":
    unittest.main()
