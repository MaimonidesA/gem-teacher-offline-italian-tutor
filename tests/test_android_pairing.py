"""Verify that the Android reader accepts exactly the teacher's local pairing data."""
import base64
import ipaddress
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from teacher import config, network, reader


@unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'Android pairing check needs a JDK')
class AndroidPairingTest(unittest.TestCase):
    def test_public_ca_code_and_link_boundaries(self):
        source = config.ROOT / 'mobile/app/src/main/java/org/parliamo/reader'
        with tempfile.TemporaryDirectory() as folder, patch.object(config, 'DATA', Path(folder)):
            network.prepare_tls([ipaddress.ip_interface('192.168.10.24/24')])
            public = reader.pairing()
            origin = 'https://192.168.10.24:19443'

            def link(host=origin, ca=public['ca']):
                return 'parliamo://pair?' + urlencode(dict(host=host, ca=ca))

            leaf = ssl.PEM_cert_to_DER_cert((Path(folder) / 'tls/server.crt').read_text())
            invalid = [link(host) for host in ('https://127.0.0.1', 'https://8.8.8.8', 'https://example.com',
                           'https://192.168.10.24@host', 'https://10.0.0.256', 'https://10.0.0.3:0',
                           'http://10.0.0.1', origin + '/other', origin + '?query', origin + '#fragment')]
            invalid.extend([link(ca=base64.urlsafe_b64encode(leaf).decode().rstrip('=')),
                            link(ca='Z' * 9000), link(ca='broken'), link() + '&host=x',
                            link().replace('pair?', 'other?'), link() + 'AA'])
            check = Path(folder) / 'PairingCheck.java'
            check.write_text("""
package org.parliamo.reader;
public class PairingCheck {
    public static void main(String[] args) {
        Pairing p = Pairing.parse(args[0]);
        if (p == null || !p.origin.equals(args[1]) || !p.code.equals(args[2]))
            throw new AssertionError("Reader and desktop setup codes differ");
        for (int i = 3; i < args.length; i++)
            if (Pairing.parse(args[i]) != null) throw new AssertionError("Accepted invalid link " + i);
    }
}
""")
            subprocess.run(['javac', '-d', folder, source / 'Pairing.java',
                            source / 'TeacherConnection.java', check], check=True)
            subprocess.run(['java', '-cp', folder, 'org.parliamo.reader.PairingCheck',
                            link(), origin, public['code'], *invalid], check=True)
