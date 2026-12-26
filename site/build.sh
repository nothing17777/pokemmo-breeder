#!/bin/sh
# Puts the download page together: sh site/build.sh <output folder> <owner/name of the GitHub repository>
set -e
cd "$(dirname "$0")/.."
mkdir -p "$1"
cp site/*.jpg web/icon.svg media/*.mp4 "$1/"
sed "s#OWNER/REPO#$2#g" site/index.html > "$1/index.html"
