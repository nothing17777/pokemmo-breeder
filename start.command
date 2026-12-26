#!/bin/sh
# Double-click to open the app. Close this window to stop it.
cd "$(dirname "$0")" && exec python3 -m app.server
