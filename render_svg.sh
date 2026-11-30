#!/usr/bin/env bash
# Render an SVG to PNG with headless Chrome:  ./render_svg.sh build/hillside_base.svg build/hillside_base.png
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
W=$(grep -o 'width="[0-9]*"' "$1" | head -1 | tr -dc 0-9); H=$(grep -o 'height="[0-9]*"' "$1" | head -1 | tr -dc 0-9)
"$CHROME" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=${3:-1} --window-size=$W,$H --screenshot="$2" "file://$(cd "$(dirname "$1")" && pwd)/$(basename "$1")" 2>/dev/null
