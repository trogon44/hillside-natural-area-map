#!/usr/bin/env python3
"""Local roads from Census TIGERweb (public ArcGIS REST service), as a fallback/alternative to OSM roads when Overpass is unavailable."""
import json, datetime, requests, rasterio, pyproj
from common import *
import sys
if (ROOT / 'data/raw/tiger_roads.json').exists() and '--force' not in sys.argv:
    print('tiger_roads.json cached (use --force to refetch)'); sys.exit(0)
ds = rasterio.open(ROOT / "data/raw/dem_1m_clip.tif"); b = ds.bounds
t = pyproj.Transformer.from_crs(ds.crs, 4326, always_xy=True)
x0, y0 = t.transform(b.left, b.bottom); x1, y1 = t.transform(b.right, b.top)
u = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Transportation/MapServer/8/query"
r = requests.get(u, params=dict(where="1=1", geometry=f"{x0},{y0},{x1},{y1}", geometryType="esriGeometryEnvelope", inSR=4326, outSR=26910,
                                spatialRel="esriSpatialRelIntersects", outFields="NAME,MTFCC", f="json", resultRecordCount=2000), timeout=90, headers={"User-Agent": "hobby-map/0.1"})
r.raise_for_status(); j = r.json(); assert "features" in j, j
open(ROOT / "data/raw/tiger_roads.json", "w").write(r.text)
_sp = ROOT / "data/SOURCES.md"
if "## Roads (TIGERweb)" not in _sp.read_text():
  with open(_sp, "a") as f:
      f.write(f"\n## Roads (TIGERweb)\n- Census TIGERweb Transportation MapServer layer 8 (Local Roads), retrieved {datetime.date.today()}, requested in EPSG:26910; {len(j['features'])} features over the DEM extent. Used for road geometry/names when OSM (Overpass) is unreachable. Names abbreviations expanded in 03_vectors.py.\n")
print(len(j["features"]), "road features")
