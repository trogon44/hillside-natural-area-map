#!/usr/bin/env python3
"""Project all 3D vectors to screen coords; render oblique hillshade raster + depth buffer."""
import pickle
import numpy as np, geopandas as gpd, rasterio
from scipy.ndimage import distance_transform_edt
from shapely.geometry import LineString, Point
from common import *

park = park_geom(); P, bearing = projector(park); dem = Dem()
with rasterio.open(BUILD / "hillshade.tif") as ds: hs = ds.read(1)
E, N = dem.grid_xy(); X, Y, D = P(E, N, dem.z)
with rasterio.open(BUILD / "park_mask.tif") as ds: inside = ds.read(1).astype(bool)
with rasterio.open(BUILD / "landcover_forest.tif") as ds: forest = ds.read(1).astype(bool)
with rasterio.open(ROOT / "data/raw/naip_rgbn.tif") as ds: rgb = ds.read([1, 2, 3]).astype(float)
# which terrain to keep: park + margin (generous on near/sides, tight on the far/high side)
from rasterio.features import rasterize
hull_m = rasterize([(park.convex_hull, 1)], out_shape=inside.shape, transform=dem.tr, fill=0, dtype="uint8").astype(bool)
dist = distance_transform_edt(~hull_m) * dem.tr.a
nb = 10.0; bins = np.floor((X - X.min()) / nb).astype(int); nbin = bins.max() + 1
dmax = np.full(nbin, -np.inf); np.maximum.at(dmax, bins[hull_m], D[hull_m])
ok = np.isfinite(dmax); dmax = np.interp(np.arange(nbin), np.nonzero(ok)[0], dmax[ok])
# margin shrinks smoothly (over 140 m of depth) from the near/side value to the far-side value -- a hard switch left a visible step in the fade
tdep = np.clip((D - dmax[bins]) / 140.0, 0, 1)
margin = cfg["style"]["edge_margin_near_m"] + (cfg["style"]["edge_margin_far_m"] - cfg["style"]["edge_margin_near_m"]) * tdep
fade = np.clip((margin - dist) / cfg["style"]["edge_fade_m"], 0, 1)
# also taper to zero before the DEM's own edge, so the terrain never ends in a hard cut
valid = np.isfinite(dem.z); valid[0, :] = valid[-1, :] = valid[:, 0] = valid[:, -1] = False
fade *= np.clip(distance_transform_edt(valid) * dem.tr.a / 70.0, 0, 1)
keep = fade > 0
np.save(BUILD / "keep_dem.npy", keep)
s = cfg["render"]["px_per_m"]
xmin, xmax, ymin, ymax = X.min(), X.max(), Y.min(), Y.max()
W, H = int((xmax - xmin) * s) + 3, int((ymax - ymin) * s) + 3
order = np.argsort(-D.ravel())                          # far first; near overwrites (full DEM, so near terrain still occludes)
ix = ((X.ravel() - xmin) * s)[order].astype(int); iy = ((ymax - Y.ravel()) * s)[order].astype(int)
chans = dict(hillshade=hs, inside=inside, forest=forest, keep=keep, fade=fade, depth=D, R=rgb[0], G=rgb[1], B=rgb[2])
m0 = None; res = {}
for name, arr in chans.items():
    img = np.full((H, W), np.nan); v = arr.astype(float).ravel()[order]
    for dx in (0, 1):
        for dy in (0, 1): img[iy + dy, ix + dx] = v
    m = np.isnan(img)
    if m0 is None:
        idx = distance_transform_edt(m, return_distances=False, return_indices=True); near = distance_transform_edt(m) <= 3
    res[name] = np.where(m & near, img[tuple(idx)], img); m0 = m
np.savez_compressed(BUILD / "screen_raster.npz", extent=np.array([xmin, ymin, W / s, H / s, s]), **res)
print(f"bearing {bearing:.1f}, screen raster {W}x{H}, kept terrain {100*keep.mean():.0f}% of DEM")

V = pickle.load(open(BUILD / "vectors.pkl", "rb")); out = {}
for name, gdf in V.items():
    rows = []
    for _, r in gdf.iterrows():
        c = np.array(r.geometry.coords)
        sx, sy, d = P(c[:, 0], c[:, 1], c[:, 2] if c.shape[1] > 2 else dem.sample(c[:, 0], c[:, 1]))
        d = dict(r.drop("geometry")) | dict(depth=d)
        d["geometry"] = LineString(np.c_[sx, sy]) if r.geometry.geom_type == "LineString" else Point(sx[0], sy[0])
        rows.append(d)
    out[name] = gpd.GeoDataFrame(rows, geometry="geometry")
pk = []
for ring in (park.boundary.geoms if park.boundary.geom_type == "MultiLineString" else [park.boundary]):
    x, y = densify_xy(ring); sx, sy, d = P(x, y, dem.sample(x, y)); pk.append(dict(depth=d, geometry=LineString(np.c_[sx, sy])))
out["boundary"] = gpd.GeoDataFrame(pk, geometry="geometry")
# north arrow vector (screen direction of true north, unit)
c = park.centroid; a = P(c.x, c.y, 0); b = P(c.x, c.y + 100, 0)
out["north_dir"] = np.array([b[0] - a[0], b[1] - a[1]]) / np.hypot(b[0] - a[0], b[1] - a[1])
pickle.dump(out, open(BUILD / "projected.pkl", "wb"))
