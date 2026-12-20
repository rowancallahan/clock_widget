"""Scene surfaces that get computed maps. Hotspots are in object-local *bbox-normalised* coordinates (0..1 per axis of the object's
bounding box, so they transfer from the proxy box to the real mesh); radii in metres. screen_px = longest on-screen extent in the
2880x1864 final (ESTIMATES for LAYOUT=headon2 - refine with the camera solve); pack = UV-atlas dilution (box atlas ~3).
Meshes: out/meshes/<name>.npz (from export_meshes.py, real scene geometry + UVs) if present, else a proxy box of `proxy` size.
"""
TARGETS = [
    dict(name="chair_arm", kind="varnish", proxy=(0.50, 0.06, 0.035), screen_px=900, pack=3,
         hot=[dict(p0=(0.55, 0.5, 1.0), p1=(0.95, 0.5, 1.0), r=0.035)], dust=1.0, craze=0.5, fade=1.0),
    dict(name="chair_toprail", kind="varnish", proxy=(0.46, 0.09, 0.03), screen_px=700, pack=3,
         hot=[dict(p0=(0.2, 1.0, 0.7), p1=(0.8, 1.0, 0.7), r=0.04)], dust=1.0, craze=0.4, fade=1.0),
    dict(name="desk_top", kind="varnish", proxy=(1.40, 0.70, 0.04), screen_px=2400, pack=2,
         hot=[dict(p0=(0.15, 0.02, 1.0), p1=(0.85, 0.02, 1.0), r=0.06, w=0.8), dict(p0=(0.5, 0.4, 1.0), r=0.12, w=0.6)],
         dust=1.0, craze=0.8, fade=1.0, ring=dict(center=(0.62, 0.45), radius_mm=36.0)),
    dict(name="clock_door", kind="brass", proxy=(0.26, 0.012, 0.42), screen_px=1400, pack=3,
         hot=[dict(p0=(0.85, 0.0, 0.5), r=0.03, w=1.0)], dust=0.6, fp=5),
    dict(name="clock_glass", kind="glass", proxy=(0.22, 0.004, 0.36), screen_px=1300, pack=3,
         hot=[dict(p0=(0.8, 0.0, 0.5), r=0.05, w=1.0)], dust=0.8, fp=7),
    dict(name="drawer_pull", kind="brass", proxy=(0.10, 0.02, 0.02), screen_px=260, pack=3,
         hot=[dict(p0=(0.5, 0.0, 0.5), r=0.02, w=1.0)], dust=0.3, fp=2),
    dict(name="book_spine", kind="leather", proxy=(0.04, 0.21, 0.15), screen_px=420, pack=3,
         hot=[dict(p0=(0.5, 0.0, 0.7), r=0.02, w=0.7)], dust=0.9, craze=1.0),
]
