#!/usr/bin/env python3
"""Quick PNG preview of the occluded, projected scene."""
import pickle, sys
import numpy as np, matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from common import *

R = np.load(BUILD / "screen_raster.npz"); xmin, ymin, wm, hm, s = R["extent"]; O = pickle.load(open(BUILD / "occluded.pkl", "rb"))
fig, ax = plt.subplots(figsize=(15, 15 * hm / wm))
ax.imshow(R["hillshade"], extent=(xmin, xmin + wm, ymin, ymin + hm), cmap="gray", vmin=0, vmax=1, interpolation="bilinear")
def lines(g, **kw):
    for geom in g.geometry: ax.plot(*geom.xy, **kw)
c = O["contours"]; lines(c[~c["index"]], color="#7a5230", lw=.35, alpha=.6); lines(c[c["index"]], color="#7a5230", lw=.8, alpha=.8)
h = O["channels"]
for _, r in h.iterrows():
    ax.plot(*r.geometry.xy, color="#2a7fd4", lw=0.8 + min(r.acc_m2 / 20000, 2.5), alpha=.9 if r.visible else .3, ls="-" if r.visible else ":")
t = O["trails"]
for _, r in t.iterrows():
    x, y = r.geometry.xy
    if r.visible: ax.plot(x, y, color="k", lw=3.6, solid_capstyle="round"); ax.plot(x, y, color="#ff8c00", lw=2, solid_capstyle="round")
    else: ax.plot(x, y, color="#ff8c00", lw=1.6, ls=(0, (3, 2)), alpha=.9)
for ring in O["boundary"].geometry: ax.plot(*ring.xy, "c--", lw=.8)
a = O["access"]; col = {"gate": "red", "viewpoint": "magenta", "bench": "brown", "street_access_candidate": "lime"}
for _, r in a.iterrows(): ax.plot(r.geometry.x, r.geometry.y, "o", ms=7, mfc=col[r.kind], mec="k", alpha=1 if r.visible else .4)
for (nm, g) in t[t.named].groupby("name"):
    m = g.loc[g.length.idxmax()].geometry.interpolate(.5, normalized=True); ax.text(m.x, m.y + 8, nm, fontsize=7, color="k", ha="center", bbox=dict(fc="w", alpha=.6, lw=0, pad=.5))
n = O["north_dir"]; x0, y0 = xmin + 80, ymin + 80
ax.annotate("N", xy=(x0 + 80 * n[0], y0 + 80 * n[1]), xytext=(x0, y0), arrowprops=dict(arrowstyle="->", lw=2, color="r"), color="r", fontsize=14)
ax.set_aspect("equal"); ax.axis("off")
fig.savefig(BUILD / "hillside_preview.png", dpi=90, bbox_inches="tight"); print("wrote build/hillside_preview.png")
