# PyInstaller recipe: python -m PyInstaller packaging/breeder.spec
import os, sys
from pathlib import Path

root, win = Path(SPECPATH).parent, os.name == "nt"
# Named one by one, so nobody's own list or the game's pictures can slip in.
data = [(str(root / "web" / f), "web") for f in ("index.html", "app.js", "raids.js", "sync.js", "lang.js", "style.css", "icon.svg", "export-howto.gif")]
data += [(str(f), "web/lang") for f in sorted((root / "web" / "lang").glob("*.js"))]
data += [(str(root / "data" / f), "data") for f in ("reference.json", "raids.json")]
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
