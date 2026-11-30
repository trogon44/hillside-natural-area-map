# Data sources

| File | Source | Retrieved | CRS | Notes |
|---|---|---|---|---|
| boundary.gpkg | OSM Nominatim geocode 'Hillside Natural Area, El Cerrito, California' | 2026-11-25 | EPSG:4326 (stored); reprojected to EPSG:26910 |  |
| dem_1m_clip.tif | USGS 3DEP 1 m DEM via TNM, windowed read: USGS one meter x56y420 CA NoCAL Wildfires B5b 2018 (pub 2020-03-18) https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/Projects/CA_NoCAL_Wildfires_B5b_2018/TIFF/USGS_1m_x56y420_CA_NoCAL_Wildfires_B5b_2018.tif | 2026-11-25 | EPSG:26910 | native CRS of tile; reprojected in 02_prep if needed |
| osm_features.gpkg | OSM (Overpass via osmnx, or Geofabrik extract via 01d_osm_from_extract.py), buffered park bbox | 2026-11-30 | EPSG:4326 | highway/waterway/amenity/entrance/etc. |
| osm_buildings.gpkg | OSM (Overpass via osmnx, or Geofabrik extract via 01d_osm_from_extract.py), building=* | 2026-11-30 | EPSG:4326 | footprints only; heights assumed |
| naip_rgbn.tif | USGS NAIPImagery ImageServer exportImage (RGB+NIR), pixel-aligned to DEM grid | 2026-11-25 | EPSG:26910 | acquisition 2023-05-27/28, 0.6 m, USDA-FSA-APFO (resampled to 1 m) |

## Roads (TIGERweb)
- Census TIGERweb Transportation MapServer layer 8 (Local Roads), retrieved 2026-11-25, requested in EPSG:26910; 136 features over the DEM extent. Used for road geometry/names when OSM (Overpass) is unreachable. Names abbreviations expanded in 03_vectors.py.

## OSM (Geofabrik extract)
- Geofabrik norcal-latest.osm.pbf (OSM data, ODbL), retrieved 2026-11-30; clipped to park bbox + 340 m buffer. Wrote osm_features.gpkg (EPSG:4326: 299 lines, 73 points) and osm_buildings.gpkg (2272 footprints). Used because the public Overpass servers were at capacity; the .pbf itself was deleted after clipping.

## Added streams (Madera area)
- Two extra streams (`drainages.extra_channels` in config.yaml: seeded on lidar flow lines chan_044 and chan_032) were added at the map owner's request. They are derived from the 3DEP 1 m DEM flow routing only; they are **not** in OSM or the Trail Trekkers map.

## Trail names
- El Cerrito Trail Trekkers, "A Map of El Cerrito Public Paths, Trails and Stairways" (© 2019, printed 2019-12-23), downloaded 2026-11-30 from irp.cdn-website.com (`ec-trail-trekkers-map-24lr.pdf`, 2.4 MB; not kept in the project). Official Hillside Natural Area names and numbers 19-34; cross-reference in `data/trail_names_crossref.md`. Later city renamings (Castro, Peralta, Chochenyo) supplied by the map owner.
