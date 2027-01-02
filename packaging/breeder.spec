# PyInstaller recipe: python -m PyInstaller packaging/breeder.spec
import os, sys
from pathlib import Path

root, win = Path(SPECPATH).parent, os.name == "nt"
# Named one by one, so nobody's own list or the game's pictures can slip in.
data = [(str(root / "web" / f), "web") for f in ("index.html", "app.js", "raids.js", "sync.js", "lang.js", "style.css", "icon.svg", "export-howto.gif")]
data += [(str(f), "web/lang") for f in sorted((root / "web" / "lang").glob("*.js"))]
data += [(str(root / "data" / f), "data") for f in ("reference.json",)]
data += [(os.environ.get("BREEDER_RAIDS") or str(root / "data" / "raids.json"), "data")]       # update-mine.sh adds the teams in data/mine
# The version the app compares with the newest release: from build.sh, or the tag GitHub is building.
version = (os.environ.get("BREEDER_VERSION") or os.environ.get("GITHUB_REF_NAME", "")).lstrip("v")
(root / "build").mkdir(exist_ok=True)
(root / "build" / "version.txt").write_text(version if version[:1].isdigit() and version != "0.0.0" else "")
data += [(str(root / "build" / "version.txt"), ".")]
if os.environ.get("BREEDER_RAIDS"):         # this copy has teams of its own, so it never swaps itself for a release
    (root / "build" / "own-copy").write_text("")
    data += [(str(root / "build" / "own-copy"), ".")]
if win:       # the scanner: dotnet build app/windows/ocr.csproj -c Release -o build/reader
    data += [(str(f), "reader") for f in (root / "build" / "reader").iterdir() if f.suffix in (".exe", ".dll", ".config")]
extra = [] if win else [(str(root / "build" / "ocr"), ".")]
a = Analysis([str(root / "packaging" / "breeder.py")], pathex=[str(root)], datas=data, binaries=extra,
             excludes=["tkinter", "unittest", "pydoc", "test"])
pyz = PYZ(a.pure)
icon = str(root / "packaging" / "icon.ico") if win else None
exes = [EXE(pyz, a.scripts, exclude_binaries=True, name="Breeder" if win else "breeder", console=not win, icon=icon)]
if win:
    exes.append(EXE(pyz, a.scripts, exclude_binaries=True, name="breeder-worker", console=True, icon=icon))
COLLECT(*exes, a.binaries, a.datas, name="PokeMMO Breeder" if win else "engine")
