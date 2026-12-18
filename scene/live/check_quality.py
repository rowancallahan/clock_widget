# Preview vs final interior (INT_QUALITY): the live layers' screen geometry must not move.
# usage: python check_quality.py dirA dirB   (each holds live_geo.json from geo_live.py and boxes.json from sprites.py BOXES_ONLY=1)
# Asserts: sprite crop boxes and dial box identical; pivots and plane homographies within 1e-3 px; note mesh pixels within 0.5 px.
import sys, json, numpy as np
A, B = ({f: json.load(open(f"{d}/{f}.json")) for f in ("live_geo", "boxes")} for d in sys.argv[1:3])
for k in A["boxes"]["layers"]:
    a, b = A["boxes"]["layers"][k]["box"], B["boxes"]["layers"][k]["box"]; print(f"sprite box {k}: {a} vs {b}"); assert a == b, k
ga, gb = A["live_geo"], B["live_geo"]
assert (ga["W"], ga["H"]) == (gb["W"], gb["H"]) and ga["dial"]["box"] == gb["dial"]["box"], (ga["dial"]["box"], gb["dial"]["box"])
def hpx(Hm, uv): p = np.array(Hm) @ np.array([uv[0], uv[1], 1.0]); return p[:2] / p[2]
for k in list(ga["layers"]) + ["dial"]:
    la, lb = (g["layers"][k] if k != "dial" else g["dial"] for g in (ga, gb))
    d = max(np.abs(hpx(la["H"], uv) - hpx(lb["H"], uv)).max() for uv in ((0, 0), (0.13, 0), (0, 0.13), (-0.1, -0.1)))
    if "pivot" in la: d = max(d, np.abs(np.subtract(la["pivot"], lb["pivot"])).max())
    print(f"{k}: max {d:.2e} px"); assert d < 1e-3, k
qa, qb = ga["notes"]["quads"], gb["notes"]["quads"]; assert sorted(qa) == sorted(qb), (sorted(qa), sorted(qb))
dn = max(np.abs(np.subtract(qa[n]["px"], qb[n]["px"])).max() for n in qa); print(f"notes: {len(qa)} meshes, max {dn:.3f} px"); assert dn < 0.5
print("live geometry identical at both qualities")
