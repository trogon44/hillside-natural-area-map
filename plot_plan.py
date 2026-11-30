#!/usr/bin/env python3
"""Step-1 check: plan-view hillshade with boundary, OSM trails, access-point candidates."""
from pathlib import Path
import geopandas as gpd, matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, rasterio, yaml
from rasterio.plot import plotting_extent

ROOT = Path(__file__).parent
cfg = yaml.safe_load((ROOT / "config.yaml").read_text()); CRS = cfg["crs"]
b = gpd.read_file(ROOT / "data/raw/boundary.gpkg").to_crs(CRS)
L = gpd.read_file(ROOT / "data/raw/osm_features.gpkg", layer="lines").to_crs(CRS)
P = gpd.read_file(ROOT / "data/raw/osm_features.gpkg", layer="points").to_crs(CRS)
with rasterio.open(ROOT / "build/hillshade.tif") as ds:
    hs = ds.read(1); ext = plotting_extent(ds)
with rasterio.open(ROOT / "build/dem_smooth.tif") as ds:
    z = ds.read(1)

fig, ax = plt.subplots(figsize=(11, 12))
ax.imshow(hs, extent=ext, cmap="gray", vmin=0, vmax=1)
ax.imshow(z, extent=ext, cmap="terrain", alpha=0.25)
b.boundary.plot(ax=ax, color="k", lw=1.5, ls="--")
trail = L[L.highway.isin(["path", "footway", "track", "steps", "bridleway", "pedestrian", "cycleway"])]
other = L[~L.index.isin(trail.index)]
other.plot(ax=ax, color="0.4", lw=1)
for hw, c in [("path", "red"), ("footway", "orange"), ("track", "magenta"), ("steps", "cyan")]:
    s = trail[trail.highway == hw]
    if len(s): s.plot(ax=ax, color=c, lw=2.2, label=f"{hw} ({len(s)})")
for _, r in L[L.get("name").notna()].iterrows() if "name" in L else []:
    pt = r.geometry.representative_point(); ax.annotate(r["name"], (pt.x, pt.y), fontsize=7, color="yellow")
if len(P):
    P.plot(ax=ax, color="lime", markersize=18, edgecolor="k", zorder=5, label=f"OSM points ({len(P)})")
ax.legend(loc="upper right"); ax.set_title("Hillside Natural Area: plan view (UTM 10N), OSM trails on 3DEP hillshade")
ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3])
fig.savefig(ROOT / "build/plan_view.png", dpi=110, bbox_inches="tight")
print("trails in park bbox:", len(trail), "| named lines:", int(L["name"].notna().sum()) if "name" in L else 0)
print(L[L.highway.isin(["path","footway","track","steps"])][["highway","name"]].to_string())
print(P.drop(columns="geometry").dropna(axis=1, how="all").head(30).to_string())
