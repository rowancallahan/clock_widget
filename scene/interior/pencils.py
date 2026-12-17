"""Used pencils for furniture.py: replaces the children of the build.py Pencil_0..2 empties (positions/rotations kept).

Each pencil (local +x = point): hex body with a 0.3 mm bevel, paint chipped along the hex corners and pooled at them,
graphite smudge near the point; knife-sharpened cone (irregular scalloped facets, uneven cone length per facet, painted
shoulder cut ragged), dull rounded graphite tip; crimped brass ferrule with dents; eraser worn off at an angle, grey-pink.
Pencil_2 (red) is a 9 cm stub; Pencil_0 (yellow) has tooth marks near the ferrule.
"""
import bpy, math
import numpy as np
import wood

R6 = 0.0040     # hex corner radius (7 mm across flats)


def paint_mat(name, col):
    m = bpy.data.materials.new(name); m.use_nodes = True
    g = wood.G(m.node_tree); bs = m.node_tree.nodes["Principled BSDF"]
    ob = g.n("ShaderNodeTexCoord").outputs["Object"]
    sx = g.n("ShaderNodeSeparateXYZ", {0: ob})
    th = g.n("ShaderNodeMath", {0: sx.outputs["Z"], 1: sx.outputs["Y"]}, operation="ARCTAN2").outputs[0]
    corner = g.rng(g.m("ABSOLUTE", g.m("COSINE", g.m("MULTIPLY", th, 3.0))), 0.93, 0.995)          # 1 on the hex arrises
    chip = g.m("MULTIPLY", corner, g.rng(g.n("ShaderNodeTexNoise", {"Vector": ob, "Scale": 700.0, "Detail": 3.0}).outputs["Fac"], 0.6, 0.66))
    smudge = g.m("MULTIPLY", g.attr("tipd"), g.rng(g.n("ShaderNodeTexNoise", {"Vector": ob, "Scale": 300.0, "Detail": 4.0}).outputs["Fac"], 0.35, 0.65, 0.2, 0.75))
    c = g.mix(g.m("MULTIPLY", corner, 0.25), (*col, 1), (*[v * 0.7 for v in col], 1))                  # paint pooled at the arrises
    c = g.mix(chip, c, (0.62, 0.45, 0.28, 1))                                                          # chipped to the cedar
    c = g.mix(smudge, c, (0.07, 0.07, 0.075, 1))                                                       # graphite smudge
    g.link(c, bs.inputs["Base Color"])
    g.link(g.m("ADD", g.m("MULTIPLY", chip, 0.5), g.m("SUBTRACT", 0.35, g.m("MULTIPLY", corner, 0.1))), bs.inputs["Roughness"])
    g.link(g.n("ShaderNodeBump", {"Height": chip, "Strength": 0.3, "Distance": 0.0001}).outputs[0], bs.inputs["Normal"])
    return m


