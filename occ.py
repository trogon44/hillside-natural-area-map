"""Depth-buffer visibility lookup shared by 05_occlude and 05b_organic."""
import numpy as np
from scipy.ndimage import median_filter
from common import BUILD, cfg

_R = np.load(BUILD / "screen_raster.npz")
depth = _R["depth"]; xmin, ymin, wm, hm, s = _R["extent"]; ymax = ymin + hm - 3 / s
H, W = depth.shape

def to_px(xy):
    return (np.clip(((xy[:, 0] - xmin) * s).astype(int), 0, W - 1), np.clip(((ymax - xy[:, 1]) * s).astype(int), 0, H - 1))

def vis_flags(xy, d, smooth=True, tol=None):
    tol = cfg["occlusion"]["tol_m"] if tol is None else tol
    ix, iy = to_px(xy); best = np.full(len(d), -np.inf)
    for dx in (-1, 0, 1):          # lenient: farthest surface depth in the 3x3 neighbourhood
        for dy in (-1, 0, 1):
            b = depth[np.clip(iy + dy, 0, H - 1), np.clip(ix + dx, 0, W - 1)]
            best = np.fmax(best, np.where(np.isnan(b), np.inf, b))
    f = d <= best + tol
    if smooth and len(f) >= 5: f = median_filter(f.astype(np.uint8), size=5, mode="nearest").astype(bool)
    return f
