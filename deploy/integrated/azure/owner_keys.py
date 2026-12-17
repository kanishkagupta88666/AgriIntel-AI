"""Owner helpers for local credentials. Standard library only. Nothing secret is printed.

  owner_keys.py copy viewer|manager|finance   copy one hosted key to the macOS clipboard (browser user: review)
  owner_keys.py clear                         empty the clipboard
  owner_keys.py gemini                        store a Gemini API key from hidden input. Gemini stays off until
                                              the owner also sets GEMINI_FREE_CONFIRMED=yes at the app stage
"""

import getpass
import os
import re
import subprocess
import sys
from pathlib import Path

CONFIG = Path.home() / ".config/agriintel"


def owner_only(path):
    info = path.lstat()
    if path.is_symlink() or not path.is_file() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise SystemExit(f"{path} must be an owner-only regular file (chmod 600)")


def clipboard(text):
    subprocess.run(["pbcopy"], input=text.encode(), check=True)


def copy(role):
    path = CONFIG / f"hosted-{role}"
    owner_only(path)
    clipboard(path.read_text().strip())
    print(f"The {role} key is on the clipboard. Browser user name: review (the viewer key is the sign-in password).")
    print("Clear it afterwards with:  python3 deploy/integrated/azure/owner_keys.py clear")


def gemini():
    path = CONFIG / "gemini-api-key"
    if path.exists() and input("A Gemini key file already exists. Type OVERWRITE to replace it: ") != "OVERWRITE":
        raise SystemExit("Kept the existing file.")
    key = getpass.getpass("Gemini API key (hidden): ").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,128}", key):
        raise SystemExit("That does not look like an API key. Nothing was written.")
    CONFIG.mkdir(mode=0o700, exist_ok=True)
    temp = CONFIG / f".gemini-{os.getpid()}"
    with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(key)
    os.replace(temp, path)
    print(f"Stored {path} (mode 600). Gemini remains off until GEMINI_FREE_CONFIRMED=yes is given at the app stage.")


def main(argv):
    if argv[:1] == ["copy"] and len(argv) == 2 and argv[1] in ("viewer", "manager", "finance"):
        copy(argv[1])
    elif argv == ["clear"]:
        clipboard("")
        print("Clipboard cleared.")
    elif argv == ["gemini"]:
        gemini()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
