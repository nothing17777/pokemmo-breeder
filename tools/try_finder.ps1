# Windows only: puts a stand-in PokeMMO in an unusual folder and checks that the app finds it and its export.
$ErrorActionPreference = "Stop"
$there = "C:\Odd place\my games\PokeMMO"
New-Item -ItemType Directory -Force "$there\dump\resources", "$there\roms" | Out-Null
Set-Content "$there\dump\resources\dump.zip" "x"
powershell -NoProfile -Command "Add-Type -TypeDefinition 'class P { static void Main() { System.Threading.Thread.Sleep(120000); } }' -OutputAssembly '$there\PokeMMO.exe' -OutputType ConsoleApplication"
$link = (New-Object -ComObject WScript.Shell).CreateShortcut("$env:USERPROFILE\Desktop\PokeMMO.lnk")
$link.TargetPath = "$there\PokeMMO.exe"; $link.Save()
$game = Start-Process "$there\PokeMMO.exe" -PassThru
Start-Sleep 2
@'
import os, sys, time
sys.path.insert(0, os.getcwd())
from pathlib import Path
from app import export, game
there = Path(r"C:\Odd place\my games\PokeMMO")
same = lambda a, b: a and os.path.normcase(str(a)) == os.path.normcase(str(b))
assert any(same(game.above(p), there) for p in game.running()), "not seen running"
print("seen running")
assert any(same(game.above(p), there) for p in game.shortcuts()), "shortcut not read"
print("shortcut read")
t = time.monotonic(); found = list(game.look(game.roots())); print("looked for %.1f s" % (time.monotonic() - t), found)
assert any(same(d, there) for d in found), "folder not found by looking"
assert same(export.ready()[0], there / "dump/resources/dump.zip"), export.ready()
assert export.show()
print("export found, folder opened")
'@ | python -
$bad = $LASTEXITCODE
Stop-Process $game.Id -Force -ErrorAction SilentlyContinue
exit $bad
