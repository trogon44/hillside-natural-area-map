#!/usr/bin/env python3
"""Hidden-line test via depth buffer. Trails/channels: split into visible/hidden runs (hidden kept, flagged).
Contours: hidden portions dropped. Access points: visibility flag only."""
import pickle
import numpy as np, geopandas as gpd
from scipy.ndimage import median_filter, binary_closing
from shapely.geometry import LineString
from common import *

from occ import vis_flags
V = pickle.load(open(BUILD / "projected.pkl", "rb"))

def split_runs(geom, f):
    xy = np.array(geom.coords); runs = []; i = 0
    while i < len(f):
        j = i
        while j + 1 < len(f) and f[j + 1] == f[i]: j += 1
        if j > i or len(f) == 1: runs.append((bool(f[i]), LineString(xy[i:min(j + 2, len(f))])))
        i = j + 1
    return runs

out = {"north_dir": V["north_dir"]}
for name in ("trails", "drainages", "contours", "boundary", "roads"):
    rows = []
    for _, r in V[name].iterrows():
        f = vis_flags(np.array(r.geometry.coords), r.depth)
        if name == "roads": f = binary_closing(np.pad(f, 12, constant_values=True), np.ones(13, bool))[12:-12] | f   # bridge short occlusion gaps
        for vis, g in split_runs(r.geometry, f):
            if g.length < 1e-6 or (name in ("contours", "boundary", "roads") and not vis): continue
            rows.append(dict(r.drop(["geometry", "depth"])) | dict(visible=vis, geometry=g))
    out[name] = gpd.GeoDataFrame(rows, geometry="geometry")
A = V["access"].copy()
A["visible"] = [bool(vis_flags(np.array([[g.x, g.y]]), np.array([d]))[0]) for g, d in zip(A.geometry, A.depth.map(lambda a: a[0]))]
out["access"] = A
pickle.dump(out, open(BUILD / "occluded.pkl", "wb"))

T = out["trails"]; T = T.assign(L=T.length)
tab = T.groupby(["trail_id", "name"]).apply(lambda g: pd.Series(dict(len_m=g.L.sum(), hidden_pct=100 * g.L[~g.visible].sum() / g.L.sum())), include_groups=False) if False else None
import pandas as pd
rows = []
for (tid, nm), g in T.groupby(["trail_id", "name"]):
    rows.append((tid, nm or "(connector)", g.L.sum(), 100 * g.L[~g.visible].sum() / g.L.sum()))
print("trail   name                         screen_len  hidden%"); [print(f"{a}  {b:28s} {c:8.0f}  {d:5.0f}") for a, b, c, d in sorted(rows, key=lambda r: -r[3])]
print("access points hidden:", int((~A.visible).sum()), "of", len(A))
