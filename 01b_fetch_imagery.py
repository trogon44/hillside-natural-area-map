#!/usr/bin/env python3
"""USGS-served NAIP (RGB+NIR), exported pixel-aligned to the DEM grid. Idempotent."""
import datetime as dt, io
import numpy as np, rasterio, requests
from rasterio.transform import Affine
from common import *

out = ROOT / "data/raw/naip_rgbn.tif"
SVC = "https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPImagery/ImageServer"
with rasterio.open(ROOT / "data/raw/dem_1m_clip.tif") as ds:
    b, shape, tr, crs = ds.bounds, ds.shape, ds.transform, ds.crs
if not out.exists():
    r = requests.get(f"{SVC}/exportImage", params=dict(bbox=f"{b.left},{b.bottom},{b.right},{b.top}", bboxSR=26910, imageSR=26910,
        size=f"{shape[1]},{shape[0]}", format="tiff", f="json", bandIds="0,1,2,3", interpolation="RSP_BilinearInterpolation"), timeout=120)
    r.raise_for_status(); href = r.json()["href"]
    data = requests.get(href, timeout=300); data.raise_for_status()
    with rasterio.open(io.BytesIO(data.content)) as src:
        arr = src.read(); print("NAIP", arr.shape, arr.dtype, "src crs", src.crs)
    with rasterio.open(out, "w", driver="GTiff", height=shape[0], width=shape[1], count=4, dtype=arr.dtype,
                       crs=crs, transform=tr, compress="deflate") as o:
        o.write(arr)
src = ROOT / "data/SOURCES.md"
line = f"| naip_rgbn.tif | USGS NAIPImagery ImageServer exportImage (RGB+NIR), pixel-aligned to DEM grid | {dt.date.today().isoformat()} | EPSG:26910 | acquisition 2023-05-27/28, 0.6 m, USDA-FSA-APFO (resampled to 1 m) |\n"
_t = src.read_text()
if "naip_rgbn" not in _t: src.write_text(_t.replace("\n\n## ", "\n" + line.rstrip("\n") + "\n\n## ", 1) if "\n\n## " in _t else _t + line)
