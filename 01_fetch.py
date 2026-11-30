#!/usr/bin/env python3
"""Fetch park boundary, 3DEP 1 m DEM window, and OSM vectors. Idempotent (use --force to refetch)."""
import argparse, re, datetime as dt, sys
from pathlib import Path
import geopandas as gpd, numpy as np, osmnx as ox, rasterio, requests, yaml
from rasterio.windows import from_bounds
from pyproj import Transformer
from shapely.geometry import box

ROOT = Path(__file__).parent
RAW = ROOT / "data" / "raw"
cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
CRS = cfg["crs"]
today = dt.date.today().isoformat()
src_log = []

def log(name, source, crs, note=""):
    p = RAW / name
    prev = ROOT / "data" / "SOURCES.md"                                                       # keep the recorded retrieval date for cached files (file mtimes change on git clone)
    m = re.search(r"^\| " + re.escape(name) + r" \|[^|]*\| (\d{4}-\d{2}-\d{2}) \|", prev.read_text(), re.M) if prev.exists() else None
    when = m.group(1) if m else (dt.date.fromtimestamp(p.stat().st_mtime).isoformat() if p.exists() else today)
    src_log.append(f"| {name} | {source} | {when} | {crs} | {note} |")

OVERPASS = ["https://overpass-api.de/api", "https://overpass.kumi.systems/api", "https://overpass.private.coffee/api"]
def osm_features(poly, tags):
    import time
    last = None
    for attempt in range(6):
        ox.settings.overpass_url = OVERPASS[attempt % len(OVERPASS)]
        try: return ox.features_from_polygon(poly, tags)
        except Exception as ex:
            last = ex; print(f"  overpass {ox.settings.overpass_url} failed ({type(ex).__name__}); retrying"); time.sleep(6)
    raise last

def get_retry(url, **kw):
    import time
    for i in range(5):
        r = requests.get(url, timeout=90, **kw)
        if r.status_code < 500: r.raise_for_status(); return r
        print(f"  {url.split('/')[2]} returned {r.status_code}; retry {i + 1}/5"); time.sleep(8 * (i + 1))
    r.raise_for_status()

