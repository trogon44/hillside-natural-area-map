#!/usr/bin/env python3
"""Pick the main drainages (1 for the Motorcycle Hill parcel, ~6 elsewhere) from D8 flow, trace the main stem upstream
inside the park and continue it downstream through the surrounding area. Adds 'drainages' to build/vectors.pkl."""
import pickle
import numpy as np, rasterio, geopandas as gpd
import shapely
from scipy.ndimage import distance_transform_edt, gaussian_filter1d
from shapely.geometry import LineString, Point
from common import *

dem = Dem(); tr = dem.tr; park = park_geom(); dc = cfg["drainages"]
def rd(n):
    with rasterio.open(BUILD / n) as ds: return ds.read(1)
acc = rd("flowacc.tif").astype(float); inside = rd("park_mask.tif").astype(bool); fdir = np.load(BUILD / "fdir.npy")
H, W = acc.shape
dirs = {64: (-1, 0), 128: (-1, 1), 1: (0, 1), 2: (1, 1), 4: (1, 0), 8: (1, -1), 16: (0, -1), 32: (-1, -1)}
code_of = {v: k for k, v in dirs.items()}
dist_park = distance_transform_edt(~inside) * tr.a
def nxt(r, c):
    d = dirs.get(int(fdir[r, c]));  return None if d is None or not (0 <= r + d[0] < H and 0 <= c + d[1] < W) else (r + d[0], c + d[1])
xy = lambda r, c: (tr.c + (c + .5) * tr.a, tr.f + (r + .5) * tr.e)

# accumulation of IN-PARK area only (process cells in ascending full-acc order: always upstream before downstream)
acc_full = acc; acc = inside.astype(float)
flat = np.argsort(acc_full.ravel(), kind="stable"); flat = flat[inside.ravel()[flat]]
fr, fc = np.divmod(flat, W)
for r_, c_ in zip(fr, fc):
    d = dirs.get(int(fdir[r_, c_]))
    if d is not None and 0 <= r_ + d[0] < H and 0 <= c_ + d[1] < W: acc[r_ + d[0], c_ + d[1]] += acc[r_, c_]
print("max in-park catchment (ha):", round(acc.max() / 1e4, 1))

# outlets: in-park channel cells whose downstream neighbour is outside the park
dr = np.zeros((H, W), int); dcc = np.zeros((H, W), int); valid = np.zeros((H, W), bool)
for code, (a, b) in dirs.items(): m = fdir == code; dr[m] = a; dcc[m] = b; valid |= m
R, C = np.indices((H, W)); nr = np.clip(R + dr, 0, H - 1); nc = np.clip(C + dcc, 0, W - 1)
out = inside & valid & (acc >= dc["outlet_min_acc_m2"]) & ~inside[nr, nc]
rr, cc = np.nonzero(out); order = np.argsort(-acc[rr, cc]); rr, cc = rr[order], cc[order]
parts = list(park.geoms) if park.geom_type == "MultiPolygon" else [park]
_T = pickle.load(open(BUILD / "vectors.pkl", "rb"))["trails"]
mh_line = shapely.force_2d(_T[_T["name"].str.contains("Motorcycle Hill")].geometry.union_all())
mh_part = max(range(len(parts)), key=lambda i: parts[i].buffer(15).intersection(mh_line).length)
print(f"{len(parts)} park parts; Motorcycle Hill part = #{mh_part} ({parts[mh_part].area/1e4:.1f} ha)")
def part_of(r, c):
    p = Point(*xy(r, c)); return next((i for i, g in enumerate(parts) if g.buffer(3).contains(p)), None)
cands = []
for r, c in zip(rr, cc):
    pi = part_of(r, c)
    if pi is None: continue
    if all(np.hypot(*(np.array(xy(r, c)) - np.array(xy(r2, c2)))) > dc["min_separation_m"] for r2, c2, _, _ in cands):
        cands.append((r, c, pi, acc[r, c]))
mh = [x for x in cands if x[2] == mh_part][:dc["n_motorcycle_hill"] + 3]
hs_ = [x for x in cands if x[2] != mh_part][:dc["n_hillside"] + 5]
print("candidate outlets (acc m2, part):", [(int(a), p) for _, _, p, a in cands[:14]])

def upstream(r, c):
    path = [(r, c)]
    while True:
        best = None
        for (a, b), code in code_of.items():
            pass
        for code, (a, b) in dirs.items():
            nr_, nc_ = r - a, c - b                       # neighbour that would flow into (r,c) travels by (a,b)
            if 0 <= nr_ < H and 0 <= nc_ < W and fdir[nr_, nc_] == code and (best is None or acc[nr_, nc_] > acc[best]): best = (nr_, nc_)
        if best is None or acc[best] < dc["head_min_acc_m2"] or len(path) > 2000: break
        r, c = best; path.append(best)
    return path[::-1]
def downstream(r, c):
    path = []
    for _ in range(1500):
        n = nxt(r, c)
        if n is None or dist_park[n] > dc["downstream_max_m"]: break
        r, c = n; path.append(n)
    return path
