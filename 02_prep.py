#!/usr/bin/env python3
"""Smooth DEM, compute hillshade + slope. (Flow accumulation added in step 3.)"""
from pathlib import Path
import numpy as np, rasterio, yaml
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).parent
cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
BUILD = ROOT / "build"; BUILD.mkdir(exist_ok=True)

with rasterio.open(ROOT / "data/raw/dem_1m_clip.tif") as ds:
    assert str(ds.crs) == cfg["crs"], f"DEM CRS {ds.crs} != {cfg['crs']}; add reprojection"
    z = ds.read(1).astype("float64"); prof = ds.profile; tr = ds.transform
nod = prof["nodata"]
z[(z == nod) | ~np.isfinite(z) | (z < -1000)] = np.nan
assert not np.isnan(z).any(), "nodata holes present; add fill"
zs = gaussian_filter(z, cfg["dem"]["smooth_sigma_px"])
dx, dy = tr.a, -tr.e
gy, gx = np.gradient(zs, dy, dx)       # d/dnorth is -d/drow
gy = -gy                                # rows go south: flip to northward
slope = np.arctan(np.hypot(gx, gy) * cfg["hillshade"]["z_factor"])
aspect = np.arctan2(gy, -gx)            # downslope direction convention
az = np.radians(360 - cfg["hillshade"]["azimuth_deg"] + 90)
alt = np.radians(cfg["hillshade"]["altitude_deg"])
hs = np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect)
hs = np.clip(hs, 0, 1)

p = prof | dict(dtype="float32", nodata=None, compress="deflate")
for name, a in [("dem_smooth", zs), ("hillshade", hs), ("slope_deg", np.degrees(slope))]:
    with rasterio.open(BUILD / f"{name}.tif", "w", **p) as o:
        o.write(a.astype("float32"), 1)
print(f"z range {np.nanmin(z):.1f}..{np.nanmax(z):.1f} m; slope mean {np.degrees(slope).mean():.1f} deg; wrote build/*.tif")

# ---- flow accumulation (pysheds; shim for numpy 2 removal of in1d)
import warnings; warnings.filterwarnings("ignore", message="No `nodata`")
if not hasattr(np, "in1d"): np.in1d = np.isin
from pysheds.grid import Grid
src = str(BUILD / "dem_smooth.tif")
grid = Grid.from_raster(src); dem = grid.read_raster(src)
filled = grid.resolve_flats(grid.fill_depressions(grid.fill_pits(dem)))
fdir = grid.flowdir(filled); acc = grid.accumulation(fdir)
with rasterio.open(BUILD / "flowacc.tif", "w", **p) as o:
    o.write(np.asarray(acc).astype("float32"), 1)
np.save(BUILD / "fdir.npy", np.asarray(fdir))
print(f"flow accumulation max {float(np.max(acc)):.0f} cells")
import json
thr = cfg["hydrology"]["acc_threshold_m2"] / (dx * dy)
net = grid.extract_river_network(fdir, acc > thr)
(BUILD / "channels.geojson").write_text(json.dumps(net))
print(f"channels: {len(net['features'])} reaches at >{cfg['hydrology']['acc_threshold_m2']} m2")
