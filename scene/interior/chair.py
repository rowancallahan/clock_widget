"""Piedmont country rush-seated chair ('sedia impagliata') for furniture.py.

Proportions (typical Italian rush chairs; no Piedmont-specific measured drawing was found): seat 45 cm high at the front centre,
44 cm wide at the front legs, 36 cm at the back, 39 cm deep, 92 cm overall. Round turned front legs ending in a knob above the seat,
rear posts that rake 3 deg below the seat and bend back to 11 deg above it (steam-bent), three curved back slats (the top one arched),
round seat rails wrapped by the rush, double front and side rungs, one back rung.
Rush seat (INT_QUALITY=final): ~170 twisted cords in the four-triangle weave. Each cord wraps over its rail and runs perpendicular to
it until it meets the diagonal seam from the corner to the centre, where the four triangles converge; the seat is domed 12 mm.
INT_QUALITY=preview: a domed proxy surface with the same material (tagged proxy=True).
Wear: grime (darker, oilier) where hands hold the post tops and top slat, on the front rungs (feet) and on the front rush edge (legs).
"""
import bpy, math
import numpy as np
from mathutils import Vector
import wood
from wood import block, lathe, sweep

FX, FY, RX, RY = 0.182, 0.202, -0.168, 0.160     # front leg centre x, half-spacing y; rear post centre x (at seat), half-spacing y
LR = 0.018                                         # leg / post radius (36 mm)
ZR, RR = 0.425, 0.011                              # seat-rail axis height and radius
RC, RW_ = 0.0031, 0.0043                           # rush cord half-height, half-width
DOME = 0.012
T3, T11 = math.tan(math.radians(3)), math.tan(math.radians(11))


def _slope(z):
    t = min(1.0, max(0.0, (z - 0.40) / 0.16)); t = t * t * (3 - 2 * t)
    return T3 + (T11 - T3) * t


def post_x(z, n=200):
    """Rear-post centre x at height z (integrated slope, = RX at the seat rail)."""
    a, b = ZR, z; h = (b - a) / n
    return RX - sum(_slope(a + (k + 0.5) * h) for k in range(n)) * h


def _gauss(P, c, s):
    return np.exp(-(((P - np.asarray(c)) / np.asarray(s)) ** 2).sum(1))


def rush_mat():
    m = bpy.data.materials.new("Rush"); m.use_nodes = True
    g = wood.G(m.node_tree); bs = m.node_tree.nodes["Principled BSDF"]
    rnd, gr = g.attr("rand"), g.attr("grime")
    uv = g.n("ShaderNodeUVMap", uv_map="UV").outputs[0]
    fib = g.n("ShaderNodeTexNoise", {"Vector": g.n("ShaderNodeMapping", {"Vector": uv, "Scale": (25.0, 900.0, 1.0)}).outputs[0], "Scale": 1.0, "Detail": 3.0}).outputs["Fac"]
    blot = g.n("ShaderNodeTexNoise", {"Vector": g.n("ShaderNodeNewGeometry").outputs["Position"], "Scale": 30.0, "Detail": 3.0}).outputs["Fac"]
    ramp = g.n("ShaderNodeValToRGB"); g.link(rnd, ramp.inputs[0])         # per strand: straw / olive / tan
    ramp.color_ramp.interpolation = "CONSTANT"
    el = ramp.color_ramp.elements
    el[0].color = (0.40, 0.29, 0.12, 1); el[0].position = 0.0              # aged straw
    el[1].color = (0.33, 0.21, 0.09, 1); el[1].position = 0.70             # honey brown
    el.new(0.40).color = (0.29, 0.27, 0.17, 1)                             # green-grey
    val = g.m("MULTIPLY_ADD", g.m("FRACT", g.m("MULTIPLY", rnd, 7.31)), 0.30, 0.85)   # +-15 % value per strand
    col = g.mul(g.mul(ramp.outputs[0], val), g.m("MULTIPLY_ADD", blot, 0.16, 0.92))
    col = g.mul(col, g.m("MULTIPLY_ADD", fib, 0.3, 0.85))
    ao = g.n("ShaderNodeAmbientOcclusion", {"Distance": 0.006}).outputs["AO"]
    col = g.mix(g.rng(ao, 0.9, 0.4, 0.0, 0.7), col, (0.10, 0.08, 0.06, 1))                # dust and grime packed in the grooves
    col = g.n("ShaderNodeHueSaturation", {"Color": col, "Hue": g.m("MULTIPLY_ADD", g.m("FRACT", g.m("MULTIPLY", rnd, 3.7)), 0.05, 0.475)}).outputs[0]   # per-strand hue drift
    col = g.mix(g.m("MULTIPLY", gr, 0.35), g.mul(col, g.m("MULTIPLY_ADD", gr, -0.25, 1.0)), (0.10, 0.065, 0.03, 1))   # sat-in / leg wear: -25 % value, oily
    g.link(col, bs.inputs["Base Color"])
    g.link(g.m("MULTIPLY_ADD", gr, -0.2, g.m("MULTIPLY_ADD", fib, 0.2, 0.55)), bs.inputs["Roughness"])
    bs.inputs["Sheen Weight"].default_value = 0.35; bs.inputs["Sheen Roughness"].default_value = 0.4
    g.link(g.n("ShaderNodeBump", {"Height": fib, "Strength": 0.25, "Distance": 0.0004}).outputs[0], bs.inputs["Normal"])
    m.diffuse_color = (0.4, 0.32, 0.15, 1)
    return m


