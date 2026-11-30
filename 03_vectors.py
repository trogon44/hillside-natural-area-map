#!/usr/bin/env python3
"""3D vector layers in UTM: contours, channels, trails, access-point candidates. Lines densified to <=2 m, z sampled."""
import json, pickle
import numpy as np, geopandas as gpd
from contourpy import contour_generator
from scipy.ndimage import gaussian_filter
from shapely.geometry import LineString, Point, shape
from shapely.ops import unary_union
from common import *

park = park_geom(); dem = Dem()
zone = park.convex_hull.buffer(cfg["display_buffer_m"])
def to3d(g, step=2.0, lift=0.0):
    x, y = densify_xy(g, step); return LineString(np.c_[x, y, dem.sample(x, y) + lift])

use_cache = not (ROOT / "data/raw/osm_features.gpkg").exists()
if use_cache:
    print("WARNING: osm_features.gpkg missing; reusing trails/roads/access from data/raw/osm_derived_cache.pkl (OSM coverage limited to the earlier, smaller extent)")
    C0 = pickle.load(open(ROOT / "data/raw/osm_derived_cache.pkl", "rb")); trails, roads_gdf, access = C0["trails"], C0["roads"], C0["access"]
else:
    # ---- trails (clipped to park + 25 m); named flag, connectors left unnamed
    L = gpd.read_file(ROOT / "data/raw/osm_features.gpkg", layer="lines").to_crs(CRS)
    roads = L[L.highway.isin(["residential", "service", "tertiary", "secondary", "unclassified"])]
    roads_u = roads.geometry.union_all()
    T = L[L.highway.isin([h for h in cfg["trails"]["osm_highway"] if h != "service"]) & L.intersects(park)].copy()
    tzone = park.buffer(25)
    rows = []
    for _, r in T.iterrows():
        for g in getattr(r.geometry.intersection(tzone), "geoms", [r.geometry.intersection(tzone)]):
            if g.geom_type == "LineString" and g.length > 5:
                rows.append(dict(osm_id=r["id"], name=r.get("name") if isinstance(r.get("name"), str) else "", highway=r.highway,
                                 full_geom=g, geometry=to3d(g, lift=cfg["occlusion"]["trail_z_lift_m"])))
    trails = gpd.GeoDataFrame(rows, crs=CRS)
    trails["trail_id"] = [f"trail_{i:03d}" for i in range(len(trails))]
    trails["named"] = trails.name != ""
    trails = trails.drop(columns="full_geom")
    print("trails:", len(trails), "named", int(trails.named.sum()), "| total km", round(trails.length.sum() / 1000, 1))

    # ---- roads (named, for orientation); clipped to park + display buffer
    rz = zone; rrows = []
    for _, r in roads.iterrows():
        for g in getattr(r.geometry.intersection(rz), "geoms", [r.geometry.intersection(rz)]):
            if g.geom_type == "LineString" and g.length > 6:
                rrows.append(dict(name=r.get("name") if isinstance(r.get("name"), str) else "", highway=r.highway, geometry=to3d(g, lift=0.15)))
    roads_gdf = gpd.GeoDataFrame(rrows, crs=CRS); roads_gdf["road_id"] = [f"road_{i:03d}" for i in range(len(roads_gdf))]
    print("roads:", len(roads_gdf), "named", int((roads_gdf.name != "").sum()))

    # ---- access-point candidates: (a) OSM gates/viewpoints in zone, (b) trail ends within 20 m of a road
    P = gpd.read_file(ROOT / "data/raw/osm_features.gpkg", layer="points").to_crs(CRS)
    ap = []
    for _, r in P[P.intersects(park.buffer(25))].iterrows():
        kind = "gate" if r.get("barrier") == "gate" else "viewpoint" if r.get("tourism") == "viewpoint" else "bench" if r.get("amenity") == "bench" else None
        if kind: ap.append(dict(kind=kind, name=r.get("name") if isinstance(r.get("name"), str) else (r.get("description") if isinstance(r.get("description"), str) else ""), source="osm", geometry=r.geometry))
    for _, r in trails.iterrows():
        for pt in (Point(r.geometry.coords[0][:2]), Point(r.geometry.coords[-1][:2])):
            if pt.distance(roads_u) < 20 and pt.distance(park) < 30:
                ap.append(dict(kind="street_access_candidate", name="", source="trail_end_near_road", geometry=pt))
    access = gpd.GeoDataFrame(ap, crs=CRS)
    # dedupe candidates within 15 m of each other (keep OSM-sourced first)
    keep = []
    for i, r in access.sort_values("source", key=lambda s: s != "osm").iterrows():
        if all(r.geometry.distance(access.loc[j].geometry) > 15 or access.loc[j].kind != r.kind for j in keep): keep.append(i)
    access = access.loc[keep].reset_index(drop=True)
    access["z"] = dem.sample(access.geometry.x, access.geometry.y)
    access["access_id"] = [f"ap_{i:02d}" for i in range(len(access))]
    print("access points:", access.kind.value_counts().to_dict())

