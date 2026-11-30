#!/usr/bin/env python3
"""Create callouts.csv with PLACEHOLDER candidates (only if the file doesn't exist; never overwrites your edits)."""
import pickle, csv
import numpy as np
from scipy.ndimage import maximum_filter
from shapely.geometry import Point
from common import *

out = ROOT / "callouts.csv"
if out.exists():
    print("callouts.csv exists; leaving it alone"); raise SystemExit
V = pickle.load(open(BUILD / "vectors.pkl", "rb")); park = park_geom(); dem = Dem()
T, C, A = V["trails"], V["channels"], V["access"]
rows = []
# drainage heads: higher end of in-park channel not touching another channel
Cp = C[C.in_park]; heads = []
for i, r in Cp.iterrows():
    co = np.array(r.geometry.coords); head = co[0] if co[0][2] > co[-1][2] else co[-1]
    others = Cp.drop(i).geometry.union_all()
    if r.geometry.length > 40 and Point(head[:2]).distance(others) > 6 and Point(head[:2]).within(park):
        heads.append((r.acc_m2, head))
for _, h in sorted(heads, key=lambda t: -t[0])[:8]:
    rows.append(("drainage_head", h[0], h[1], "PLACEHOLDER drainage head"))
# trail junctions: trail end lying on another trail
tu = [(i, r.geometry) for i, r in T.iterrows()]; js = []
for i, g in tu:
    for e in (Point(g.coords[0][:2]), Point(g.coords[-1][:2])):
        if any(j != i and e.distance(h) < 4 for j, h in tu) and not any(e.distance(p) < 25 for p in js): js.append(e)
for p in js[:8]: rows.append(("trail_junction", p.x, p.y, "PLACEHOLDER trail junction"))
# ridge / vista: OSM viewpoint + highest local maxima inside park
for _, r in A[A.kind == "viewpoint"].iterrows(): rows.append(("vista", r.geometry.x, r.geometry.y, f"PLACEHOLDER OSM viewpoint: {r['name']}"))
zc = dem.z; mx = (zc == maximum_filter(zc, size=80)); X, Y = dem.grid_xy(); rr, cc = np.nonzero(mx)
cand = sorted([(zc[r, c], X[r, c], Y[r, c]) for r, c in zip(rr, cc) if Point(X[r, c], Y[r, c]).within(park)], reverse=True)[:4]
for z, x, y in cand: rows.append(("ridge_high_point", x, y, f"PLACEHOLDER local high point {z:.0f} m"))
with open(out, "w", newline="") as f:
    w = csv.writer(f); w.writerow(["id", "name", "E", "N", "notes"])
    for i, (kind, x, y, note) in enumerate(rows, 1): w.writerow([f"c{i:02d}", f"TBD {kind} {i}", f"{x:.1f}", f"{y:.1f}", note])
print("seeded", len(rows), "placeholder callouts")