def _seat_quad():
    return [np.array(p) for p in ((FX, -FY), (FX, FY), (RX, RY), (RX, -RY))]


def _dome_z(p, quad):
    """Top-of-rush height over the seat at plan point p: rail top + cord, rising DOME towards the middle."""
    cr = lambda a, b: a[0] * b[1] - a[1] * b[0]
    d = min(abs(cr(quad[(k + 1) % 4] - quad[k], p - quad[k])) / np.linalg.norm(quad[(k + 1) % 4] - quad[k]) for k in range(4))
    t = min(1.0, d / 0.13); t = t * t * (3 - 2 * t)
    return ZR + RR + RC + DOME * t


def rush_cords(root, mat, rng):
    quad = _seat_quad(); O = sum(quad) / 4
    Rw = RR + RC
    tubes = []
    pitch = 2 * RW_ * 0.9
    def seat(p):
        return math.exp(-((p[0] - 0.0) / 0.10) ** 2 - (p[1] / 0.12) ** 2)
    def grime(X):
        return np.clip(0.5 * _gauss(X, (FX + 0.01, 0, ZR), (0.025, 0.14, 0.03)) + np.clip(1.5 * _gauss(X, (0.0, 0, 0.45), (0.11, 0.13, 0.08)) - 0.2, 0, 1), 0, 1)
    def hit(q, n, a, b):   # ray q + s n against segment a-b (2D) -> s or None
        e = b - a; den = n[0] * (-e[1]) - n[1] * (-e[0])
        if abs(den) < 1e-9:
            return None
        w = a - q
        s = (w[0] * (-e[1]) - w[1] * (-e[0])) / den; u = (n[0] * w[1] - n[1] * w[0]) / den
        return s if s > 0 and -1e-6 <= u <= 1 + 1e-6 else None
    for k in range(4):
        P0, P1 = quad[k], quad[(k + 1) % 4]
        L = np.linalg.norm(P1 - P0); u = (P1 - P0) / L
        n = np.array((-u[1], u[0]))
        if n @ (O - P0) < 0:
            n = -n
        for t in np.arange(LR + RW_, L - LR - RW_ * 0.5, pitch):
            q = P0 + u * t
            se = min(x for x in (hit(q, n, P0, O), hit(q, n, P1, O)) if x is not None) + RW_ * 1.3   # over the seam, then dips under
            pts = [np.r_[q + n * 0.03, ZR - Rw]]
            for a in np.linspace(270, 90, 13):          # under the rail, round the outside, over the top
                ar = math.radians(a)
                pts.append(np.r_[q + n * Rw * math.cos(ar), ZR + Rw * math.sin(ar)])
            for sv in np.arange(0.003, se, 0.0012):
                p = q + n * sv
                pts.append(np.r_[p, _dome_z(p, quad) - 0.0028 * max(0.0, (sv - se + RW_ * 2.2) / (RW_ * 2.2)) - 0.0016 * seat(p)])   # sat-in: pressed down
            P = np.array(pts); K = len(P)
            w = 1 + rng.uniform(-0.12, 0.12); ph = rng.uniform(0, 6.28); pit = rng.uniform(0.006, 0.010)
            rnd = rng.random()
            fl = np.array([1 - 0.35 * seat(pp[:2]) for pp in P])         # compressed, flattened strands where people sit
            tubes.append(dict(P=P, R=np.full(K, RW_ * w) * (2 - fl) ** 0.3, fy=RC / RW_ * fl, up=(0, 0, 1),
                              shape=lambda th, s, ph=ph, pit=pit: 1 - 0.28 * (0.5 + 0.5 * np.cos(2 * (th[None, :] - 2 * np.pi * s[:, None] / pit) + ph)) ** 2,
                              attrs={"grime": grime, "rand": lambda X, r=rnd: np.full(len(X), r)}, side=0, end=None))
    # frayed / broken fibres sticking up in the worn centre
    for _ in range(45):
        c = np.array((0.0, 0.0)) + rng.normal(0, (0.035, 0.045))
        z0 = _dome_z(c, quad) + RC * 0.6 - 0.0016 * seat(c)
        d = rng.normal(0, 1, 2); d /= np.linalg.norm(d); L = rng.uniform(0.004, 0.011); up = rng.uniform(0.3, 1.0)
        t_ = np.linspace(0, 1, 6)[:, None]
        P = np.c_[c + d * L * t_, z0 + L * up * t_[:, 0] ** 1.6]
        tubes.append(dict(P=P, R=np.linspace(0.00035, 0.00012, 6), up=(0, 0, 1), side=0, end=None,
                          attrs={"grime": lambda X: np.full(len(X), 0.6), "rand": lambda X, r=rng.random(): np.full(len(X), r)}))
    for _ in range(14):   # broken / splayed strand ends at the front edge where legs rub
        y = rng.uniform(-FY + 0.04, FY - 0.04); c = np.array((FX + RR * 0.6, y))
        L = rng.uniform(0.006, 0.016); d = np.array((rng.uniform(0.2, 1.0), rng.normal(0, 0.5))); d /= np.linalg.norm(d)
        t_ = np.linspace(0, 1, 7)[:, None]
        P = np.c_[c + d * L * t_, ZR + RR + RC * 0.8 + L * rng.uniform(-0.6, 0.3) * t_[:, 0] ** 2]
        tubes.append(dict(P=P, R=np.linspace(0.0011, 0.0004, 7), fy=0.6, up=(0, 0, 1), side=0, end=None,
                          attrs={"grime": lambda X: np.full(len(X), 0.4), "rand": lambda X, r=rng.random(): np.full(len(X), r)}))
    o = sweep("Chair_Rush", root, tubes, [mat], seg=12)
    # underside: closes the view through the cords
    zu = ZR - Rw - RC
    v = [(*p, zu) for p in quad]
    me = bpy.data.meshes.new("Chair_RushUnder"); me.from_pydata(v, [], [(3, 2, 1, 0)]); me.materials.append(mat)
    wood.B.new_obj("Chair_RushUnder", me, root)
    print("chair: rush cords", len(tubes), "faces", len(o.data.polygons), flush=True)
    return o


