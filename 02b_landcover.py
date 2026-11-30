#!/usr/bin/env python3
"""Forest vs open classification from NAIP (NDVI + brightness), plus park-mask raster."""
import numpy as np, rasterio
from rasterio.features import rasterize
from scipy.ndimage import median_filter, label, binary_fill_holes, gaussian_filter
import geopandas as gpd, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from common import *

with rasterio.open(ROOT / "data/raw/naip_rgbn.tif") as ds: a = ds.read().astype(float); prof = ds.profile; tr = ds.transform
r, g, b, n = a; ndvi = (n - r) / (n + r + 1e-6); bright = a[:3].mean(0); lc = cfg["landcover"]
forest = (gaussian_filter(ndvi, 1.0) > lc["ndvi_forest_min"]) & (gaussian_filter(bright, 1.0) < lc["brightness_forest_max"])
forest = median_filter(forest.astype(np.uint8), size=5).astype(bool)
lab, k = label(forest); sizes = np.bincount(lab.ravel()); forest &= (sizes[lab] * tr.a ** 2 >= lc["min_patch_m2"]) | (lab == 0)
nl, _ = label(~forest); ns = np.bincount(nl.ravel()); forest |= (nl > 0) & (ns[nl] * tr.a ** 2 < lc['min_patch_m2'])
park = park_geom()
inside = rasterize([(park, 1)], out_shape=forest.shape, transform=tr, fill=0, dtype="uint8").astype(bool)
p = prof | dict(count=1, dtype="uint8", nodata=None, compress="deflate")
for name, arr in [("landcover_forest", forest), ("park_mask", inside)]:
    with rasterio.open(BUILD / f"{name}.tif", "w", **p) as o: o.write(arr.astype("uint8"), 1)
print(f"inside park: forest {100*np.mean(forest[inside]):.0f}% / open {100*(1-np.mean(forest[inside])):.0f}%  (park area {inside.sum()/1e4:.1f} ha)")
ext = (tr.c, tr.c + tr.a * forest.shape[1], tr.f + tr.e * forest.shape[0], tr.f)
fig, ax = plt.subplots(1, 2, figsize=(18, 9))
rgb = np.dstack([r, g, b]).astype("uint8")
for x in ax: x.imshow(rgb, extent=ext); x.axis("off")
ax[1].contour(forest, levels=[.5], extent=ext, origin="upper", colors="yellow", linewidths=.8)
for x in ax:
    for ring in (park.boundary.geoms if park.boundary.geom_type == "MultiLineString" else [park.boundary]): x.plot(*ring.xy, "c-", lw=1)
    x.set_xlim(park.bounds[0] - 30, park.bounds[2] + 30); x.set_ylim(park.bounds[1] - 30, park.bounds[3] + 30)
fig.savefig(BUILD / "landcover_check.png", dpi=55, bbox_inches="tight")
