#!/usr/bin/env python3
"""Cartoon-style layered SVG. Terrain = flat-colour vector shapes + cel shading + fall-line hachures (no contours shown).
Writes build/hillside_base.svg (satellite layer hidden) and build/hillside_satellite_overlay.svg (satellite shown at 55%)."""
import base64, io, pickle, csv, html
import numpy as np
from PIL import Image
from contourpy import contour_generator, FillType
from scipy.ndimage import gaussian_filter
import shapely
from common import *

R = np.load(BUILD / "screen_raster.npz"); X0, Y0, wm, hm, s = R["extent"]; YMAX = Y0 + hm - 3 / s
O = pickle.load(open(BUILD / "occluded.pkl", "rb")); ORG = pickle.load(open(BUILD / "organic.pkl", "rb"))
P, bearing = projector(park_geom()); dem = Dem()
nz = lambda a: np.nan_to_num(a)
keep_f = nz(R["fade"]); rows, cols = np.nonzero(keep_f > .02); pad = 12
r0, r1 = max(rows.min() - pad, 0), min(rows.max() + pad, keep_f.shape[0]); c0, c1 = max(cols.min() - pad, 0), min(cols.max() + pad, keep_f.shape[1])
crop = lambda a: nz(a)[r0:r1, c0:c1]
fade, inside, forest, hsh = crop(R["fade"]), crop(R["inside"]), crop(R["forest"]), crop(R["hillshade"])
keep = (fade > .02).astype(float)
VH, VW = keep.shape
tx = lambda x: (x - X0) * s - c0; ty = lambda y: (YMAX - y) * s - r0
e = lambda t: html.escape(str(t), quote=True)

