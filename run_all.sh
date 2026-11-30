#!/usr/bin/env bash
# Full pipeline from a clean checkout:  ./run_all.sh
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install -q -r requirements.txt
for s in 01_fetch 01b_fetch_imagery 01c_fetch_tiger_roads 02_prep 02b_landcover 03_vectors 03b_drainages seed_callouts 04_project 05_occlude 05b_organic 05c_houses 06_export_svg; do
  echo "== $s"; .venv/bin/python $s.py
done
# PNG preview of the SVG (needs Google Chrome on macOS; skipped otherwise)
[ -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ] && ./render_svg.sh build/hillside_base.svg build/hillside_preview.png 1.5 || echo "Chrome not found; skipping PNG preview"
