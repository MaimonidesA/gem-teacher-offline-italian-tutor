"""Phones on the home network: who may come in, the certificate of this computer and the link with the app."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import base64
import ipaddress
import json
import logging
import os
import re
import ssl
import subprocess
import tempfile
import time
from . import config

FOLDER = config.DATA / "tls"
CERTIFICATE = FOLDER / "phone-ca.crt"
HOME = [ipaddress.ip_network(network) for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
VIRTUAL = ("docker", "veth", "br-", "virbr", "tun", "tap", "wg", "tailscale", "zt")
CA = """basicConstraints=critical,CA:TRUE,pathlen:0
keyUsage=critical,keyCertSign,cRLSign"""
SERVER = """basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName="""


def enabled():
    """Whether phones are welcome: a choice kept from one start to the next."""
    if "PARLIAMO_LAN" in os.environ:
        return os.environ["PARLIAMO_LAN"] == "1"
    try:
        return json.loads((config.DATA / "network.json").read_text())["lan"] is True
    except (OSError, ValueError, KeyError):
        return False


def save_enabled(value):
    config.DATA.mkdir(parents=True, exist_ok=True)
    (config.DATA / "network.json").write_text(json.dumps({"lan": bool(value)}))


# ----- addresses --------------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def local_name():
    """The name of this computer on the network ("studio.local"), or nothing where that service is missing."""
    try:
        answer = subprocess.check_output(["busctl", "--system", "call", "org.freedesktop.Avahi", "/", "org.freedesktop.Avahi.Server", "GetHostNameFqdn"],
                                         stderr=subprocess.DEVNULL, timeout=2, text=True)
        name = json.loads(answer.split(" ", 1)[1]).lower()
        return name if re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.local", name) else ""
    except (OSError, ValueError, IndexError, AttributeError, subprocess.SubprocessError):
        return ""


def at_home(ip):
    return any(ip in network for network in HOME)


def interfaces():
    """Our own Wi-Fi and Ethernet addresses, without private tunnels and virtual networks."""
    rows = json.loads(subprocess.check_output(["ip", "-j", "-4", "address", "show", "up"], timeout=3))
    found = [ipaddress.ip_interface(f"{address['local']}/{address['prefixlen']}") for row in rows
             if not {"LOOPBACK", "POINTOPOINT"} & set(row["flags"]) and not row["ifname"].startswith(VIRTUAL) for address in row["addr_info"]]
    return tuple(sorted(address for address in found if at_home(address.ip)))


def host_interface():
    """In a container the address of the computer is not visible: the start script tells us."""
    ip = ipaddress.ip_address(config.PHONE_HOST)
    if not at_home(ip):
        raise ValueError("PARLIAMO_PHONE_HOST must be the address of this computer on the home network.")
    return (ipaddress.ip_interface(ip),)


def follow(current, moved):
    """Notice a Wi-Fi that comes up later, or that gives this computer another address."""
    while True:
        time.sleep(5)
        try:
            found = interfaces()
            if found != current:
                moved(found)
                current = found
        except (OSError, ValueError, subprocess.SubprocessError):
            logging.exception("The network has changed and could not be followed. Trying again.")


def client_allowed(address, networks):
    """This computer and its home network. In a container everything arrives through the private bridge of Docker."""
    ip = ipaddress.ip_address(address)
    return ip.is_loopback or any(ip in interface.network for interface in networks) or config.CONTAINER and at_home(ip)


# ----- the certificate --------------------------------------------------------------------------------

def openssl(*args):
    return subprocess.check_output(["openssl", *map(str, args)], stderr=subprocess.PIPE, timeout=30)


def current(names):
    """Whether the certificate is for these names and still good for a day."""
    try:
        if json.loads((FOLDER / "addresses.json").read_text()) == names:
            openssl("x509", "-checkend", 86400, "-noout", "-in", FOLDER / "server.crt")
            return (FOLDER / "server.key").is_file()
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return False


def prepare_tls(networks, context=None):
    """The secure side of the server. The authority is made once, as phones trust it; the certificate follows our addresses."""
    FOLDER.mkdir(mode=0o700, exist_ok=True)
    authority, names = FOLDER / "ca.key", sorted({"127.0.0.1", *(str(interface.ip) for interface in networks)}) + [*filter(None, [local_name()])]
    if CERTIFICATE.exists() != authority.exists():
        raise ValueError(f"Half of the certificate is missing in {FOLDER}. Restore that folder from a backup.")
    with tempfile.TemporaryDirectory(dir=FOLDER) as temporary:
        draft = Path(temporary)
        if not CERTIFICATE.exists():
            openssl("req", "-x509", "-newkey", "rsa:3072", "-nodes", "-sha256", "-days", 3650, "-subj", "/CN=Gem Teacher Local CA",
                    *(word for line in CA.splitlines() for word in ("-addext", line)), "-keyout", draft / "ca.key", "-out", draft / "ca.crt")
            (draft / "ca.key").replace(authority)
            (draft / "ca.crt").replace(CERTIFICATE)
        if not current(names):
            openssl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-sha256", "-subj", "/CN=Gem Teacher", "-keyout", draft / "server.key", "-out", draft / "request")
            (draft / "extensions").write_text(SERVER + ",".join(["DNS:localhost", *(("IP:" if name[-1].isdigit() else "DNS:") + name for name in names)]))
            openssl("x509", "-req", "-in", draft / "request", "-CA", CERTIFICATE, "-CAkey", authority, "-set_serial", "0x" + os.urandom(16).hex(),
                    "-days", 365, "-sha256", "-extfile", draft / "extensions", "-out", draft / "server.crt")
            (draft / "server.key").replace(FOLDER / "server.key")
            (draft / "server.crt").replace(FOLDER / "server.crt")
            (FOLDER / "addresses.json").write_text(json.dumps(names))
    if not context:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(FOLDER / "server.crt", FOLDER / "server.key")       # new connections get it, open ones go on
    return context


# ----- the app ----------------------------------------------------------------------------------------

def installer():
    """The app for phones: the one built for this computer if there is one, otherwise the public one."""
    personal = config.DATA / "reader/Parliamo-Reader-private.apk"
    return personal if personal.is_file() else config.ROOT / "resources/reader/Parliamo-Reader.apk"


def pairing():
    """The public certificate for the app, and a short code of it to compare on both screens."""
    der = ssl.PEM_cert_to_DER_cert(CERTIFICATE.read_text("ascii"))
    code = sha256(der).hexdigest()[:12].upper()
    return {"ca": base64.urlsafe_b64encode(der).decode().rstrip("="), "code": "-".join(code[i:i + 4] for i in (0, 4, 8))}
