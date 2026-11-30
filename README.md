# Illuminated map of Hillside Natural Area (El Cerrito, CA)

Geometric base for a hand-finished oblique relief map. Camera looks perpendicular to the park's long axis (from the SW, bearing ~50 deg), theta=25, v=1.5. **v1.0** snapshot: `releases/v1.0/`.

## Rerun everything
```bash
./run_all.sh
```
Creates `.venv`, installs `requirements.txt`, and runs the scripts in order. Fetch is cached in `data/raw/` (delete it or run `.venv/bin/python 01_fetch.py --force` to refetch). Needs network the first time.

| Script | Does |
|---|---|
| `01_fetch.py` | OSM park boundary, 3DEP 1 m DEM window, OSM trails/points; writes `data/SOURCES.md` |
| `01c_fetch_tiger_roads.py` | Census TIGERweb local roads (fallback road geometry/names when OSM data is unavailable) |
| `01d_osm_from_extract.py` | **manual, optional:** builds `osm_features.gpkg` / `osm_buildings.gpkg` from a Geofabrik `.osm.pbf` (use when Overpass is down; delete the .pbf afterwards) |
| `01b_fetch_imagery.py` | NAIP RGB+NIR (2023, 0.6 m), pixel-aligned to the DEM |
| `02_prep.py` | smooth DEM, hillshade, slope, flow accumulation, channel network |
| `02b_landcover.py` | forest vs open from NDVI + brightness; park mask |
| `03_vectors.py` | 3D trails, roads, access-point candidates, contours, raw channels |
| `03b_drainages.py` | picks the main drainages (1 Motorcycle Hill + 6 Hillside by in-park catchment), traces them upstream and downstream |
| `seed_callouts.py` | creates `callouts.csv` placeholders **only if missing** |
| `04_project.py` | oblique projection (`proj.py`), screen rasters (hillshade, land cover, NAIP, depth), terrain crop |
| `05_occlude.py` | depth-buffer hidden-line test for trails, channels, boundary |
| `05b_organic.py` | prototype tree placement (hachures optional, off) |
| `05c_houses.py` | cartoon houses from OSM building footprints |
| `06_export_svg.py` | cartoon `build/hillside_base.svg` and `build/hillside_satellite_overlay.svg` |
Extras: `render_svg.sh` (SVG to PNG via Chrome), `plot_plan.py`, `04_preview_oblique.py`, `07_preview.py` (older matplotlib diagnostics).

## Tuning
Everything is in `config.yaml`: view bearing (`projection.view_bearing_deg`, null = auto; `view_bearing_offset_deg` nudges it, + moves the camera north), terrain margins and shading/tree/hachure density (`style:`), `theta_deg`, `v_exag`, free `a`/`k`, contour interval, channel threshold, occlusion tolerance, display buffer.

## SVG layers (bottom to top)
`terrain_base`, `terrain_shading`, `park_boundary`, `contours`, `hydrology` (9 streams, two of them DEM-only), `trails` (`trail_casings` then `trail_fills`; one group per trail, with `data-name`, `data-trail-no`, `data-class` = trail or fire-road), `roads`, `houses`, `trees` (`<use>` instances of 3 symbols), `satellite_reference` (hidden), `road_labels`, `labels` (trail names; each is a halo text under a plain text so Illustrator shows it correctly), `access_points` and `callout_anchors` (empty until you add points), `compass`, `credits` (data source), `scale_bar` (vertical exaggeration + scale), `title`, `legend`. The canvas has a white band above the map for the title (`style.title_margin_px`).

## Trail names
Official names/numbers (El Cerrito Trail Trekkers 2019 map) and the city's later renamings (Castro, Peralta, Chochenyo) live in `config.yaml` under `trails:`; the cross-reference is `data/trail_names_crossref.md`. Fire-road-style trails are `trails.road_like`.

## Callouts
Edit `callouts.csv` (id, name, E, N, notes; E/N in UTM 10N metres, EPSG:26910), then rerun `06_export_svg.py`. Seeded rows are placeholders (drainage heads, trail junctions, high points, OSM viewpoint). Species lists are yours to add.

## Known limits
OSM-only trails (no GPS tracks yet; drop GPX in `data/gps/`); access points are candidates; the DEM clip is a rotated diamond so the hillshade has a ragged edge outside the park; scale varies with depth.

## Moving the project
The `.venv` hardcodes its own path. After moving or copying the folder, recreate it: `rm -rf .venv && ./run_all.sh`.
If Overpass refuses connections, either run `.venv/bin/python 01_fetch.py --skip-osm` (uses cached OSM-derived data) or build the OSM files from a Geofabrik extract with `01d_osm_from_extract.py` (see `data/SOURCES.md`).

## Data and credits
- **Map data © OpenStreetMap contributors**, available under the [Open Database Licence (ODbL)](https://www.openstreetmap.org/copyright): trails, buildings and street geometry/names (`data/raw/osm_features.gpkg`, `osm_buildings.gpkg`, park boundary).
- **Terrain:** USGS 3D Elevation Program 1 m DEM (public domain).
- **Aerial imagery:** USDA NAIP 2023 (public domain), used only for the forest/open classification.
- **Fallback roads:** U.S. Census Bureau TIGERweb (public domain).
- **Trail names:** official Hillside Natural Area trail names and numbers follow the El Cerrito Trail Trekkers map; later city renamings (Castro, Peralta, Chochenyo) added by the map owner.
- **Streams:** two small streams in the Madera area are derived from the lidar DEM only (not in OSM).
- Full retrieval log: `data/SOURCES.md`.

Code is MIT-licensed (`LICENSE`). The finished map in `releases/` combines the data above; if you reuse it, keep the OpenStreetMap credit.
