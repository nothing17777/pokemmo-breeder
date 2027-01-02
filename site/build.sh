#!/bin/sh
# Puts the website together: sh site/build.sh <output folder> <owner/name of the GitHub repository>
set -e
cd "$(dirname "$0")/.."
mkdir -p "$1/demo"
OUT="$(cd "$1" && pwd)"
cp site/*.jpg site/*.gif web/icon.svg web/export-howto.gif media/tour.mp4 media/version-1.0.mp4 "$OUT/"
sed "s#OWNER/REPO#$2#g" site/index.html > "$OUT/index.html"
# The demo is the app itself, with the planner running in the page.
cp -R web/lang "$OUT/demo/"
cp web/style.css web/icon.svg web/export-howto.gif web/lang.js web/raids.js web/sync.js site/demo/*.js site/demo/*.json site/demo/demo.sqlite "$OUT/demo/"
python3 - "$OUT/demo" <<'PY'
import sys, zipfile
from pathlib import Path
out = Path(sys.argv[1])

def swap(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)

js = Path("web/app.js").read_text()
js = swap(js, 'src="pokemon/${known(n).id}${shiny ? "-shiny" : ""}.png"',
          'src="https://cdn.jsdelivr.net/gh/PokeAPI/sprites@master/sprites/pokemon/versions/generation-v/black-white/${shiny ? "shiny/" : ""}${known(n).id}.png"')
(out / "app.js").write_text(swap(js, 'fetch("pokemon/colours.json")', 'fetch("colours.json")'))
page = Path("web/index.html").read_text()
page = swap(page, "<title>PokeMMO Breeder</title>", '<title>PokeMMO Breeder demo</title>\n<meta name="robots" content="noindex">')
page = swap(page, "<body>\n", '<body>\n<p style="margin:0;padding:7px 20px;max-width:none;background:var(--gold);color:var(--gold-ink);font-size:14px;text-align:center"><span data-list="demo"><b>Demo</b> with my Pokémon. Changes aren\'t saved. <a href="?mine" target="_top" style="color:inherit;font-weight:700">Use your own Pokémon</a></span><span data-list="mine" hidden><b>Your list is kept in this browser only.</b> It isn\'t uploaded. <a href="./" style="color:inherit">Back to the demo</a></span> <span id="demo-note" role="status"></span></p>\n')
(out / "index.html").write_text(swap(page, '<script src="app.js"></script>', '<script src="shim.js"></script>\n<script src="app.js"></script>'))
with zipfile.ZipFile(out / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(Path("app").glob("*.py")):
        z.write(f, f.as_posix())
    for f in ("data/reference.json", "data/raids.json"):
        z.write(f, f)
    z.write("site/demo/demo.py", "demo.py")
PY