# ---- road clean-up: snap dangling ends to nearby roads, and extend ends that run off the (limited) OSM extract
def fix_roads(rg, snap=22.0, edge=30.0, ext_max=450.0):
    from shapely.ops import nearest_points
    g2 = [LineString(np.array(g.coords)[:, :2]) for g in rg.geometry]
    hull = unary_union(g2).convex_hull; bnd = hull.boundary; zone_poly = zone
    allu = unary_union(g2); out = []
    for i, g in enumerate(g2):
        c = np.array(g.coords); others = unary_union([h for j, h in enumerate(g2) if j != i])
        for end in (0, -1):
            p = Point(c[end]); 
            if p.distance(others) < 1.0: continue                      # already connected
            if p.distance(others) < snap:                               # snap to nearest road
                q = nearest_points(p, others)[1]; c = np.vstack([q.coords[0], c]) if end == 0 else np.vstack([c, q.coords[0]])
            elif p.distance(bnd) < edge:                                # runs off the extract: extend along heading
                d = c[end] - c[1 if end == 0 else -2]; d = d / (np.hypot(*d) + 1e-9)
                ext = LineString([c[end], c[end] + d * ext_max]).intersection(zone_poly)
                if ext.geom_type == "LineString" and ext.length > 1: 
                    q = np.array(ext.coords)[-1]; c = np.vstack([q, c]) if end == 0 else np.vstack([c, q])
                    print("extended", rg.iloc[i]["name"] or rg.iloc[i]["highway"], round(ext.length), "m")
        out.append(c)
    new = rg.copy(); new["geometry"] = [to3d(LineString(c), lift=0.15) for c in out]; return new
# ---- roads: prefer Census TIGERweb (data/raw/tiger_roads.json, fetched by 01c_fetch_tiger_roads.py) over the limited OSM extract
TIGER = ROOT / "data/raw/tiger_roads.json"
if use_cache and TIGER.exists():   # TIGER only when OSM data is unavailable
    from shapely.geometry import MultiLineString
    ABBR = dict(Dr="Drive", Ct="Court", St="Street", Ave="Avenue", Blvd="Boulevard", Pl="Place", Ln="Lane", Rd="Road", Cir="Circle", Vis="Vista", Way="Way")
    expand = lambda n: " ".join(ABBR.get(w, w) for w in n.split())
    rrows = []
    for f in json.load(open(TIGER))["features"]:
        a = f["attributes"]; nm = a.get("NAME") or ""
        if nm == "Hillside Natural Area": continue
        geom = MultiLineString([p for p in f["geometry"]["paths"] if len(p) > 1]).intersection(zone).difference(park.buffer(4))   # TIGER also maps park trails; keep streets only
        for g in getattr(geom, "geoms", [geom]):
            if g.geom_type == "LineString" and g.length > 6:
                rrows.append(dict(name=expand(nm), highway="service" if a["MTFCC"] == "S1640" else "residential", geometry=to3d(g, lift=0.15)))
    roads_gdf = gpd.GeoDataFrame(rrows, crs=CRS); roads_gdf["road_id"] = [f"road_{i:03d}" for i in range(len(roads_gdf))]
    print("roads from TIGER:", len(roads_gdf), "named", int((roads_gdf.name != "").sum()))
else:
    roads_gdf = fix_roads(roads_gdf)

# ---- official trail names/numbers (El Cerrito Trail Trekkers map); omitted trails stay as unnamed connectors
def _key(n): n = n.lower().replace("the ", "", 1) if n.lower().startswith("the ") else n.lower(); return " ".join(n.split())
_off = {_key(v): (k, v) for k, v in cfg["trails"]["official"].items()}
_omit = {_key(n) for n in cfg["trails"]["omit_osm_names"]}
trails["trail_no"] = ""; _unmatched = []
for i, r in trails.iterrows():
    if not r["name"]: continue
    k = _key(r["name"])
    if k in _omit: trails.at[i, "name"] = ""; trails.at[i, "named"] = False
    elif k in _off: trails.at[i, "trail_no"] = str(_off[k][0]); trails.at[i, "name"] = cfg["trails"].get("renamed", {}).get(_off[k][0], _off[k][1])
    else: _unmatched.append(r["name"])
