"""The start scripts of Linux and Windows, with a Docker that only takes notes.

On Linux the Windows script can be tried too: PWSH=/path/to/pwsh python3 -m unittest discover -s tests -p test_start.py
"""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt" or "PWSH" in os.environ
DOCKER = f"""#!{sys.executable}
import json, os, sys
words, facts = sys.argv[1:], json.loads(os.environ["FACTS"])
with open(os.environ["NOTES"], "a") as notes:
    notes.write(json.dumps([words, os.environ.get("PARLIAMO_PHONE_HOST"), os.environ.get("PARLIAMO_DEFAULT_MODEL_CPUS"),
                            os.environ.get("PARLIAMO_DEFAULT_APP_CPUS")]) + "\\n")
if words[0] == "info":
    print(words[-1].replace("{{{{.OSType}}}}", "linux").replace("{{{{.NCPU}}}}", facts.get("cpus", "8")))
elif words[:2] == ["compose", "version"]:
    print(facts.get("version", "2.32.4"))
elif "port" in words:
    print("127.0.0.1:19876")
sys.exit(any(fault in (words[0], words[-1]) for fault in facts.get("faults", ())) * 8)
"""
OPTIONS = {"--gpu": "-Gpu", "--cpu": "-Cpu", "--phone-host": "-PhoneHost", "--computer-only": "-ComputerOnly", "--no-browser": "-NoBrowser",
           "--phone": "-PhoneSetup", "--update": "-Update", "--stop": "-Action Stop"}
WRAPPERS = {"--phone": "start_phone.cmd", "--update": "update_windows.cmd", "--stop": "stop_windows.cmd"}
# The addresses of a computer: (kind, address, usable).
CARDS = """function Get-NetAdapter([switch]$Physical) {
    if (-not $Physical) { throw 'Virtual networks must stay out.' }
    $Cards = ConvertFrom-Json $env:CARDS       # Windows PowerShell gives the whole list at once
    foreach ($Card in $Cards) { [pscustomobject]@{InterfaceIndex = $Card.id; InterfaceType = $Card.type; Status = 'Up'} }
}
function Get-NetIPAddress($AddressFamily, $AddressState) {
    $Cards = ConvertFrom-Json $env:CARDS       # Windows PowerShell gives the whole list at once
    foreach ($Card in $Cards) { [pscustomobject]@{InterfaceIndex = $Card.id; IPAddress = $Card.ip; SkipAsSource = $Card.second} }
    [pscustomobject]@{InterfaceIndex = 99; IPAddress = '172.17.0.1'; SkipAsSource = $false}
}
function Get-OwnAddress {"""


