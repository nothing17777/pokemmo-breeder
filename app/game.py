"""Find the folder PokeMMO is installed in, wherever that is.

Only folder and program names are looked at here. No file of PokeMMO's is opened.
"""
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

HOME, ENV = Path.home(), os.environ.get
USUAL = [HOME / "Library/Application Support/com.pokeemu.macos/pokemmo-client-live"] + [
    Path(ENV(k)) / p for k, p in (("PROGRAMFILES", "PokeMMO"), ("PROGRAMFILES(X86)", "PokeMMO"), ("LOCALAPPDATA", "PokeMMO"),
                                  ("LOCALAPPDATA", "Programs/PokeMMO"), ("LOCALAPPDATA", "VirtualStore/Program Files/PokeMMO"),
                                  ("LOCALAPPDATA", "VirtualStore/Program Files (x86)/PokeMMO"), ("SYSTEMDRIVE", "/PokeMMO")) if ENV(k)]
SKIP = {"windows", "$recycle.bin", "system volume information", "winsxs", "node_modules", "programdata", "perflogs", "recovery"}
AGAIN, LONGEST = 60, 3       # seconds: between two looks through the folders, and for one of them
_found, _lock, _last = [], threading.Lock(), [None]


def is_game(d):
    try:
        return (d / "PokeMMO.exe").is_file() or "pokemmo" in str(d).lower() and ((d / "roms").is_dir() or (d / "dump").is_dir())
    except OSError:
        return False


def above(path):
    """The game's folder, from any program or file inside it."""
    return next((d for d in list(Path(path).parents)[:5] if is_game(d)), None)


def running():
    """The full path of every program that's running."""
    if os.name != "nt":
        if sys.platform == "emscripten":
            return []
        try:
            return subprocess.run(["ps", "-axo", "comm="], capture_output=True, text=True, errors="replace", timeout=5).stdout.splitlines()
        except (OSError, subprocess.SubprocessError):
            return []
    import ctypes
    from ctypes import wintypes as w
    psapi, k = ctypes.WinDLL("psapi"), ctypes.WinDLL("kernel32")
    psapi.EnumProcesses.argtypes = [ctypes.POINTER(w.DWORD), w.DWORD, ctypes.POINTER(w.DWORD)]
    k.OpenProcess.restype, k.OpenProcess.argtypes = w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]
    k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    k.CloseHandle.argtypes = [w.HANDLE]
    ids, used, out = (w.DWORD * 8192)(), w.DWORD(), []
    if not psapi.EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(used)):
        return out
    for pid in ids[:used.value // ctypes.sizeof(w.DWORD)]:
        h = k.OpenProcess(0x1000, False, pid)        # may only ask for its name
        if h:
            text, size = ctypes.create_unicode_buffer(32768), w.DWORD(32768)
            if k.QueryFullProcessImageNameW(h, 0, text, ctypes.byref(size)):
                out.append(text.value)
            k.CloseHandle(h)
    return out


def installed():
    """Folders in Windows' own list of installed programs."""
    if os.name != "nt":
        return
    import winreg
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for part in ("SOFTWARE", "SOFTWARE\\WOW6432Node"):
            try:
                with winreg.OpenKey(root, part + "\\Microsoft\\Windows\\CurrentVersion\\Uninstall") as top:
                    for i in range(winreg.QueryInfoKey(top)[0]):
                        try:
                            with winreg.OpenKey(top, winreg.EnumKey(top, i)) as one:
                                if "pokemmo" in str(winreg.QueryValueEx(one, "DisplayName")[0]).lower():
                                    yield Path(str(winreg.QueryValueEx(one, "InstallLocation")[0]).strip('"'))
                        except OSError:
                            pass
            except OSError:
                pass


def target(link):
    """The program a Windows shortcut opens. The path is in there as plain text, in one of two spellings."""
    for text in (link.decode("latin-1"), link.decode("utf-16-le", "ignore"), link[1:].decode("utf-16-le", "ignore")):
        m = re.search(r'[A-Za-z]:\\[^\x00-\x1f"<>|?*:]*?PokeMMO\.exe', text, re.I)
        if m:
            return m[0]


def shortcuts():
    for d in [Path(ENV(k)) / p for k, p in (("APPDATA", "Microsoft/Windows/Start Menu/Programs"), ("PROGRAMDATA", "Microsoft/Windows/Start Menu/Programs"),
                                            ("USERPROFILE", "Desktop"), ("USERPROFILE", "OneDrive/Desktop"), ("PUBLIC", "Desktop"),
                                            ("APPDATA", "Microsoft/Internet Explorer/Quick Launch/User Pinned/TaskBar")) if ENV(k)]:
        for f in [*d.glob("*okeMMO*.lnk"), *d.glob("*/*okeMMO*.lnk")]:
            try:
                t = target(f.read_bytes()[:65536])
            except OSError:
                continue
            if t:
                yield Path(t)


def roots():
    """Where to look for a folder called PokeMMO. On a Mac, not in the folders it would ask permission for."""
    if sys.platform == "darwin":
        return [HOME / "Library/Application Support", HOME / "Applications", Path("/Applications")]
    if os.name != "nt":
        return [HOME, HOME / ".local/share", HOME / ".var/app"] if sys.platform != "emscripten" else []
    import ctypes
    drives = [Path("%s:\\" % c) for c in "CDEFGHIJKLMNOPQRSTUVWXYZ" if ctypes.windll.kernel32.GetDriveTypeW("%s:\\" % c) in (2, 3)]     # this computer's own, not network ones
    return [HOME, HOME / "Downloads", HOME / "Desktop", HOME / "Documents"] + drives


def look(tops, longest=LONGEST, deep=3):
    """Folders with PokeMMO in their name, nearest first, giving up after a few seconds."""
    end, level = time.monotonic() + longest, list(tops)
    for _ in range(deep):
        below = []
        for d in level:
            if time.monotonic() > end:
                return
            try:
                with os.scandir(d) as entries:
                    inside = [e for e in entries if e.is_dir(follow_symlinks=False) and e.name.lower() not in SKIP]
            except OSError:
                continue
            for e in inside:
                if "pokemmo" in e.name.lower() or "pokeemu" in e.name.lower():
                    yield Path(e.path)
                below.append(Path(e.path))
        level = below


def folders():
    """Every PokeMMO folder on this computer. Asking again is quick: it only looks further while it has found nothing."""
    with _lock:
        def add(d):
            if d and d not in _found and is_game(d):
                _found.append(d)
        for d in USUAL:
            add(d)
        for p in running():
            if "pokemmo" in p.lower() or os.path.basename(p).lower().startswith("java"):
                add(above(p))
        if not _found and (_last[0] is None or time.monotonic() - _last[0] > AGAIN):
            for d in installed():
                add(d)
            for p in shortcuts():
                add(above(p))
            if not _found:
                for d in look(roots()):
                    add(d)
                    for sub in ("pokemmo-client-live", "PokeMMO"):
                        add(d / sub)
            _last[0] = time.monotonic()
        return list(_found)
