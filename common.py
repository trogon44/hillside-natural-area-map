"""Shared helpers for pipeline scripts."""
from pathlib import Path
import numpy as np, rasterio, yaml, geopandas as gpd
from scipy.ndimage import map_coordinates
from proj import auto_view_bearing, long_axis_bearing, make_projector

ROOT = Path(__file__).parent
BUILD = ROOT / "build"
cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
CRS = cfg["crs"]

def park_geom():
    return gpd.read_file(ROOT / "data/raw/boundary.gpkg").to_crs(CRS).geometry.union_all()

class Dem:
    def __init__(self, name="dem_smooth.tif"):
        with rasterio.open(BUILD / name) as ds:
            self.z = ds.read(1).astype("float64"); self.tr = ds.transform
    def sample(self, x, y):
        x, y = np.atleast_1d(x), np.atleast_1d(y)
        c = (np.asarray(x) - self.tr.c) / self.tr.a - .5; r = (np.asarray(y) - self.tr.f) / self.tr.e - .5
        return map_coordinates(self.z, [r, c], order=1, mode="nearest")
    def grid_xy(self):
        r, c = np.indices(self.z.shape)
        return self.tr.c + (c + .5) * self.tr.a, self.tr.f + (r + .5) * self.tr.e

def densify_xy(g, step=2.0):
    n = max(2, int(np.ceil(g.length / step)) + 1)
    pts = [g.interpolate(t) for t in np.linspace(0, g.length, n)]
    return np.array([p.x for p in pts]), np.array([p.y for p in pts])

def projector(park):
    p = cfg["projection"]
    bearing = p.get("view_bearing_deg") or (auto_view_bearing(park) + p.get("view_bearing_offset_deg", 0))
    c = park.centroid
    return make_projector(bearing, p["theta_deg"], p["v_exag"], (c.x, c.y), p.get("a"), p.get("k")), bearing