class Start(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home, self.tools = Path(folder.name) / "a folder & 'more'", Path(folder.name) / "tools"
        (self.home / "scripts").mkdir(parents=True)
        self.tools.mkdir()
        for name in [*ROOT.glob("*.sh"), *ROOT.glob("*.cmd")]:
            shutil.copy(name, self.home)
        script = (ROOT / "scripts/portable.ps1").read_text(encoding="ascii")       # Windows PowerShell misreads anything else
        (self.home / "scripts/portable.ps1").write_text(script.replace("function Get-OwnAddress {", CARDS))
        self.tool("docker", DOCKER)
        self.tool("xdg-open", '#!/bin/sh\necho "$1" > opened\n')
        self.notes = Path(folder.name) / "notes"

    def tool(self, name, text):
        if os.name == "nt":
            (self.tools / f"{name}.py").write_text(text)
            (self.tools / f"{name}.cmd").write_text(f'@"{sys.executable}" "%~dp0{name}.py" %*\n')
        else:
            (self.tools / name).write_text(text)
            (self.tools / name).chmod(0o755)

    def start(self, *options, cards=(), **facts):
        """Run the script with the options of Linux. Returns its outcome and the calls that Docker received."""
        self.notes.write_text("")
        if not WINDOWS:
            rows = "\n".join(f"{i}: {'wlan' if kind == 71 else 'enp'}{i} inet {ip}/24 scope global {'secondary ' * second}x"
                             for i, (kind, ip, second) in enumerate(cards))
            self.tool("ip", f"#!/bin/sh\necho '1: docker0 inet 172.17.0.1/16 scope global docker0\n{rows}'\n")
        words = [word for option in options for word in OPTIONS.get(option, option).split()] if WINDOWS else list(options)
        if os.name == "nt":
            wrapper = next((name for option, name in WRAPPERS.items() if option in options), "start_windows.cmd")
            if wrapper != "start_windows.cmd":
                del words[:len(OPTIONS[options[0]].split())]
            command = [os.environ["COMSPEC"], "/d", "/c", wrapper, "-NoBrowser", *words]
        elif WINDOWS:
            command = [os.environ["PWSH"], "-NoProfile", "-File", "scripts/portable.ps1", "-NoBrowser", *words]
        else:
            command = ["bash", {"--phone": "./start_phone.sh", "--stop": "./stop_portable.sh"}.get(options[0] if options else "", "./start_portable.sh"),
                       *words[bool(options) and options[0] in ("--phone", "--stop"):]]
        run = subprocess.run(command, cwd=self.home, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, env={
            **os.environ, "PATH": f"{self.tools}{os.pathsep}{os.environ['PATH']}", "NOTES": str(self.notes), "FACTS": json.dumps(facts),
            "CARDS": json.dumps([{"id": i, "type": kind, "ip": ip, "second": bool(second)} for i, (kind, ip, second) in enumerate(cards)])})
        calls = [json.loads(line) for line in self.notes.read_text().splitlines()]
        run.steps = [" ".join(call[0][call[0].index("compose.yaml") + 1:]) for call in calls if "compose.yaml" in call[0]]
        run.last = calls[-1] if calls else None
        run.text = run.stdout + run.stderr
        return run

    def works(self, *options, **facts):
        run = self.start(*options, **facts)
        self.assertEqual(run.returncode, 0, run.text)
        return run

    def refuses(self, *options, **facts):
        run = self.start(*options, **facts)
        self.assertNotEqual(run.returncode, 0, run.text)
        self.assertNotIn("Ready", run.text)
        self.assertFalse([step for step in run.steps if step.endswith(" app")], run.steps)
        return run

    def saved(self, name):
        file = self.home / name
        return file.read_text().strip() if file.exists() else None

    def kinds(self, run):
        return [step.split()[-1] if "up" in step or "run" in step else step.split()[0] for step in run.steps]

    def test_first_start_downloads_and_later_starts_do_not(self):
        run = self.works(faults=["image", "check"])
        self.assertEqual(self.kinds(run), ["build", "ollama", "check", "setup", "app", "port"])
        self.assertIn("Ready: http://127.0.0.1:19876", run.text)
        self.assertEqual(self.kinds(self.works()), ["ollama", "check", "app", "port"])

    def test_update_builds_again_and_keeps_everything(self):
        run = self.works("--update")
        self.assertEqual(self.kinds(run), ["build", "ollama", "setup", "app", "port"])
        self.assertFalse([step for step in run.steps if "down" in step or "volume" in step])

    def test_graphics_card_is_remembered(self):
        for options, used in ((["--gpu"], True), ([], True), (["--cpu"], False), ([], False)):
            self.assertEqual("--file compose.gpu.yaml" in self.works(*options).steps[0], used)

    def test_phones_are_remembered_until_told_otherwise(self):
        (self.home / ".env").write_text("PARLIAMO_PORT=19876\n")
        run = self.works("--phone-host", "192.168.1.20", "--gpu")
        self.assertIn("http://192.168.1.20:19876/phone.html", run.text)
        for option in ("--update", "--stop"):
            run = self.works(option)
            self.assertTrue(all("compose.gpu.yaml --file compose.phone.yaml" in step for step in run.steps), run.steps)
            self.assertEqual(run.last[1], "192.168.1.20")
        run = self.works("--computer-only", version="2.23.0")
        self.assertIsNone(self.saved(".portable-phone"))
        self.assertNotIn("phone", " ".join(run.steps))
        self.assertEqual(self.saved(".env"), "PARLIAMO_PORT=19876")

    def test_address_is_found_on_wifi_then_on_cable(self):
        cable, wifi = (6, "10.2.0.2", 0), (71, "192.168.0.5", 0)
        for cards, address in (((cable, (71, "192.168.0.9", 1), wifi), "192.168.0.5"), ((cable, (71, "169.254.1.1", 0)), "10.2.0.2")):
            self.works("--phone", cards=cards)
            self.assertEqual(self.saved(".portable-phone"), address)
            if not WINDOWS:
                self.assertEqual(self.saved("opened"), "http://127.0.0.1:19876/phone.html")
        for cards in ((), ((71, "203.0.113.8", 0),), (wifi, (71, "10.1.1.2", 0))):
            run = self.refuses("--phone", cards=cards)
            self.assertIn("could not be found", run.text)
            self.assertIsNone(run.last)
            self.assertEqual(self.saved(".portable-phone"), "10.2.0.2")
        self.works("--phone", "--phone-host", "10.1.1.2")
        self.assertEqual(self.saved(".portable-phone"), "10.1.1.2")

    def test_only_addresses_of_a_home_network(self):
        for address in ("10.0.0.2", "172.16.0.2", "172.31.255.2", "192.168.1.20"):
            self.assertEqual(self.works("--phone-host", address, version="2.24.4").last[1], address)
        for address in ("8.8.8.8", "127.0.0.1", "172.15.1.2", "172.32.1.2", "192.168.256.2", "192.168.1", "::1", "192.168.01.2", "192.168.1.2/24"):
            self.assertIsNone(self.refuses("--phone-host", address).last)
            self.assertEqual(self.saved(".portable-phone"), "192.168.1.20")

    def test_old_docker_cannot_let_phones_in(self):
        for version in ("2.24.3", "1.29.2"):
            self.assertIn("2.24.4", self.refuses("--phone-host", "192.168.1.20", version=version).text)
            self.assertIsNone(self.saved(".portable-phone"))

    def test_half_of_the_processor_for_the_model(self):
        for cpus, model, app in (("1", "1", "1"), ("3", "1", "2"), ("8", "4", "2"), ("24", "8", "2")):
            self.assertEqual(self.works(cpus=cpus).last[2:], [model, app])

    def test_what_went_wrong_is_said(self):
        self.assertEqual(self.kinds(self.refuses(faults=["check", "setup"])), ["ollama", "check", "setup"])
        self.assertIn("not running", self.refuses(faults=["info"]).text)


if __name__ == "__main__":
    unittest.main()
