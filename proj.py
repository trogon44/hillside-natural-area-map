"""Shared oblique-orthographic projection. View bearing = compass direction the camera looks toward."""
import numpy as np

def long_axis_bearing(poly):
    """Bearing (deg clockwise from N, 0..180) of the long side of the min rotated rectangle."""
    c = np.array(poly.minimum_rotated_rectangle.exterior.coords)[:4]
    best = max(((c[i+1]-c[i]) for i in range(3)), key=lambda v: np.hypot(*v))
    return np.degrees(np.arctan2(best[0], best[1])) % 180

def auto_view_bearing(poly):
    """Perpendicular to long axis, choosing the camera-on-west/south side (looking NE/E)."""
    la = long_axis_bearing(poly)
    cands = [(la + 90) % 360, (la - 90) % 360]
    # prefer the look direction closest to bearing 60 (camera from SW)
    return min(cands, key=lambda b: abs((b - 60 + 180) % 360 - 180))

def make_projector(bearing, theta_deg, v_exag, origin, a=None, k=None):
    b = np.radians(bearing); th = np.radians(theta_deg)
    a = np.sin(th) if a is None else a
    k = v_exag * np.cos(th) if k is None else k
    e0, n0 = origin
    def project(E, N, Z):
        dE, dN = np.asarray(E) - e0, np.asarray(N) - n0
        depth = dE*np.sin(b) + dN*np.cos(b)      # increases away from camera
        right = dE*np.cos(b) - dN*np.sin(b)
        return right, a*depth + k*np.asarray(Z), depth
    return project
