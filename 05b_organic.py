#!/usr/bin/env python3
"""Organic relief hachures (strokes along the fall line) and prototype tree placement, projected + occlusion-tested."""
import pickle
import numpy as np, rasterio, shapely
from scipy.ndimage import map_coordinates
from common import *
from occ import vis_flags

rng = np.random.default_rng(7)
park = park_geom(); P, bearing = projector(park); dem = Dem()
V = pickle.load(open(BUILD / "vectors.pkl", "rb"))
def rd(name):
    with rasterio.open(BUILD / name) as ds: return ds.read(1)
slope = rd("slope_deg.tif"); hs = rd("hillshade.tif"); inside = rd("park_mask.tif").astype(bool); forest = rd("landcover_forest.tif").astype(bool)
keep = np.load(BUILD / "keep_dem.npy"); tr = dem.tr
gr, gc = np.gradient(dem.z)                 # per metre (1 m grid): rows go south
dE, dN = gc, -gr
def idx(x, y): return np.clip(((np.asarray(y) - tr.f) / tr.e).astype(int), 0, dem.z.shape[0] - 1), np.clip(((np.asarray(x) - tr.c) / tr.a).astype(int), 0, dem.z.shape[1] - 1)
def at(arr, x, y): r, c = idx(x, y); return arr[r, c]
def bil(arr, x, y):
    c = (x - tr.c) / tr.a - .5; r = (y - tr.f) / tr.e - .5; return map_coordinates(arr, [r, c], order=1, mode="nearest")
def jitter_grid(sp):
    E, N = dem.grid_xy(); x0, x1, y0, y1 = E.min(), E.max(), N.min(), N.max()
    gx, gy = np.meshgrid(np.arange(x0, x1, sp), np.arange(y0, y1, sp))
    return gx.ravel() + rng.uniform(-sp * .42, sp * .42, gx.size), gy.ravel() + rng.uniform(-sp * .42, sp * .42, gx.size)

cl = cfg["style"]["tree_clearance_m"]
near_trail = shapely.union_all([g.buffer(cl) for g in list(V["trails"].geometry) + list(V["drainages"].geometry) if True] if False else [shapely.force_2d(g).buffer(cl) for g in list(V["trails"].geometry) + list(V["drainages"].geometry)])

# ---- hachures: downhill strokes, denser on steep, shaded slopes
sx, sy = jitter_grid(cfg["style"]["hachure_spacing_m"] if cfg["style"]["hachures"] else 1e6)
ok = at(keep, sx, sy) & ~shapely.contains_xy(near_trail, sx, sy)
sl = at(slope, sx, sy); sh = at(hs, sx, sy)
p = np.clip((sl - 8) / 26, 0, 1) * (0.4 + 0.6 * (1 - sh))
ok &= rng.uniform(size=sx.size) < p * 0.95
x, y, sl = sx[ok], sy[ok], sl[ok]; ins = at(inside, x, y)
nsteps = 3 + (sl / 8).astype(int); maxn = int(nsteps.max()) if len(nsteps) else 0; pts = [(x.copy(), y.copy())]
cx, cy = x.copy(), y.copy()
for k in range(maxn):
    ge, gn = bil(dE, cx, cy), bil(dN, cx, cy); gm = np.hypot(ge, gn) + 1e-9
    active = k < nsteps; cx = np.where(active, cx - 2.0 * ge / gm, cx); cy = np.where(active, cy - 2.0 * gn / gm, cy)
    pts.append((cx.copy(), cy.copy()))
hach = []
for i in range(len(x)):
    xs = np.array([p_[0][i] for p_ in pts[:nsteps[i] + 1]]); ys = np.array([p_[1][i] for p_ in pts[:nsteps[i] + 1]])
    X_, Y_, D_ = P(xs, ys, dem.sample(xs, ys))
    if vis_flags(np.c_[X_, Y_], D_, smooth=False, tol=1.5).all():
        hach.append(dict(xy=np.c_[X_, Y_], inside=bool(ins[i]), slope=float(sl[i])))
print("hachure strokes:", len(hach), f"({sum(h['inside'] for h in hach)} inside park)")

# ---- trees: jittered grid in inside+forest, gentle-ish slopes, clear of trails; occlusion-tested
tx, ty = jitter_grid(cfg["style"]["tree_spacing_m"])
ok = at(inside & forest, tx, ty) & (at(slope, tx, ty) < 42) & ~shapely.contains_xy(near_trail, tx, ty)
tx, ty = tx[ok], ty[ok]; X_, Y_, D_ = P(tx, ty, dem.sample(tx, ty))
vis = vis_flags(np.c_[X_, Y_], D_, smooth=False, tol=1.5)
trees = dict(x=X_[vis], y=Y_[vis], depth=D_[vis], size=rng.uniform(.72, 1.1, vis.sum()), variant=rng.integers(0, 3, vis.sum()))
print("trees:", int(vis.sum()), "of", int(ok.sum()), "candidates visible")
pickle.dump(dict(hachures=hach, trees=trees), open(BUILD / "organic.pkl", "wb"))