def _plain(name, col, rough, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    return m


def pencil(e, L, paint, mats, rng, teeth=False):
    """Children of empty e. Body from x=-L/2 (ferrule end) to x=L/2-cone; cone + lead to x=+L/2."""
    cedar, lead, brass, eras = mats
    cone = rng.uniform(0.017, 0.021)
    x0, x1 = -L / 2, L / 2 - cone
    # body: hex sweep (seg=6, flat), tooth dents near the ferrule end
    xs = np.linspace(x0, x1, max(8, int((x1 - x0) / 0.002)))
    dents = [(x0 + rng.uniform(0.006, 0.02), rng.uniform(0, 6.28)) for _ in range(7)] if teeth else []
    def body_shape(th, s):
        f = np.ones((len(s), len(th)))
        for dx, dth in dents:
            f -= 0.12 * np.exp(-((s[:, None] + x0 - dx) / 0.0012) ** 2 - ((np.angle(np.exp(1j * (th[None, :] - dth)))) / 0.5) ** 2)
        return f
    tipd = lambda X: np.clip((X[:, 0] - (x1 - 0.025)) / 0.025, 0, 1)
    P = np.c_[xs, np.zeros_like(xs), np.zeros_like(xs)]
    o = wood.sweep(e.name + "_body", e, [dict(P=P, R=np.full(len(xs), R6), up=(0, 0, 1), shape=body_shape, side=0, end=1, attrs={"tipd": tipd})],
                   [paint, cedar], seg=6, smooth=False)
    bv = o.modifiers.new("bev", "BEVEL"); bv.width = 0.0003; bv.segments = 2; bv.limit_method = "ANGLE"
    # knife-sharpened cone: scalloped facets, uneven length per facet; rounded dull graphite tip
    nf = int(rng.integers(6, 9)); fc = np.sort(rng.uniform(0, 2 * np.pi, nf)); fl = rng.uniform(0.8, 1.15, nf)
    xs = np.linspace(x1, L / 2 - 0.0015, 40)
    def cone_shape(th, s):
        k = np.argmin(np.abs(np.angle(np.exp(1j * (th[:, None] - fc[None, :])))), 1)                  # facet of each angle
        d = np.angle(np.exp(1j * (th - fc[k])))
        flat = np.cos(np.clip(d, -0.6, 0.6)) / np.cos(0.6) * 0.93                                        # planar cut -> scallop
        Lc = cone * fl[k]
        r = np.clip(1 - s[:, None] / Lc[None, :], 0.0, 1) * flat[None, :] * 0.93
        return np.maximum(r, 0.0011 / R6)
    P = np.c_[xs, np.zeros_like(xs), np.zeros_like(xs)]
    wood.sweep(e.name + "_tip", e, [dict(P=P, R=np.full(len(xs), R6), up=(0, 0, 1), shape=cone_shape, side=0, end=None)], [cedar], seg=36)
    lp = [(x1 + cone * 0.55, 0.0010), (L / 2 - 0.0016, 0.0010), (L / 2 - 0.0006, 0.0007), (L / 2, 0.0002)]
    wood.sweep(e.name + "_lead", e, [dict(P=np.c_[[p[0] for p in lp], np.zeros(4), np.zeros(4)], R=np.array([p[1] for p in lp]), up=(0, 0, 1), side=0, end=0)], [lead], seg=12)
    # ferrule: crimped, dented
    xs = np.linspace(x0 - 0.0062, x0 + 0.0005, 24)
    crimp = 1 + 0.03 * (np.abs(((xs - xs[0]) / 0.0062 * 3) % 1 - 0.5) < 0.12)
    dn = [(rng.uniform(0, 1), rng.uniform(0, 6.28)) for _ in range(3)]
    def fer_shape(th, s):
        f = np.ones((len(s), len(th)))
        for t, a in dn:
            f -= 0.07 * np.exp(-((s[:, None] / s[-1] - t) / 0.15) ** 2 - (np.angle(np.exp(1j * (th[None, :] - a))) / 0.4) ** 2)
        return f
    wood.sweep(e.name + "_ferr", e, [dict(P=np.c_[xs, np.zeros_like(xs), np.zeros_like(xs)], R=0.0042 * crimp, up=(0, 0, 1), shape=fer_shape, side=0, end=0)], [brass], seg=24)
    # eraser: worn off at an angle (end vertices pushed onto a slanted plane), edge rounded by the dense rings
    xs = np.linspace(x0 - 0.0055, x0 - 0.0105, 20)
    o = wood.sweep(e.name + "_eras", e, [dict(P=np.c_[xs, np.zeros_like(xs), np.zeros_like(xs)], R=np.full(len(xs), 0.0037), up=(0, 0, 1), side=0, end=0)], [eras], seg=24)
    for v in o.data.vertices:
        lim = x0 - 0.0055 - (0.0016 + 0.0030 * (0.5 + 0.5 * math.cos(math.atan2(v.co.z, v.co.y))))
        if v.co.x < lim:
            v.co.x = lim


def build(B):
    rng = np.random.default_rng(1974)
    cedar = _plain("PencilCedar", (0.55, 0.38, 0.22), 0.75)
    lead = _plain("PencilGraphite", (0.06, 0.06, 0.065), 0.35, 0.3)
    eras = _plain("PencilErasWorn", (0.42, 0.33, 0.32), 0.9)
    brass = bpy.data.materials["BrassAged"]
    spec = {"Pencil_0": (0.150, (0.80, 0.55, 0.05), True), "Pencil_1": (0.165, (0.10, 0.24, 0.48), False), "Pencil_2": (0.090, (0.55, 0.09, 0.07), False)}
    for nm, (L, col, teeth) in spec.items():
        e = bpy.data.objects[nm]
        for c in list(e.children):
            bpy.data.objects.remove(c, do_unlink=True)
        pencil(e, L, paint_mat(f"PencilPaint{nm[-1]}", col), (cedar, lead, brass, eras), rng, teeth)