def mask_path(z, tol=0.8, min_area=40):
    z = np.pad(z, 1); cg = contour_generator(np.arange(z.shape[1]) - 1, np.arange(z.shape[0]) - 1, z, fill_type=FillType.OuterOffset)
    pts, offs = cg.filled(0.5, 9.0); parts = []
    for Pp, Oo in zip(pts, offs):
        for a, b in zip(Oo[:-1], Oo[1:]):
            ring = Pp[a:b]
            if len(ring) < 4: continue
            area = .5 * abs(np.dot(ring[:, 0], np.roll(ring[:, 1], -1)) - np.dot(ring[:, 1], np.roll(ring[:, 0], -1)))
            if area < min_area: continue
            c = np.array(shapely.LineString(ring).simplify(tol).coords)
            parts.append("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in c) + "Z")
    return " ".join(parts)
G = lambda a, sg: gaussian_filter(a, sg)
keep_s = G(keep, 1.6); in_s = np.minimum(G(inside, 1.6), keep_s)
forest_s = np.minimum(G(forest, 3.0), in_s)
st = cfg["style"]; t = st["tones"]
ref = np.where(in_s > .5, gaussian_filter(hsh, 3.5), gaussian_filter(hsh, 10)); sel = (inside > .5) & (keep > .5)
q = lambda v: np.quantile(ref[sel], v)
band = lambda ind: np.minimum(G(ind.astype(float), 2.5), keep_s)
dark2, dark1, light = band(ref < q(t["dark2_q"])), band(ref < q(t["dark1_q"])), band(ref > q(t["light_q"]))

keep_b = keep_s > .5 if False else (G(fade, 1.0) > .02)
def runs(xy, minpts=2):
    """Split an svg-space polyline into runs lying inside the kept terrain."""
    ix = np.clip(xy[:, 0].astype(int), 0, VW - 1); iy = np.clip(xy[:, 1].astype(int), 0, VH - 1); f = keep_b[iy, ix]; out = []; i = 0
    while i < len(f):
        if not f[i]: i += 1; continue
        j = i
        while j + 1 < len(f) and f[j + 1]: j += 1
        if j - i + 1 >= minpts: out.append(xy[i:j + 1])
        i = j + 1
    return out
sv = lambda xy: np.c_[(xy[:, 0] - X0) * s - c0, (YMAX - xy[:, 1]) * s - r0]          # screen metres -> svg px
pd_ = lambda xy: "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in xy)
forest_out = np.minimum(G(forest * (inside < .5), 4.0), keep_s)
PAL = dict(out_open="#f0e8c8", out_forest="#c9dcb9", out_edge="#bfb184", in_open="#e4d27e", in_forest="#79b45f")
L = {}
L["terrain_base"] = [
    f'<path id="outside_open_ground" d="{mask_path(keep_s)}" fill="{PAL["out_open"]}" fill-rule="evenodd"/>',
    f'<path id="outside_forest_ground" d="{mask_path(forest_out)}" fill="{PAL["out_forest"]}" fill-rule="evenodd"/>',
    f'<path id="park_open_grass" d="{mask_path(in_s)}" fill="{PAL["in_open"]}" fill-rule="evenodd"/>',
    f'<path id="park_forest_floor" d="{mask_path(forest_s)}" fill="{PAL["in_forest"]}" fill-rule="evenodd"/>']
outm = np.minimum(1 - in_s, keep_s)          # outside-park side of the same 0.5 iso-line
sh = lambda ind, side: mask_path(np.minimum(ind, in_s) if side else np.minimum(ind, outm))
L["terrain_shading"] = [
    f'<path id="shade_dark_1_outside" d="{sh(dark1, 0)}" fill="#3a3320" fill-opacity="0.07" fill-rule="evenodd"/>',
    f'<path id="shade_dark_2_outside" d="{sh(dark2, 0)}" fill="#3a3320" fill-opacity="0.09" fill-rule="evenodd"/>',
    f'<path id="shade_dark_1_park" d="{sh(dark1, 1)}" fill="#1b2a14" fill-opacity="0.24" fill-rule="evenodd"/>',
    f'<path id="shade_dark_2_park" d="{sh(dark2, 1)}" fill="#1b2a14" fill-opacity="0.26" stroke="#1b2a14" stroke-opacity="0.25" stroke-width="0.6" fill-rule="evenodd"/>',
    f'<path id="highlight_park" d="{sh(light, 1)}" fill="#fffbe0" fill-opacity="0.3" fill-rule="evenodd"/>',
    f'<path id="highlight_outside" d="{sh(light, 0)}" fill="#ffffff" fill-opacity="0.18" fill-rule="evenodd"/>']
hpath = lambda h: pd_(np.c_[[tx(x) for x, y in h["xy"]], [ty(y) for x, y in h["xy"]]])
# satellite reference raster (cropped), hidden by default
rgb = np.dstack([crop(R[k]) for k in "RGB"]).clip(0, 255).astype(np.uint8)
alpha = (keep_s > .5).astype(np.uint8) * 255
buf = io.BytesIO(); Image.fromarray(np.dstack([rgb, alpha])).save(buf, "PNG", optimize=True); b64 = base64.b64encode(buf.getvalue()).decode()
Image.fromarray(np.dstack([rgb, alpha])).save(BUILD / "satellite_oblique.png")
L["satellite_reference"] = [f'<image id="satellite_img" x="0" y="0" width="{VW}" height="{VH}" xlink:href="data:image/png;base64,{b64}"/>']
# fine contours (visible runs, trimmed to kept terrain); drawn under trees
cidx = {}; 
for _, r in O["contours"].iterrows():
    for run in runs(sv(np.array(r.geometry.coords))): cidx.setdefault((r.level, bool(r["index"])), []).append(pd_(run))
L["contours"] = [f'<path id="contour_{int(lev):04d}" d="{" ".join(ds_)}" fill="none" stroke="#9c7c4c" stroke-opacity="{.7 if idx else .5}" stroke-width="{.85 if idx else .45}" stroke-linejoin="round"/>' for (lev, idx), ds_ in sorted(cidx.items())]
# roads (casing then fill) + road names
RW = {"service": (7.0, 5.0), "residential": (10.0, 7.6), "unclassified": (10.5, 8.0), "tertiary": (12.0, 9.2), "secondary": (13.0, 10.0)}   # all wider than trails (5.4 / 3)
cas, fil, rlabels = [], [], {}
for hw, (wc, wf) in RW.items():
    sub = O["roads"][O["roads"].highway == hw]; dd = []
    for _, r in sub.iterrows():
        for run in runs(sv(np.array(r.geometry.coords)), 3):
            dd.append(pd_(run))
            if r["name"]: rlabels.setdefault(r["name"], []).append(run)
    if dd:
        cas.append(f'<path id="road_casing_{hw}" d="{" ".join(dd)}" fill="none" stroke="#a89a76" stroke-width="{wc}" stroke-linecap="round" stroke-linejoin="round"/>')
        fil.append(f'<path id="road_fill_{hw}" d="{" ".join(dd)}" fill="none" stroke="#fffdf2" stroke-width="{wf}" stroke-linecap="round" stroke-linejoin="round"/>')
L["roads"] = cas + fil
L["road_labels"] = []
from shapely.ops import linemerge, nearest_points
from shapely.geometry import LineString as _LS, MultiLineString as _MLS, Point as _Pt
def halo_label(lid, transform, attrs, txt, fill, halo, sw):
    """Label with a halo as TWO texts (halo stroke underneath, plain fill on top): Illustrator ignores paint-order, which made the thick stroke cover the fill."""
    base = f'transform="{transform}" {attrs}'
    return (f'<g id="{lid}"><text id="{lid}_halo" {base} fill="none" stroke="{halo}" stroke-width="{sw}" stroke-linejoin="round" stroke-linecap="round">{txt}</text>'
            f'<text id="{lid}_text" {base} fill="{fill}">{txt}</text></g>')
def road_label(nm, run, k, tag=""):
    ln = np.hypot(*np.diff(run, axis=0).T); cum = np.r_[0, np.cumsum(ln)]
    mid = np.searchsorted(cum, cum[-1] / 2); a, b = run[max(mid - 4, 0)], run[min(mid + 4, len(run) - 1)]
    ang = np.degrees(np.arctan2(b[1] - a[1], b[0] - a[0])); ang = ang - 180 if ang > 90 else ang + 180 if ang < -90 else ang
    m_ = run[mid]
    return m_, halo_label(f"roadname_{k:02d}{tag}", f"translate({m_[0]:.1f},{m_[1]:.1f}) rotate({ang:.1f})", 'dy="3.4" text-anchor="middle" font-family="Trebuchet MS, Verdana, sans-serif" font-size="10"', e(nm), "#5b4b2c", "#fffdf2", 3)
merged, placed = {}, []
for k, (nm, rs) in enumerate(sorted(rlabels.items())):
    ml = linemerge(_MLS([r[:, :2] for r in rs if len(r) > 1]))                  # join the street's separate pieces so short segments can still carry a name
    parts = list(ml.geoms) if ml.geom_type == "MultiLineString" else [ml]; merged[nm] = parts
    run = np.array(max(parts, key=lambda g: g.length).coords)
    if _LS(run).length < len(nm) * 6.6 + 12: continue
    m_, svg_ = road_label(nm, run, k); L["road_labels"].append(svg_); placed.append(m_)
# repeat "Navellier Street" beside each trail access point on it (the trails are known by the street)
if "Navellier Street" in merged:
    nk = sorted(rlabels).index("Navellier Street"); line = _MLS(merged["Navellier Street"]); n_extra = 0
    for _, tr in O["trails"].iterrows():
        c = np.array(tr.geometry.coords)[:, :2]
        for end in (c[0], c[-1]):
            p = _Pt(tx(end[0]), ty(end[1]))
            dd_ = p.distance(line)
            if dd_ > 60: continue
            nearest = nearest_points(line, p)[0]; seg = max(merged["Navellier Street"], key=lambda g: g.distance(nearest) * -1)
            s0 = seg.project(nearest); half = len("Navellier Street") * 3.4
            if seg.length < 2 * half + 4: continue
            for shift in (-1, 1):                                                  # slide along the street so the label sits beside, not on, the trail end
                sp = float(np.clip(s0 + shift * (half + 16), half + 2, seg.length - half - 2)); q = seg.interpolate(sp)
                if all(np.hypot(q.x - m[0], q.y - m[1]) > 85 for m in placed):
                    pts = np.array([seg.interpolate(d).coords[0] for d in np.linspace(sp - half, sp + half, 9)])
                    m_, svg_ = road_label("Navellier Street", pts, nk, f"_access{n_extra}"); L["road_labels"].append(svg_); placed.append(m_); n_extra += 1; break
    print("Navellier Street repeated", n_extra, "times near trail access points")
# houses, far to near
PALR = ["#8f8b86", "#7c7167", "#a09384", "#6f6a66", "#9a8d7c", "#867a6c"]; HOU = pickle.load(open(BUILD / "houses.pkl", "rb")); L["houses"] = []
for h in sorted(HOU, key=lambda r: -r["depth"]):
    cx_, cy_ = sv(np.array([h["c"]]))[0]
    if not keep_b[int(np.clip(cy_, 0, VH - 1)), int(np.clip(cx_, 0, VW - 1))]: continue
    L["houses"].append(f'<g class="house"><path d="{pd_(sv(h["walls"]))}Z" fill="#e9e4d7" stroke="#5f5648" stroke-width=".6" stroke-linejoin="round"/><path d="{pd_(sv(h["roof"]))}Z" fill="{PALR[h["pal"] % len(PALR)]}" stroke="#463d32" stroke-width=".6" stroke-linejoin="round"/></g>')
# park boundary (visible runs)
L["park_boundary"] = [f'<path id="boundary_{i}" d="{hpath(dict(xy=np.array(g.coords)))}" fill="none" stroke="#1f5a30" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>' for i, g in enumerate(O["boundary"].geometry)]
# hydrology: the selected main drainages, continued through the surrounding area (trimmed to kept terrain)
L["hydrology"] = []
for did, grp in O["drainages"].groupby("drain_id"):
    body = []
    for _, r in grp.iterrows():
        dash = "" if r.visible else ' stroke-dasharray="1 3.5"'
        for run in runs(sv(np.array(r.geometry.coords))):
            d = pd_(run)
            body.append(f'<path d="{d}" fill="none" stroke="#2a73b0" stroke-width="4.1" stroke-linecap="round" stroke-linejoin="round"{dash}/><path d="{d}" fill="none" stroke="#8fd6f7" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"{dash}/>')
    L["hydrology"].append(f'<g id="{did}" data-area="{grp.area.iloc[0]}">' + "".join(body) + "</g>")
# trees: symbols + instances, far to near
defs = '''<defs>
<g id="tree_round"><ellipse cx="1.2" cy="0" rx="5.5" ry="2" fill="#000" fill-opacity=".2"/><rect x="-1.1" y="-6" width="2.2" height="6" fill="#6b4423"/><circle cx="0" cy="-10.5" r="6.4" fill="#2f7a3a" stroke="#163f1d" stroke-width=".9"/><circle cx="-1.3" cy="-11.8" r="4.7" fill="#4fae52"/><circle cx="-2.3" cy="-12.8" r="1.8" fill="#8fd47a"/></g>
<g id="tree_tall"><ellipse cx="1.2" cy="0" rx="4.8" ry="1.8" fill="#000" fill-opacity=".2"/><rect x="-1" y="-5" width="2" height="5" fill="#6b4423"/><ellipse cx="0" cy="-11.5" rx="4.9" ry="8" fill="#2a7237" stroke="#163f1d" stroke-width=".9"/><ellipse cx="-1.2" cy="-13" rx="3.4" ry="5.8" fill="#47a04e"/><ellipse cx="-2" cy="-15" rx="1.4" ry="2.4" fill="#86cd74"/></g>
<g id="tree_small"><ellipse cx="1" cy="0" rx="4.2" ry="1.6" fill="#000" fill-opacity=".2"/><rect x="-.9" y="-4.5" width="1.8" height="4.5" fill="#6b4423"/><circle cx="0" cy="-8.5" r="5" fill="#35843f" stroke="#163f1d" stroke-width=".9"/><circle cx="-1.1" cy="-9.6" r="3.5" fill="#58b85a"/></g>
</defs>'''
T = ORG["trees"]; o = np.argsort(-T["depth"]); names = ["tree_round", "tree_tall", "tree_small"]
L["trees"] = [f'<use xlink:href="#{names[T["variant"][i]]}" transform="translate({tx(T["x"][i]):.1f},{ty(T["y"][i]):.1f}) scale({T["size"][i]:.2f})"/>' for i in o]
# trails: cartoon cream path with dark outline; hidden runs dashed
L["trails"] = []; L["labels"] = []; tcas, tfil = [], []; RL = {str(n) for n in cfg["trails"].get("road_like", [])}
for tid, grp in O["trails"].groupby("trail_id"):
    nm = grp["name"].iloc[0]; bc, bf = [], []; tno = str(grp.trail_no.iloc[0]) if "trail_no" in grp else ""; rl = tno in RL
    wc, wf = (7.4, 4.8) if rl else (5.4, 3)                 # fire-road-like trails are drawn a little wider
    for _, r in grp.iterrows():
        d = hpath(dict(xy=np.array(r.geometry.coords))); dash = "" if r.visible else ' stroke-dasharray="6 4"'
        bc.append(f'<path d="{d}" fill="none" stroke="#4a2c14" stroke-width="{wc}" stroke-linecap="round" stroke-linejoin="round"{dash}/>')
        bf.append(f'<path d="{d}" fill="none" stroke="#fbe9b7" stroke-width="{wf}" stroke-linecap="round" stroke-linejoin="round"{dash}/>')
        if rl: bf.append(f'<path d="{d}" fill="none" stroke="#a9834a" stroke-opacity=".55" stroke-width=".8" stroke-linecap="round" stroke-linejoin="round"/>')
    meta = f'data-name="{e(nm)}" data-trail-no="{e(tno)}" data-class="{"fire-road" if rl else "trail"}" data-highway="{e(grp.highway.iloc[0])}"'
    tcas.append(f'<g id="{tid}_casing" {meta}>' + "".join(bc) + "</g>"); tfil.append(f'<g id="{tid}" {meta}>' + "".join(bf) + "</g>")
    if nm:
        g = grp.loc[grp.length.idxmax()].geometry; Ln = g.length; best = None
        for f in np.linspace(.3, .7, 9):                      # flattest stretch near the middle reads best
            h = min(Ln * .12, 22.0)
            pa, pb, pm = (np.array(g.interpolate(q).coords[0][:2]) for q in (max(f * Ln - h, 0), min(f * Ln + h, Ln), f * Ln))
            pa2, pm2 = np.array(g.interpolate(max(f * Ln - h, 0) + h / 2).coords[0][:2]), pm
            a1 = np.arctan2(*(pm - pa)[::-1]); a2 = np.arctan2(*(pb - pm)[::-1]); bend = abs(np.angle(np.exp(1j * (a2 - a1))))
            if best is None or bend < best[0]: best = (bend, pa, pb, pm)
        _, pa, pb, pm = best; dx, dy = tx(pb[0]) - tx(pa[0]), ty(pb[1]) - ty(pa[1]); ang = np.degrees(np.arctan2(dy, dx))
        ang = ang - 180 if ang > 90 else ang + 180 if ang < -90 else ang
        L["labels"].append(halo_label(f"label_{tid}", f"translate({tx(pm[0]):.1f},{ty(pm[1]):.1f}) rotate({ang:.1f})", 'dy="-6" text-anchor="middle" font-family="Trebuchet MS, Verdana, sans-serif" font-weight="bold" font-size="9.5"', e(nm), "#3a2410", "#fffbe8", 3))
# casings of every trail first, fills on top, so junctions read as one uninterrupted path
L["trails"] = ['<g id="trail_casings">' + "".join(tcas) + '</g>', '<g id="trail_fills">' + "".join(tfil) + '</g>']
col = {"gate": "#e63946", "viewpoint": "#d63ac0", "bench": "#a9713a", "street_access_candidate": "#3fbf57"}
L["access_points"] = [f'<circle id="{r.access_id}" data-kind="{r.kind}" data-source="{r.source}" data-name="{e(r["name"])}" cx="{tx(r.geometry.x):.1f}" cy="{ty(r.geometry.y):.1f}" r="5.5" fill="{col[r.kind]}" stroke="#fff" stroke-width="2"/><circle cx="{tx(r.geometry.x):.1f}" cy="{ty(r.geometry.y):.1f}" r="6.8" fill="none" stroke="#2b1a0a" stroke-width="1.2"/>' for _, r in O["access"].iterrows()]
STUB = 70; L["callout_anchors"] = []
for row in csv.DictReader(open(ROOT / "callouts.csv")):
    Ec, Nc = float(row["E"]), float(row["N"]); sx_, sy_, _ = P(Ec, Nc, dem.sample(Ec, Nc)[0]); x, y = tx(float(sx_)), ty(float(sy_))
    L["callout_anchors"].append(f'<g id="{e(row["id"])}" data-name="{e(row["name"])}" data-notes="{e(row["notes"])}"><line x1="{x:.1f}" y1="{y:.1f}" x2="{x:.1f}" y2="{y - STUB:.1f}" stroke="#2b1a0a" stroke-width="1.3"/><circle cx="{x:.1f}" cy="{y:.1f}" r="3.8" fill="#fff" stroke="#2b1a0a" stroke-width="1.6"/><circle cx="{x:.1f}" cy="{y - STUB:.1f}" r="9" fill="#fff" fill-opacity="0.55" stroke="#2b1a0a" stroke-width="1" stroke-dasharray="2 2"/></g>')
n = O["north_dir"]; ang = np.degrees(np.arctan2(n[0], n[1])); cxp, cyp = 140, VH - 78
L["compass"] = [f'<g id="compass_rose" transform="translate({cxp},{cyp}) scale(1.4)"><circle r="38" fill="#fbe9b7" fill-opacity=".85" stroke="#4a2c14" stroke-width="2"/><g transform="rotate({ang:.1f})"><path d="M0,-50 L-12,0 L0,-13.5 Z" fill="#d62828"/><path d="M0,-50 L12,0 L0,-13.5 Z" fill="#8c1c1c"/><path d="M0,-50 L12,0 L0,-13.5 L-12,0 Z" fill="none" stroke="#4a2c14" stroke-width="1.6" stroke-linejoin="round"/><text y="-58" text-anchor="middle" font-size="20" font-weight="bold" font-family="Trebuchet MS, sans-serif" fill="#4a2c14">N</text></g></g>']

gray = (np.clip(G(fade, 1.5), 0, 1) * 255).astype(np.uint8); mb = io.BytesIO(); Image.fromarray(gray, "L").save(mb, "PNG", optimize=True)
defs += f'<defs><mask id="edge_fade" maskUnits="userSpaceOnUse" x="0" y="0" width="{VW}" height="{VH}"><image x="0" y="0" width="{VW}" height="{VH}" xlink:href="data:image/png;base64,{base64.b64encode(mb.getvalue()).decode()}"/></mask></defs>'
MASKED = {"terrain_base", "contours", "roads", "houses", "hydrology", "terrain_shading", "road_labels", "satellite_reference"}
if not cfg["style"]["show_access_points"]: L["access_points"] = []
if not cfg["style"]["show_callouts"]: L["callout_anchors"] = []
# ---- title, and a bottom-right stack: vertical exaggeration, scale bar, data source (kept clear of the map graphics)
TOPM = int(cfg["style"].get("title_margin_px", 0)); FONTF = "Trebuchet MS, Verdana, sans-serif"
L["title"] = [f'<text id="map_title" x="{VW / 2:.0f}" y="{-TOPM + 52}" text-anchor="middle" font-family="{FONTF}" font-weight="bold" font-size="36" fill="#3a2410">{e(cfg["style"].get("title_text", ""))}</text>'] if TOPM else []
SB_M = 200; sbw = SB_M * s                                                     # 1 svg px = 1/s metres along the left-right axis
t = lambda x, y, txt, **k: f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONTF}" fill="#3a2410" ' + " ".join(f'{a.replace("_", "-")}="{b}"' for a, b in k.items()) + f'>{txt}</text>'
SW, SH = int(sbw) + 24, 150                                                    # stack size
solid_ = fade > .35
cands = [(VW - SW - 22, VH - SH - 10), (22, VH - SH - 10)]
sx0, sy0 = min(cands, key=lambda p: int(solid_[int(p[1]) - 6:int(p[1] + SH) + 6, int(p[0]) - 6:int(p[0] + SW) + 6].sum()))
print("info stack at", (round(sx0), round(sy0)), "map pixels under it:", int(solid_[int(sy0) - 6:int(sy0 + SH) + 6, int(sx0) - 6:int(sx0 + SW) + 6].sum()))
seg = sbw / 2
L["scale_bar"] = [
    f'<g id="vertical_exaggeration" transform="translate({sx0:.1f},{sy0:.1f})">' + t(sbw, 14, f'Vertical exaggeration {cfg["projection"]["v_exag"]:g}&#215;', font_size=12, font_weight="bold", text_anchor="end")
    + t(sbw, 30, f'view angle {cfg["projection"]["theta_deg"]:g}&#176; above horizontal', font_size=9, font_style="italic", fill_opacity=".8", text_anchor="end") + '</g>',
    f'<g id="scale_bar" transform="translate({sx0:.1f},{sy0 + 52:.1f})">'
    f'<rect x="0" y="14" width="{seg:.1f}" height="7" fill="#3a2410" stroke="#3a2410" stroke-width="1"/><rect x="{seg:.1f}" y="14" width="{seg:.1f}" height="7" fill="#fff" stroke="#3a2410" stroke-width="1"/>'
    + t(0, 10, "0", font_size=10, text_anchor="middle") + t(seg, 10, f"{SB_M // 2}", font_size=10, text_anchor="middle") + t(sbw, 10, f"{SB_M} m", font_size=10, text_anchor="middle")
    + t(0, 36, "approximate, left to right only", font_size=9, font_style="italic", fill_opacity=".8") + '</g>']