def rush_proxy(root, mat):
    quad = _seat_quad(); n = 24
    vs, fs = [], []
    for i in range(n + 1):
        for j in range(n + 1):
            a, b = i / n, j / n
            p = (1 - a) * ((1 - b) * quad[0] + b * quad[1]) + a * ((1 - b) * quad[3] + b * quad[2])
            vs.append((*p, _dome_z(p, quad)))
    for i in range(n):
        for j in range(n):
            k = i * (n + 1) + j
            fs.append((k, k + 1, k + n + 2, k + n + 1))
    me = bpy.data.meshes.new("Chair_Rush"); me.from_pydata(vs, [], fs); me.shade_smooth(); me.materials.append(mat)
    o = wood.B.new_obj("Chair_Rush", me, root); o["proxy"] = True
    return o


def build_chair(room, M, rnd, old, final):
    wm, we = M["chestnut"]
    mats = [wm, we]
    loc, rot = Vector(old[0]), Vector(old[1])
    rot.z += math.radians(7)                               # left slightly askew, as if just stood up from
    root = wood.B.new_obj("Chair_Root", None, room, tuple(loc + Vector((0.03, -0.02, 0))), tuple(rot))
    rng = np.random.default_rng(1887)
    hand = lambda X: np.clip(1.1 * np.exp(-((X[:, 2] - 0.93) / 0.07) ** 2), 0, 1)
    # front legs: turned, knob above the seat; feet grimy and rubbed
    prof = [(0.0150, 0.0), (0.0168, 0.004), (0.0178, 0.02), (0.0180, 0.085), (0.0168, 0.092), (0.0180, 0.099), (0.0184, 0.16), (0.0180, 0.205), (0.0168, 0.212),
            (0.0180, 0.219), (0.0186, 0.30), (0.0180, 0.40), (0.0182, 0.445), (0.0140, 0.455), (0.0150, 0.459), (0.0192, 0.468), (0.0185, 0.476), (0.0120, 0.484), (0.006, 0.487)]
    for k, sy in enumerate((-1, 1)):
        lathe(f"Chair_LegF{k}", root, prof, mats, seg=28, rnd=rnd, loc=(FX, sy * FY, 0.0), rot=(0, 0, rnd.uniform(0, 6.28)),
              wear_fn=lambda p: 0.5 * (p.z < 0.006), grime_fn=lambda p: 0.7 * math.exp(-((p.z - 0.47) / 0.02) ** 2))
    # rear posts: steam-bent, swept along the bend; finial on top
    zs = np.r_[np.arange(0.0, 0.84, 0.006), np.arange(0.84, 0.926, 0.002)]
    rtab = [(0.0, 0.0155), (0.005, 0.0172), (0.02, 0.018), (0.44, 0.018), (0.46, 0.0172), (0.47, 0.018), (0.84, 0.0168), (0.855, 0.0158), (0.862, 0.0168),
            (0.872, 0.0130), (0.880, 0.0128), (0.895, 0.0185), (0.905, 0.0175), (0.917, 0.0105), (0.9255, 0.004)]
    rz = np.interp(zs, *zip(*rtab))
    for k, sy in enumerate((-1, 1)):
        P = np.array([(post_x(z), sy * RY, z) for z in zs])
        sweep(f"Chair_Post{k}", root, [dict(P=P, R=rz, side=0, end=1, attrs={"grime": hand})], mats, seg=28)
    # seat rails (hidden by the rush except at the corners)
    rail = lambda a, b: dict(P=np.linspace(a, b, 8), R=np.full(8, RR), side=0, end=1)
    q = [(FX, -FY, ZR), (FX, FY, ZR), (RX, RY, ZR), (RX, -RY, ZR)]
    sweep("Chair_Rails", root, [rail(q[i], q[(i + 1) % 4]) for i in range(4)], mats, seg=12)
    # rungs: front x2 (feet: worn and grimy on top), sides x2, back x1; slight swelling, ends buried in the legs
    def rung(a, b, foot=False):
        a, b = np.array(a), np.array(b); n = 24; t = np.linspace(0, 1, n)
        R = 0.0092 + 0.0022 * np.sin(np.pi * t) ** 0.7
        at = {"grime": (lambda X: 0.8 * np.clip((X[:, 2] - a[2]) / 0.008, 0, 1)) if foot else (lambda X: np.zeros(len(X))),
              "wear": (lambda X: 0.6 * np.clip((X[:, 2] - a[2]) / 0.009, 0, 1) * np.exp(-((X[:, 1]) / 0.12) ** 2)) if foot else (lambda X: np.zeros(len(X)))}
        return dict(P=a + (b - a) * t[:, None], R=R, side=0, end=1, attrs=at)
    tubes = [rung((FX, -FY, z), (FX, FY, z), foot=True) for z in (0.10, 0.23)]
    tubes += [rung((FX, sy * FY, z), (post_x(z), sy * RY, z)) for sy in (-1, 1) for z in (0.135, 0.265)]
    tubes += [rung((post_x(0.20), -RY, 0.20), (post_x(0.20), RY, 0.20))]
    sweep("Chair_Rungs", root, tubes, mats, seg=16)
    # three curved back slats (concave to the sitter), tilted with the posts; top one arched and hand-grimed
    for k, (zc, h, sag, arch) in enumerate(((0.600, 0.048, 0.020, 0.0), (0.715, 0.050, 0.020, 0.0), (0.828, 0.062, 0.022, 0.012))):
        ang = math.atan(_slope(zc))
        dfm = lambda p, h=h, sag=sag, arch=arch: (-sag * (1 - (p.y / RY) ** 2), 0, arch * (1 - (p.y / RY) ** 2) * (p.z + h / 2) / h)
        gfn = (lambda p, h=h: 0.9 * math.exp(-(p.y / 0.09) ** 2) * max(0.0, (p.z - h / 4) / (h / 4))) if arch else None
        block(f"Chair_Slat{k}", root, (-0.0075, -RY, -h / 2), (0.0075, RY, h / 2), 1, mats, step=0.008, bevel=0.0025, seg=3, rnd=rnd,
              deform=dfm, grime_fn=gfn, loc=(post_x(zc), 0, zc), rot=(0, -ang, 0))
    rm = rush_mat()
    (rush_cords(root, rm, rng) if final else rush_proxy(root, rm))
    return root
