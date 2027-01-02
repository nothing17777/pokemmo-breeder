"""Puts the newest version in place of this one, when the player presses Update now.

It comes from this project's own releases on GitHub, and is only used if it's exactly the file GitHub lists.
The list isn't touched: it lives in places.HOME. If anything goes wrong, the version that's there stays."""
import hashlib
import json
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

from .places import HOME, PACKED, ROOT, VERSION

LATEST = "https://api.github.com/repos/nothing17777/pokemmo-breeder/releases/latest"
FILES = "https://github.com/nothing17777/pokemmo-breeder/releases/download/"
DIR = HOME / "update"
BUNDLE = next((p for p in Path(sys.executable).parents if p.suffix == ".app"), None) if PACKED and sys.platform == "darwin" else None
OWN = (ROOT / "own-copy").is_file()         # made by packaging/mac/update-mine.sh. A release would take its own raid teams away
CERTS = "/etc/ssl/cert.pem"          # the Mac's own list. The packed Python looks for one that only exists where it was built
now = {"state": "idle"}             # idle, loading (done, total), ready or error
busy = threading.Lock()
QUIT = None         # how Windows closes this copy, set by desktop.py

# Waits for the app to close, swaps it and opens it again. Puts the old one back if the new one can't go in.
SWAP = """while kill -0 "$1" 2>/dev/null; do sleep 0.2; done
rm -rf "$4"
if mv "$3" "$4"; then mv "$2" "$3" || { rm -rf "$3"; mv "$4" "$3"; }; fi
open "$3"
"""


class UpdateError(ValueError):
    pass


def numbers(v):
    return [int(x) for x in v.split(".")]


def can():
    """Whether this copy can replace itself. If not, the page links to the download."""
    if not PACKED or not VERSION or OWN:
        return False
    if os.name == "nt":
        return Path(sys.executable).with_name("unins000.exe").is_file()
    return bool(BUNDLE) and "/AppTranslocation/" not in str(BUNDLE) and os.access(BUNDLE, os.W_OK) and os.access(BUNDLE.parent, os.W_OK)


def asset():
    return "PokeMMO-Breeder-Windows.exe" if os.name == "nt" else "PokeMMO-Breeder-Mac-%s.dmg" % ("Apple-chip" if platform.machine() == "arm64" else "Intel")


def fetch(url):
    import ssl          # here, because the browser version doesn't have it
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "pokemmo-breeder", "Accept": "*/*"}), timeout=30,
                                  context=ssl.create_default_context(cafile=CERTS if os.path.isfile(CERTS) else None))


def newest():
    """-> (version, address, size, sha256) of the file for this computer"""
    with fetch(LATEST) as r:
        found = json.load(r)
    v = re.fullmatch(r"v?(\d+(?:\.\d+)*)", found["tag_name"])
    a = next((a for a in found["assets"] if a["name"] == asset()), None)
    sha = re.fullmatch(r"sha256:([0-9a-f]{64})", (a or {}).get("digest") or "")
    if not v or not sha or not a["browser_download_url"].startswith(FILES):
        raise UpdateError("The new version isn't ready to download yet.")
    if numbers(v[1]) <= numbers(VERSION):
        raise UpdateError("You already have the newest version.")
    return v[1], a["browser_download_url"], a["size"], sha[1]


def download(url, size, sha, to):
    done, h = 0, hashlib.sha256()
    with fetch(url) as r, open(to, "wb") as f:
        while chunk := r.read(1 << 18):
            f.write(chunk)
            h.update(chunk)
            done += len(chunk)
            now.update(done=min(done, size), total=size)
            if done > size:
                break
    if done != size or h.hexdigest() != sha:
        to.unlink()
        raise UpdateError("The download didn't arrive in one piece. Try again.")


def run(*args):
    if subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300).returncode:
        raise UpdateError("The new version couldn't be opened.")


def unpack(image, version, app):
    """Takes the app out of the .dmg, next to the one it replaces, and checks it."""
    at, new = DIR / "image", app.with_name(".%s.new" % app.name)
    at.mkdir(exist_ok=True)
    shutil.rmtree(new, ignore_errors=True)
    run("hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", str(at), str(image))
    try:
        run("ditto", str(at / "PokeMMO Breeder.app"), str(new))
    finally:
        subprocess.run(["hdiutil", "detach", "-force", str(at)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        run("codesign", "--verify", "--deep", "--strict", str(new))
        info = plistlib.loads((new / "Contents/Info.plist").read_bytes())
        if (info["CFBundleIdentifier"], info["CFBundleShortVersionString"]) != ("app.pokemmo-breeder", version):
            raise UpdateError("The new version couldn't be opened.")
    except Exception:
        shutil.rmtree(new, ignore_errors=True)
        raise
    return new


def swap_mac(new, app, pid):
    """The window closes itself once the page says so (see Breeder.swift)."""
    return subprocess.Popen(["/bin/sh", "-c", SWAP, "swap", str(pid), str(new), str(app), str(DIR / "before.app")],
                            start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def install_windows(setup):
    """The installer closes what's left of this copy, puts the new one in and opens it."""
    import ctypes
    ctypes.windll.kernel32.SetDllDirectoryW(None)           # or the installer would look for its files in this app's folder
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI", "_MEI"))}
    return subprocess.Popen([str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/FORCECLOSEAPPLICATIONS", "/REOPEN=1"],
                            env=env, close_fds=True, creationflags=0x00000008 | 0x00000200)         # on its own, so it outlives this app


def work():
    try:
        version, url, size, sha = newest()
        shutil.rmtree(DIR, ignore_errors=True)
        DIR.mkdir(parents=True, exist_ok=True)
        file = DIR / asset()
        download(url, size, sha, file)
        if os.name == "nt":
            install_windows(file)
            now.update(state="ready")
            threading.Timer(1.5, QUIT or (lambda: os._exit(0))).start()         # the page reads "ready" first
        else:
            new = unpack(file, version, BUNDLE)
            file.unlink()
            swap_mac(new, BUNDLE, os.getppid())
            now.update(state="ready", quit=True)
    except Exception as e:
        now.clear()
        now.update(state="error", error=str(e) if isinstance(e, UpdateError) else "Couldn't get the new version. Check your internet connection and try again.")


def start():
    if not can():
        raise UpdateError("This copy can't update itself.")
    with busy:
        if now["state"] not in ("loading", "ready"):
            now.clear()
            now.update(state="loading", done=0, total=0)
            threading.Thread(target=work, daemon=True).start()
    return dict(now)
