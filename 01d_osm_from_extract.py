#!/usr/bin/env python3
"""Build data/raw/osm_features.gpkg and osm_buildings.gpkg from a local Geofabrik .osm.pbf extract (use when Overpass is unreachable).
Usage: python 01d_osm_from_extract.py path/to/norcal.osm.pbf
Only the park bbox + buffer is kept; the .pbf can be deleted afterwards."""
import sys, datetime as dt
from pathlib import Path
import geopandas as gpd, osmium, shapely.wkb as wkb
from shapely.geometry import Point
from common import *

pbf = sys.argv[1]; RAW = ROOT / "data/raw"
b = gpd.read_file(RAW / "boundary.gpkg").to_crs(CRS)
buf = gpd.GeoSeries([b.geometry.union_all().convex_hull.buffer(cfg["bbox_buffer_m"] + 150)], crs=CRS).to_crs(4326).iloc[0]   # a little extra so roads/houses reach into the fade zone
x0, y0, x1, y1 = buf.bounds
LINE_KEYS = ("highway", "waterway"); PT_KEYS = ("amenity", "entrance", "tourism", "natural", "barrier", "leisure")
TAGCOLS = ["highway", "waterway", "name", "barrier", "tourism", "amenity", "entrance", "natural", "leisure", "description", "service", "surface", "foot", "access"]
fac = osmium.geom.WKBFactory()
lines, points, polys, bld = [], [], [], []
def row(o, g, extra=None):
    t = {k: o.tags.get(k) for k in TAGCOLS}; t["id"] = o.id; t["geometry"] = g; return t | (extra or {})
fp = osmium.FileProcessor(pbf).with_locations().with_areas().with_filter(osmium.filter.KeyFilter("highway", "waterway", "amenity", "entrance", "tourism", "natural", "barrier", "leisure", "building"))
n = 0
for o in fp:
    if o.is_node():
        if not o.location.valid() or not (x0 <= o.location.lon <= x1 and y0 <= o.location.lat <= y1): continue
        if any(k in o.tags for k in PT_KEYS): points.append(row(o, Point(o.location.lon, o.location.lat)))
    elif o.is_way():
        if not any(k in o.tags for k in LINE_KEYS): continue
        try: g = wkb.loads(fac.create_linestring(o), hex=True)
        except Exception: continue
        if g.intersects(buf): lines.append(row(o, g))
    elif o.is_area() and "building" in o.tags:
        try: g = wkb.loads(fac.create_multipolygon(o), hex=True)
        except Exception: continue
        if g.intersects(buf): bld.append(dict(id=o.orig_id(), building=o.tags.get("building"), name=o.tags.get("name"), **{"building:levels": o.tags.get("building:levels")}, geometry=g))
    n += 1
print("lines", len(lines), "points", len(points), "buildings", len(bld))
out = RAW / "osm_features.gpkg"
if out.exists(): out.unlink()
for rows, name in [(lines, "lines"), (points, "points")]:
    if rows: gpd.GeoDataFrame(rows, crs=4326).to_file(out, layer=name, driver="GPKG")
gpd.GeoDataFrame(bld, crs=4326).to_file(RAW / "osm_buildings.gpkg", driver="GPKG")
with open(ROOT / "data/SOURCES.md", "a") as f:
    f.write(f"\n## OSM (Geofabrik extract)\n- Geofabrik norcal-latest.osm.pbf (OSM data, ODbL), retrieved {dt.date.today()}; clipped to park bbox + {cfg['bbox_buffer_m'] + 150} m buffer. Wrote osm_features.gpkg (EPSG:4326: {len(lines)} lines, {len(points)} points) and osm_buildings.gpkg ({len(bld)} footprints). Used because the public Overpass servers were at capacity; the .pbf itself was deleted after clipping.\n")
