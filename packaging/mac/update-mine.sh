#!/bin/sh
# Puts the project as it is now into the app in /Applications on this Mac. Nothing is published.
# Usage: packaging/mac/update-mine.sh build     tests and builds it in build/mine, without touching the installed app
#        packaging/mac/update-mine.sh install   waits until the app is closed, backs up the app and the list, swaps it in and opens it
# The Python with PyInstaller is build/venv, or PYTHON.
set -eu
cd "$(dirname "$0")/../.."
ROOT="$PWD"; MINE="$ROOT/build/mine"; NEW="$MINE/dist/PokeMMO Breeder.app"; APP="/Applications/PokeMMO Breeder.app"
LIST="$HOME/Library/Application Support/PokeMMO Breeder/my-pokemon.db"
case "${1:-}" in
build)
    rm -rf "$MINE"; mkdir -p "$MINE/logs"
    rsync -a --exclude .git --exclude .claude --exclude /build --exclude /dist --exclude /data/source --exclude "*.db*" --exclude __pycache__ ./ "$MINE/"
    cd "$MINE"
    PYTHON="${PYTHON:-$ROOT/build/venv/bin/python}"; export PYTHON
    for t in tests/test_*.py; do
        n="$(basename "$t" .py)"
        ( "$PYTHON" -m unittest "tests.$n" > "logs/$n" 2>&1 || touch "logs/$n.failed"; echo "$n: $(grep '^Ran' "logs/$n" || true) $(tail -1 "logs/$n")" ) &
    done
    ( packaging/mac/build.sh 2.0 > logs/build 2>&1 || touch logs/build.failed ) &       # at the same time as the tests
    wait
    if ls logs | grep -q failed; then tail -n 20 logs/build; echo "Not ready to install:" logs/*.failed; exit 1; fi
    touch ready; echo "All tests passed and the app is built." ;;
install)
    [ -e "$MINE/ready" ] || { echo "Run \"$0 build\" first."; exit 1; }
    codesign --verify --deep --strict "$NEW"
    while pgrep -f "^$APP/Contents/" > /dev/null; do sleep 1; done
    OLD="$ROOT/dist/before-$(date +%Y-%m-%d-%H%M%S)"; mkdir -p "$OLD"
    if [ -f "$LIST" ]; then sqlite3 "$LIST" ".backup '$OLD/my-pokemon.db'"; fi
    ditto "$NEW" "$APP.new"
    codesign --verify --deep --strict "$APP.new"
    if [ -d "$APP" ]; then mv "$APP" "$OLD/"; fi
    mv "$APP.new" "$APP"
    open "$APP"
    echo "Installed. The one before is in $OLD" ;;
*) sed -n '2,5p' "$0"; exit 2 ;;
esac