L["credits"] = [f'<g id="data_source" transform="translate({sx0:.1f},{sy0 + 112:.1f})">' + t(0, 12, "Map data &#169; OpenStreetMap contributors", font_size=10, fill_opacity=".9")
                + t(0, 26, "Terrain: USGS 3DEP lidar", font_size=9, font_style="italic", fill_opacity=".8") + '</g>']
# ---- legend (top right, mirrors the key on the left): trail, wide trail, stream, park boundary
LEG_ITEMS = [("Trail", "trail"), ("Wide trail (fire road)", "wide"), ("Stream", "stream"), ("Park boundary", "boundary")]
LEG_EXTRA_ROWS = 1                                                             # room reserved for the private "area to protect" row
rowh_l, sw_w, fs_l, fs_h = 24, 44, 13.4, 19
def text_w(txt, size, path="/System/Library/Fonts/Supplemental/Trebuchet MS.ttf"):
    try:
        from PIL import ImageFont
        return ImageFont.truetype(path, 200).getlength(txt) * size / 200          # measured with the real font where available
    except Exception:
        return 0.55 * size * len(txt)
widest = max(text_w(a, fs_l) for a, _ in LEG_ITEMS)
lw_ = sw_w + 12 + widest
lx1 = sx0 + sbw                              # right edge of the scale bar / exaggeration note: the legend's longest label ends here
lx0 = lx1 - lw_
lhead_top = -int(cfg["style"].get("title_margin_px", 0)) + 52 + 8 - 10; lhy = lhead_top + 14; lrow0 = lhy + 34
print("legend overlap with map pixels:", int((fade > .35)[max(int(lhead_top), 0):int(lrow0 + (len(LEG_ITEMS) + LEG_EXTRA_ROWS) * rowh_l), int(lx0) - 8:int(lx1) + 8].sum()))
def swatch(kind, x, y):
    x2 = x + sw_w
    if kind == "trail": return f'<path d="M{x},{y} L{x2},{y}" stroke="#4a2c14" stroke-width="5.4" stroke-linecap="butt"/><path d="M{x},{y} L{x2},{y}" stroke="#fbe9b7" stroke-width="3" stroke-linecap="butt"/>'
    if kind == "wide": return (f'<path d="M{x},{y} L{x2},{y}" stroke="#4a2c14" stroke-width="7.4" stroke-linecap="butt"/><path d="M{x},{y} L{x2},{y}" stroke="#fbe9b7" stroke-width="4.8" stroke-linecap="butt"/>'
                               f'<path d="M{x},{y} L{x2},{y}" stroke="#a9834a" stroke-opacity=".55" stroke-width=".8" stroke-linecap="butt"/>')
    if kind == "stream": return f'<path d="M{x},{y} L{x2},{y}" stroke="#2a73b0" stroke-width="4.1" stroke-linecap="butt"/><path d="M{x},{y} L{x2},{y}" stroke="#8fd6f7" stroke-width="2.4" stroke-linecap="butt"/>'
    if kind == "boundary": return f'<path d="M{x},{y} L{x2},{y}" stroke="#1f5a30" stroke-width="3" stroke-linecap="butt"/>'