rows = []
used = set(); k = 0; cnt = {"motorcycle_hill": 0, "hillside": 0}; lim = {"motorcycle_hill": dc["n_motorcycle_hill"], "hillside": dc["n_hillside"]}
for (r, c, pi, a) in mh + hs_:
    area = "motorcycle_hill" if pi == mh_part else "hillside"
    if cnt[area] >= lim[area]: continue
    cells = upstream(r, c) + downstream(r, c); st = set(cells)
    if len(st & used) > 0.4 * len(st): print("skip overlapping outlet", int(a)); continue
    used |= st; k += 1; cnt[area] += 1
    pts = np.array([xy(*p) for p in cells])
    if len(pts) < 10: print("skip short", k); continue
    sm = np.c_[gaussian_filter1d(pts[:, 0], dc["smooth_sigma"], mode="nearest"), gaussian_filter1d(pts[:, 1], dc["smooth_sigma"], mode="nearest")]
    sm[0], sm[-1] = pts[0], pts[-1]
    g2 = LineString(sm); x, y = densify_xy(g2, 2.0)
    rows.append(dict(drain_id=f"d{k:02d}", area="motorcycle_hill" if pi == mh_part else "hillside", outlet_acc_m2=float(a),
                     in_park_m=float(g2.intersection(park).length), geometry=LineString(np.c_[x, y, dem.sample(x, y) + 0.3])))

# ---- extra streams (config drainages.extra_channels): seeded on lidar flow lines, traced with the FULL catchment
def upstream_full(r, c, head_min):
    path = [(r, c)]
    while len(path) < 2000:
        best = None
        for code, (a, b) in dirs.items():
            nr_, nc_ = r - a, c - b
            if 0 <= nr_ < H and 0 <= nc_ < W and fdir[nr_, nc_] == code and (best is None or acc_full[nr_, nc_] > acc_full[best]): best = (nr_, nc_)
        if best is None or acc_full[best] < head_min or dist_park[best] > dc["extra_upstream_max_m"]: break
        r, c = best; path.append(best)
    return path[::-1]
def downstream_lim(r, c, lim):
    path = []
    for _ in range(1500):
        n = nxt(r, c)
        if n is None or dist_park[n] > lim: break
        r, c = n; path.append(n)
    return path
_ch = pickle.load(open(BUILD / "vectors.pkl", "rb"))["channels"]
for name, cid in (dc.get("extra_channels") or {}).items():
    g = _ch[_ch.chan_id == cid].geometry.iloc[0]; m = g.interpolate(.5, normalized=True)
    r0, c0 = int((m.y - tr.f) / tr.e), int((m.x - tr.c) / tr.a)
    win = [(r0 + i, c0 + j) for i in range(-3, 4) for j in range(-3, 4) if 0 <= r0 + i < H and 0 <= c0 + j < W]
    r0, c0 = max(win, key=lambda p: acc_full[p])                                  # snap to the strongest nearby cell = the channel
    cells = upstream_full(r0, c0, dc["extra_head_min_acc_m2"]) + downstream_lim(r0, c0, dc["extra_downstream_max_m"])
    pts = np.array([xy(*p) for p in cells])
    sm = np.c_[gaussian_filter1d(pts[:, 0], dc["smooth_sigma"], mode="nearest"), gaussian_filter1d(pts[:, 1], dc["smooth_sigma"], mode="nearest")]
    sm[0], sm[-1] = pts[0], pts[-1]; g2 = LineString(sm); x, y = densify_xy(g2, 2.0); k += 1
    rows.append(dict(drain_id=f"d{k:02d}", area=name, outlet_acc_m2=float(acc_full[r0, c0]), in_park_m=float(g2.intersection(park).length),
                     geometry=LineString(np.c_[x, y, dem.sample(x, y) + 0.3])))
    print("extra stream", name, cid, "length m", round(g2.length), "in park", round(g2.intersection(park).length), "start", [round(v) for v in pts[0]], "end", [round(v) for v in pts[-1]])
D = gpd.GeoDataFrame(rows, crs=CRS)
print(D.drop(columns="geometry").round(0).to_string())
V = pickle.load(open(BUILD / "vectors.pkl", "rb")); V["drainages"] = D; pickle.dump(V, open(BUILD / "vectors.pkl", "wb"))

import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
with rasterio.open(BUILD / "hillshade.tif") as ds: ext = (ds.bounds.left, ds.bounds.right, ds.bounds.bottom, ds.bounds.top); hs = ds.read(1)
fig, ax = plt.subplots(figsize=(10, 11)); ax.imshow(hs, extent=ext, cmap="gray")
for ring in (park.boundary.geoms if park.boundary.geom_type == "MultiLineString" else [park.boundary]): ax.plot(*ring.xy, "c--", lw=1)
for _, r in D.iterrows():
    cx = np.array(r.geometry.coords); ax.plot(cx[:, 0], cx[:, 1], lw=2.5); ax.text(cx[0, 0], cx[0, 1], r.drain_id, color="yellow", fontsize=9)
ax.set_xlim(park.bounds[0] - 90, park.bounds[2] + 90); ax.set_ylim(park.bounds[1] - 90, park.bounds[3] + 90)
fig.savefig(BUILD / "drainages_check.png", dpi=60, bbox_inches="tight")
