#!/usr/bin/env python3
"""Put the teacher in the applications menu and, on GNOME, in the dock. --uninstall takes it out again; what was learned stays."""
from pathlib import Path
import argparse
import ast
import os
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent.parent
SHARE = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
NAME = "gem-teacher.desktop"
SHORTCUT, ICON = SHARE / "applications" / NAME, SHARE / "icons/hicolor/scalable/apps/gem-teacher.svg"
DOCK = "org.gnome.shell", "favorite-apps"


def quoted(path):
    """A path as the word of a command in a shortcut, where some signs have a meaning of their own."""
    for sign in '\\"`$':
        path = str(path).replace(sign, "\\" + sign)
    return '"' + path.replace("\\", "\\\\").replace("%", "%%") + '"'


def pin(wanted):
    """Add the teacher to the end of the dock, or take it out. Everything else there stays as it is."""
    if not shutil.which("gsettings"):
        return
    before = ast.literal_eval(subprocess.check_output(["gsettings", "get", *DOCK], text=True).strip().removeprefix("@as "))
    after = [app for app in before if app != NAME] + [NAME] * wanted
    if (NAME in before) != wanted:
        subprocess.run(["gsettings", "set", *DOCK, repr(after)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uninstall", action="store_true")
    parser.add_argument("--no-pin", action="store_true", help="leave the dock alone")
    args = parser.parse_args()
    if args.uninstall:
        SHORTCUT.unlink(missing_ok=True)
        ICON.unlink(missing_ok=True)
        pin(False)
        print("The teacher is out of the menu and the dock. Everything you learned is still there.")
    else:
        for file in (SHORTCUT, ICON):
            file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "web/reader/icon.svg", ICON)
        SHORTCUT.write_text(f"""[Desktop Entry]
Type=Application
Name=Parliamo
GenericName=Language teacher
GenericName[fr]=Professeur de langues
GenericName[it]=Insegnante di lingue
Comment=Learn a language by talking with a teacher on your own computer
Comment[fr]=Apprendre une langue en parlant avec un professeur sur son ordinateur
Comment[it]=Imparare una lingua parlando con un’insegnante sul proprio computer
Exec={quoted(ROOT / "open_teacher.sh")}
Icon=gem-teacher
Categories=Education;Languages;
Keywords=Gem;Teacher;Gemma;Italian;French;English;
StartupWMClass=gem-teacher
Actions=Stop;

[Desktop Action Stop]
Name=Stop the teacher
Name[fr]=Arrêter le professeur
Name[it]=Ferma l’insegnante
Exec={quoted(ROOT / "stop_teacher.sh")}
""")
        if not args.no_pin:
            pin(True)
        print(f"The teacher is in the applications menu: {SHORTCUT}")
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(SHORTCUT.parent)], check=False)


if __name__ == "__main__":
    main()