def main(force, skip_osm=False):
    RAW.mkdir(parents=True, exist_ok=True)
    # --- boundary
    bpath = RAW / "boundary.gpkg"
    if force or not bpath.exists():
        g = ox.geocode_to_gdf(cfg["park_query"])
        g.to_file(bpath, driver="GPKG")
    b = gpd.read_file(bpath).to_crs(CRS)
    log("boundary.gpkg", f"OSM Nominatim geocode '{cfg['park_query']}'", "EPSG:4326 (stored); reprojected to " + CRS)
    area_ha = b.geometry.area.sum() / 1e4
    print(f"boundary: {b.geom_type.iloc[0]}, area {area_ha:.1f} ha")
    buf = b.geometry.union_all().convex_hull.buffer(cfg["bbox_buffer_m"])
    minx, miny, maxx, maxy = buf.bounds
    print(f"buffered bbox (UTM10N): {minx:.0f},{miny:.0f},{maxx:.0f},{maxy:.0f}")

    # --- DEM
    dpath = RAW / "dem_1m_clip.tif"
    if force or not dpath.exists():
        t = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)
        w, s = t.transform(minx, miny); e, n = t.transform(maxx, maxy)
        r = get_retry("https://tnmaccess.nationalmap.gov/api/v1/products", params=dict(
            datasets=cfg["dem"]["tnm_dataset"], bbox=f"{w},{s},{e},{n}", max=50, outputFormat="JSON"))
        r.raise_for_status()
        items = r.json()["items"]
        if not items:
            sys.exit("No 3DEP 1 m tiles found for bbox; fall back to LPC/EPT or 1/3 arc-second DEM")
        items.sort(key=lambda i: i["publicationDate"], reverse=(cfg["dem"]["prefer"] == "newest"))
        for it in items:
            print("  tile:", it["title"], it["publicationDate"])
        # take the first tile that fully covers the bbox
        chosen = None
        for it in items:
            with rasterio.open("/vsicurl/" + it["downloadURL"]) as ds:
                tb = Transformer.from_crs(CRS, ds.crs, always_xy=True)
                x0, y0 = tb.transform(minx, miny); x1, y1 = tb.transform(maxx, maxy)
                if ds.bounds.left <= x0 and ds.bounds.right >= x1 and ds.bounds.bottom <= y0 and ds.bounds.top >= y1:
                    win = from_bounds(x0, y0, x1, y1, ds.transform).round_offsets().round_lengths()
                    arr = ds.read(1, window=win)
                    valid = float(np.mean(arr != ds.nodata)) if ds.nodata is not None else 1.0
                    print(f"  {it['title']}: {valid:.1%} valid in window")
                    if valid < 0.95:
                        continue
                    prof = ds.profile | dict(driver="GTiff", height=arr.shape[0], width=arr.shape[1],
                                             transform=ds.window_transform(win), compress="deflate")
                    chosen = it
                    break
        if chosen is None:
            sys.exit("No single tile covers the bbox; mosaic needed (not implemented)")
        nod = prof.get("nodata")
        print(f"DEM window {arr.shape}, crs {prof['crs']}, nodata {nod}, "
              f"nodata px: {int(np.sum(arr == nod)) if nod is not None else 'n/a'}")
        with rasterio.open(dpath, "w", **prof) as out:
            out.write(arr, 1)
        (RAW / "dem_source.txt").write_text(f"{chosen['title']}\n{chosen['publicationDate']}\n{chosen['downloadURL']}\n")
    dsrc = (RAW / "dem_source.txt").read_text().splitlines()
    with rasterio.open(dpath) as ds:
        log("dem_1m_clip.tif", f"USGS 3DEP 1 m DEM via TNM, windowed read: {dsrc[0]} (pub {dsrc[1]}) {dsrc[2]}",
            str(ds.crs), "native CRS of tile; reprojected in 02_prep if needed")

    if skip_osm:
        print('WARNING: --skip-osm: using cached OSM-derived data (data/raw/osm_derived_cache.pkl, houses_cache.pkl); OSM files not refreshed')
    else:
        # --- OSM vectors
        poly_ll = gpd.GeoSeries([buf], crs=CRS).to_crs(4326).iloc[0]
        tags = {"highway": True, "waterway": True, "amenity": ["parking", "toilets", "drinking_water", "bench"],
                "entrance": True, "tourism": ["viewpoint", "information"], "natural": ["peak", "spring", "saddle"],
                "barrier": ["gate", "bollard", "stile", "cattle_grid"], "leisure": ["picnic_table"]}
        opath = RAW / "osm_features.gpkg"
        if force or not opath.exists():
            f = osm_features(poly_ll, tags).reset_index()
            for c in f.columns:
                if c != "geometry" and f[c].map(lambda v: isinstance(v, (list, dict))).any():
                    f[c] = f[c].astype(str)
            for gt, name in [("LineString", "lines"), ("Point", "points"), ("Polygon", "polys")]:
                sub = f[f.geom_type.isin([gt, "Multi" + gt])]
                if len(sub):
                    sub.to_file(opath, layer=name, driver="GPKG")
        log("osm_features.gpkg", "OSM (Overpass via osmnx, or Geofabrik extract via 01d_osm_from_extract.py), buffered park bbox", "EPSG:4326", "highway/waterway/amenity/entrance/etc.")
        L = gpd.read_file(opath, layer="lines")
        print("OSM lines:", len(L)); print(L["highway"].value_counts(dropna=False).to_string())

        # --- OSM buildings (for cartoon houses)
        bpath2 = RAW / "osm_buildings.gpkg"
        if force or not bpath2.exists():
            bf = osm_features(poly_ll, {"building": True}).reset_index()
            bf = bf[bf.geom_type.isin(["Polygon", "MultiPolygon"])]
            keepc = [c for c in ["id", "building", "name", "building:levels", "geometry"] if c in bf.columns]
            bf[keepc].to_file(bpath2, driver="GPKG")
        log("osm_buildings.gpkg", "OSM (Overpass via osmnx, or Geofabrik extract via 01d_osm_from_extract.py), building=*", "EPSG:4326", "footprints only; heights assumed")
        print("OSM buildings:", len(gpd.read_file(bpath2)))

    # --- GPS tracks
    gpx = sorted((ROOT / "data" / "gps").glob("*.gpx"))
    print(f"GPX files in data/gps: {len(gpx)}", [p.name for p in gpx])

    sp = ROOT / "data" / "SOURCES.md"
    old = sp.read_text() if sp.exists() else ""
    tail = old[old.index("\n## "):] if "\n## " in old else ""                                 # keep the hand-written sections (extract, streams, trail names...)
    if (RAW / "naip_rgbn.tif").exists(): log("naip_rgbn.tif", "USGS NAIPImagery ImageServer exportImage (RGB+NIR), pixel-aligned to DEM grid", "EPSG:26910", "acquisition 2023-05-27/28, 0.6 m, USDA-FSA-APFO (resampled to 1 m)")
    sp.write_text("# Data sources\n\n| File | Source | Retrieved | CRS | Notes |\n|---|---|---|---|---|\n" + "\n".join(src_log) + "\n" + tail)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--force", action="store_true"); ap.add_argument("--skip-osm", action="store_true", help="use cached OSM-derived data when Overpass is unreachable")
    a = ap.parse_args(); main(a.force, a.skip_osm)
