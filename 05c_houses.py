#!/usr/bin/env python3
"""Cartoon houses from OSM building footprints: projected footprint + roof lifted by an assumed height, occlusion-tested."""
import zlib
import pickle
import numpy as np, geopandas as gpd, shapely
from shapely.geometry import MultiPoint
from common import *
from occ import vis_flags

park = park_geom(); P, _ = projector(park); dem = Dem()
if not (ROOT / "data/raw/osm_buildings.gpkg").exists():
    import shutil; shutil.copy(ROOT / "data/raw/houses_cache.pkl", BUILD / "houses.pkl")
    print("WARNING: osm_buildings.gpkg missing; reusing cached houses (earlier, smaller extent)"); raise SystemExit
B = gpd.read_file(ROOT / "data/raw/osm_buildings.gpkg").to_crs(CRS)
B = B.explode(index_parts=False); B = B[B.geom_type == "Polygon"]
B = B[(B.geometry.area > 30) & (B.geometry.centroid.distance(park.convex_hull) < cfg["style"]["edge_margin_near_m"]) & ~B.geometry.centroid.within(park)]
rows = []
for _, b in B.iterrows():
    g = b.geometry.simplify(0.5); c = g.centroid; z0 = float(dem.sample(c.x, c.y)[0])
    try: lv = float(str(b.get("building:levels")).split(";")[0])
    except ValueError: lv = np.nan
    h = (lv * 3.0 + 1.5) if np.isfinite(lv) else 6.5
    xy = np.array(g.exterior.coords)[:-1]
    X, Y, D = P(xy[:, 0], xy[:, 1], np.full(len(xy), z0)); _, Yh, _ = P(xy[:, 0], xy[:, 1], np.full(len(xy), z0 + h))
    dy = float(np.mean(Yh - Y)); cx, cy, cd = P(c.x, c.y, z0)
    hull = np.array(MultiPoint(np.r_[np.c_[X, Y], np.c_[X, Y + dy]]).convex_hull.exterior.coords)
    rows.append(dict(foot=np.c_[X, Y], roof=np.c_[X, Y + dy], walls=hull, depth=float(cd), c=(float(cx), float(cy)), pal=int(zlib.crc32(str(b.get("id")).encode()) % 5)))
vis = vis_flags(np.array([r["c"] for r in rows]), np.array([r["depth"] for r in rows]), smooth=False, tol=2.0)
rows = [r for r, v in zip(rows, vis) if v]
print("houses:", len(rows), "of", len(B), "footprints visible")
pickle.dump(rows, open(BUILD / "houses.pkl", "wb"))