print("trail names: official matches", int((trails.trail_no != "").sum()), "| omitted ->unnamed", sorted(_omit), "| unmatched OSM names:", sorted(set(_unmatched)))

# ---- extend selected trails to the street they were meant to reach (OSM clips them short): curve out of the trail's end heading into the nearest point of the named street
EXTEND = {"Julian Steps": "Potrero Avenue", "Motorcycle Hill Trail": "Potrero Avenue"}
from shapely.ops import nearest_points
for tname, rname in EXTEND.items():
    rs = roads_gdf[roads_gdf.name == rname]; idx = trails.index[trails.name == tname]
    if rs.empty or len(idx) == 0: print("extend: skipped", tname); continue
    st = unary_union([LineString(np.array(g.coords)[:, :2]) for g in rs.geometry])
    best = None
    for i in idx:
        c = np.array(trails.loc[i].geometry.coords)[:, :2]
        for end in (0, -1):
            d = Point(c[end]).distance(st)
            if best is None or d < best[0]: best = (d, i, end)
    d, i, end = best; c = np.array(trails.loc[i].geometry.coords)[:, :2]
    p0 = c[end]; tgt = np.array(nearest_points(Point(p0), st)[1].coords[0]); hd = p0 - c[1 if end == 0 else -2]; hd /= np.hypot(*hd) + 1e-9
    p1 = p0 + hd * min(d * 0.5, 40); tt = np.linspace(0, 1, 25)[1:, None]
    bez = (1 - tt) ** 2 * p0 + 2 * (1 - tt) * tt * p1 + tt ** 2 * tgt
    newc = np.vstack([bez[::-1], c]) if end == 0 else np.vstack([c, bez])
    trails.at[i, "geometry"] = to3d(LineString(newc), lift=cfg["occlusion"]["trail_z_lift_m"])
    print(f"extended {tname} by {d:.0f} m to {rname}")

# ---- contours (extra-smoothed DEM)
zc = gaussian_filter(dem.z, 2.5); X, Y = dem.grid_xy()
cg = contour_generator(X[0], Y[:, 0], zc)
iv = cfg["contours"]["interval_m"]; rows = []
for lev in np.arange(np.ceil(zc.min() / iv) * iv, zc.max(), iv):
    for line in cg.lines(lev):
        if len(line) < 5: continue
        g = LineString(line).intersection(zone)
        for s in getattr(g, "geoms", [g]):
            if s.geom_type == "LineString" and s.length > 8:
                x, y = densify_xy(s, 2.0)
                rows.append(dict(level=lev, index=bool(round(lev / iv) % 5 == 0), geometry=LineString(np.c_[x, y, np.full(len(x), lev)])))
contours = gpd.GeoDataFrame(rows, crs=CRS)
print("contours:", len(contours), f"at {iv} m")

# ---- channels (from 02_prep), clipped, z-sampled
acc = Dem("flowacc.tif")
feat = json.loads((BUILD / "channels.geojson").read_text())["features"]
rows = []
for f in feat:
    g = shape(f["geometry"]).intersection(zone)
    for s in getattr(g, "geoms", [g]):
        if s.geom_type == "LineString" and s.length > 10:
            g3 = to3d(s); m = s.interpolate(.5, normalized=True)
            rows.append(dict(acc_m2=float(acc.sample(m.x, m.y)[0]), in_park=bool(s.distance(park) < 15), geometry=g3))
channels = gpd.GeoDataFrame(rows, crs=CRS); channels["chan_id"] = [f"chan_{i:03d}" for i in range(len(channels))]
print("channels:", len(channels))
if not use_cache:
    osm_w = L[L.get("waterway").notna()] if "waterway" in L else L.iloc[0:0]
    print("OSM waterway lines:", len(osm_w), (osm_w.get("name").dropna().unique().tolist() if len(osm_w) else ""))

pickle.dump(dict(trails=trails, access=access, contours=contours, channels=channels, roads=roads_gdf), open(BUILD / "vectors.pkl", "wb"))