leg = [f'<text x="{lx0 + sw_w + 7:.1f}" y="{lhy:.1f}" text-anchor="middle" font-family="{FONTF}" font-weight="bold" font-size="{fs_h}" fill="#000000">Legend</text>',
       f'<line x1="{lx0 + sw_w + 7 - 0.58 * fs_h * 6 / 2:.1f}" y1="{lhy + 6:.1f}" x2="{lx0 + sw_w + 7 + 0.58 * fs_h * 6 / 2:.1f}" y2="{lhy + 6:.1f}" stroke="#000000" stroke-width="1.4"/>']
for k_, (lab, kind) in enumerate(LEG_ITEMS):
    yy = lrow0 + k_ * rowh_l
    leg.append(f'<g id="legend_{kind}" fill="none">' + swatch(kind, lx0 + 2, yy) + f'</g><text x="{lx0 + sw_w + 12:.1f}" y="{yy + fs_l * .34:.1f}" font-family="{FONTF}" font-size="{fs_l}" fill="#000000">{lab}</text>')
L["legend"] = leg
import json; (BUILD / "legend_geom.json").write_text(json.dumps(dict(x0=lx0, x1=lx1, sw_w=sw_w, row0=lrow0, rowh=rowh_l, n=len(LEG_ITEMS), fs=fs_l, font=FONTF)))
order = ["terrain_base", "terrain_shading", "park_boundary", "contours", "hydrology", "trails", "roads", "houses", "trees", "satellite_reference", "road_labels", "labels", "access_points", "callout_anchors", "compass", "credits", "scale_bar", "title", "legend"]
def build(sat_on):
    out = []
    for k in order:
        style = ""
        if k == "satellite_reference" and not sat_on: style = ' style="display:none"'
        if k == "satellite_reference" and sat_on: style = ' opacity="0.55"'
        if k in MASKED: style += ' mask="url(#edge_fade)"'
        out.append(f'<g id="{k}" inkscape:groupmode="layer" inkscape:label="{k}"{style}>' + "\n".join(L[k]) + "</g>")
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
            f'width="{VW}" height="{VH + TOPM}" viewBox="0 {-TOPM} {VW} {VH + TOPM}">\n{defs}\n' + "\n".join(out) + "\n</svg>\n")
(BUILD / "hillside_base.svg").write_text(build(False)); (BUILD / "hillside_satellite_overlay.svg").write_text(build(True))
import os
print(f"wrote hillside_base.svg ({os.path.getsize(BUILD/'hillside_base.svg')/1e6:.1f} MB), {VW}x{VH}; layers: {', '.join(order)}")
