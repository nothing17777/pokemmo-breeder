"""What the installed app runs.

Mac: the window (packaging/mac/Breeder.swift) starts this with --window, reads
the address from the first line and closes the pipe when it quits.
Windows: this opens the window itself, with the Edge that comes with Windows.
"""
import json
import re
import os
import subprocess
import sys
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from . import pictures, places, server, sync, update
from .store import Store

PORTS = range(8427, 8437)       # the first free one; the same one each time keeps the window's settings


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"       # on Windows this would let two apps share one port


def running():
    """The address of a copy that's already open, if any."""
    for port in PORTS:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/api/hello" % port, timeout=0.5) as r:
                if json.load(r).get("app") == "pokemmo-breeder":
                    return "http://127.0.0.1:%d" % port
        except (OSError, ValueError, AttributeError):
            pass
    return None


def start(db, watch=True):
    server.App.store = Store(db, server.REF)
    server.App.drawing = threading.Thread(target=pictures.once, daemon=True)
    server.App.drawing.start()
    if watch:
        server.App.sync = sync.Sync(server.App.store, server.REF).start()
    for port in PORTS:
        try:
            web = Server(("127.0.0.1", port), server.App)
            break
        except OSError:
            continue
    else:
        raise SystemExit("No free port between %d and %d." % (PORTS[0], PORTS[-1]))
    threading.Thread(target=web.serve_forever, daemon=True).start()
    return web, "http://127.0.0.1:%d" % web.server_address[1]


def edge():
    for base in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        for exe in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
            f = Path(os.environ.get(base) or "C:/none") / exe
            if f.is_file():
                return str(f)
    return None


def windows():
    url = running()
    if not url:
        _, url = start(places.DB)
    exe = edge()
    if exe:         # its own profile folder keeps this process alive until the window is closed
        window = subprocess.Popen([exe, "--app=" + url, "--user-data-dir=" + str(places.HOME / "window"), "--window-size=1180,860",
                        "--no-first-run", "--no-default-browser-check", "--disable-background-mode"])
        update.QUIT = lambda: (window.terminate(), os._exit(0))
        window.wait()
    else:
        import ctypes
        import webbrowser
        webbrowser.open(url)
        ctypes.windll.user32.MessageBoxW(0, "Breeder is open in your browser. Press OK here when you're done, to close it.", "PokeMMO Breeder", 0)


def check():
    """Try the packed app end to end, away from anybody's real list."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) if sys.version_info >= (3, 10) else tempfile.TemporaryDirectory() as d:
        web, url = start(Path(d) / "check.db", watch=False)

        def ask(path, body=None):
            raw = None if body is None else json.dumps(body).encode()
            with urllib.request.urlopen(urllib.request.Request(url + path, raw, {"Content-Type": "application/json"}), timeout=100) as r:
                return r.read()
        page = ask("/").decode()
        assert "PokeMMO Breeder" in page
        for file in re.findall(r'(?:src|href)="([\w./-]+\.\w+)"', page):       # a file missing here gives an error
            assert ask("/" + file), file
        codes = re.findall(r'"?([\w-]+)"?: "', re.search(r"LANGS = {(.*?)}", ask("/lang.js").decode()).group(1))
        for code in codes[1:]:
            assert ask("/lang/%s.js" % code) and ask("/lang/names-%s.js" % code), code
        account = json.loads(ask("/api/account", {"name": "check"}))["accounts"][0]["id"]
        for gender, ivs in (("F", [31, 0, 0, 0, 0, 0]), ("M", [0, 31, 0, 0, 0, 0])):
            ask("/api/pokemon", {"pokemon": {"account_id": account, "species": "Garchomp", "gender": gender, "nature": "Hardy", "ivs": ivs, "moves": []}})
        plan = json.loads(ask("/api/plan", {"species": "Garchomp", "ivs": {"hp": 31, "atk": 31}}))
        assert plan["breeds"] == 1 and not plan["buys"], plan
        rows = json.loads(ask("/api/sweep", {}))["rows"]
        assert rows and rows[0]["count"] == 2, rows
        reader = "not on this system"
        if server.screenshot.READER:
            reader = "missing" if not server.screenshot.tool().exists() else "included"
        web.shutdown()
        web.server_close()
    print("OK: version %s, page, %d languages, saving, planning and search work. Reader: %s." % (places.VERSION or "not set", len(codes), reader))


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--search":
        from . import overview
        overview.search(int(sys.argv[2]))
    elif arg == "--check":
        check()
    elif arg == "--window":
        _, url = start(places.DB)
        print(url, flush=True)
        sys.stdin.read()            # ends when the window does, even if it crashes
    elif os.name == "nt":
        windows()
    else:
        raise SystemExit("Open Breeder.app instead.")
