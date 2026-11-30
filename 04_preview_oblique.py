#!/usr/bin/env python3
"""Step 2: oblique hillshade + trails at several (theta, v) settings. No contours/occlusion yet."""
from pathlib import Path
import sys
import geopandas as gpd, numpy as np, rasterio, yaml, matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.ndimage import map_coordinates
from shapely.geometry import LineString
from proj import auto_view_bearing, long_axis_bearing, make_projector

ROOT = Path(__file__).parent
cfg = yaml.safe_load((ROOT / "config.yaml").read_text()); CRS = cfg["crs"]
b = gpd.read_file(ROOT / "data/raw/boundary.gpkg").to_crs(CRS)
park = b.geometry.union_all()
la = long_axis_bearing(park)
bearing = cfg["projection"].get("view_bearing_deg") or auto_view_bearing(park)
print(f"long axis bearing {la:.0f} deg; view bearing {bearing:.0f} deg (camera looks toward it)")

with rasterio.open(ROOT / "build/dem_smooth.tif") as ds:
    z = ds.read(1); tr = ds.transform
with rasterio.open(ROOT / "build/hillshade.tif") as ds:
    hs = ds.read(1)
rows, cols = np.indices(z.shape)
E = tr.c + (cols + .5) * tr.a; N = tr.f + (rows + .5) * tr.e
origin = (E.mean(), N.mean())

def sample_z(x, y):
    c = (np.asarray(x) - tr.c) / tr.a - .5; r = (np.asarray(y) - tr.f) / tr.e - .5
    return map_coordinates(z, [r, c], order=1, mode="nearest")

def densify(g, step=2.0):
    n = max(2, int(np.ceil(g.length / step)) + 1)
    d = np.linspace(0, g.length, n)
    pts = [g.interpolate(t) for t in d]
    return np.array([p.x for p in pts]), np.array([p.y for p in pts])

L = gpd.read_file(ROOT / "data/raw/osm_features.gpkg", layer="lines").to_crs(CRS)
L = L[L.highway.isin(cfg["trails"]["osm_highway"])]
L = L[L.highway != "service"]
zone = park.buffer(25)
L = L[L.intersects(park)]
L["geometry"] = L.intersection(zone)
L = L.explode(index_parts=False); L = L[L.geom_type == "LineString"]
print("trail segments in/near park:", len(L), "| named:", int(L["name"].notna().sum()))

def render(theta, v, path, title):
    P = make_projector(bearing, theta, v, origin, cfg["projection"].get("a"), cfg["projection"].get("k"))
    X, Y, D = P(E, N, z)
    s = 1.0
    xmin, xmax, ymin, ymax = X.min(), X.max(), Y.min(), Y.max()
    W, H = int((xmax - xmin) * s) + 3, int((ymax - ymin) * s) + 3
    img = np.full((H, W), np.nan)
    order = np.argsort(-D.ravel())                       # far first, near overwrites
    ix = ((X.ravel() - xmin) * s)[order].astype(int); iy = ((ymax - Y.ravel()) * s)[order].astype(int)
    val = hs.ravel()[order]
    for dx in (0, 1):
        for dy in (0, 1):
            img[iy + dy, ix + dx] = val
    # fill small holes by nearest neighbor from row above
    from scipy.ndimage import distance_transform_edt
    m = np.isnan(img)
    idx = distance_transform_edt(m, return_distances=False, return_indices=True)
    filled = img[tuple(idx)]
    sky = m & (distance_transform_edt(m) > 3)
    filled[sky] = np.nan
    fig, ax = plt.subplots(figsize=(14, 14 * H / W))
    ax.imshow(filled, extent=(xmin, xmin + W/s, ymax - H/s, ymax), cmap="gray", vmin=0, vmax=1, interpolation="nearest")
    for g in L.geometry:
        gx, gy = densify(g); sx, sy, _ = P(gx, gy, sample_z(gx, gy))
        ax.plot(sx, sy, color="k", lw=3.2, solid_capstyle="round"); ax.plot(sx, sy, color="#ff9a1f", lw=1.8, solid_capstyle="round")
    bx, by = park.boundary.geoms[0].xy if park.boundary.geom_type == "MultiLineString" else park.boundary.xy
    for ring in (park.boundary.geoms if park.boundary.geom_type == "MultiLineString" else [park.boundary]):
        gx, gy = densify(ring, 2.0); sx, sy, _ = P(gx, gy, sample_z(gx, gy)); ax.plot(sx, sy, "c--", lw=1)
    ax.set_aspect("equal"); ax.axis("off"); ax.set_title(title)
    # north arrow
    nx, ny, _ = P(origin[0], origin[1] + 100, 0); ox, oy, _ = P(origin[0], origin[1], 0)
    ax.annotate("N", xy=(xmin + 80 + (nx - ox), ymin + 80 + (ny - oy)), xytext=(xmin + 80, ymin + 80),
                arrowprops=dict(arrowstyle="->", lw=2, color="r"), color="r", fontsize=14)
    fig.savefig(path, dpi=80, bbox_inches="tight"); plt.close(fig)
    print("wrote", path, f"(img {W}x{H})")

settings = [(30, 1.5), (40, 1.5), (55, 2.0)]
for th, v in settings:
    render(th, v, ROOT / f"build/oblique_t{th}_v{v}.png", f"view bearing {bearing:.0f}°, theta={th}°, v={v}")
