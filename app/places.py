"""Where things live: next to the code when run from the project folder, in the
player's own user folder when it's the installed app (updates never touch it)."""
import os
import sys
from pathlib import Path

PACKED = bool(getattr(sys, "frozen", False))
ROOT = Path(sys._MEIPASS) if PACKED else Path(__file__).resolve().parent.parent
VERSION = (ROOT / "version.txt").read_text().strip() if PACKED and (ROOT / "version.txt").is_file() else ""        # written by packaging/breeder.spec


def _home():
    if os.environ.get("BREEDER_HOME"):
        return Path(os.environ["BREEDER_HOME"])
    if not PACKED:
        return ROOT / "data"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/PokeMMO Breeder"
    return Path(os.environ.get("APPDATA") or Path.home()) / "PokeMMO Breeder"


HOME = _home()
DB = HOME / "my-pokemon.db"
PICTURES = HOME / "pictures" if PACKED else ROOT / "web" / "pokemon"
HIDDEN = {"creationflags": 0x08000000} if os.name == "nt" else {}      # no black window for helpers on Windows


def worker(*args):
    """The command that runs one search helper."""
    if not PACKED:
        return [sys.executable, "-m", "app.overview", *args]
    exe = Path(sys.executable)
    return [str(exe.with_name("breeder-worker.exe") if os.name == "nt" else exe), "--search", *args]
