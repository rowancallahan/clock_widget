"""Used pencils for furniture.py: replaces the children of the build.py Pencil_0..2 empties (positions/rotations kept).

Each pencil (local +x = point): Italian 1974 desk pencil, no ferrule/eraser (scene/coherence.py agrees). Hex body with a
0.3 mm bevel, paint chipped along the hex corners and pooled at them, graphite smudge near the point; back end sawn flat
(rough end grain, thin paint lip); knife-sharpened cone of 4-6 big flat cuts with step edges (one side cut deeper),
darker at the cut edges; dull rounded graphite tip. Pencil_2 (red) is a 9 cm stub; Pencil_0 (yellow) has tooth marks
near the back end; Pencil_1 (blue) carries a faint brand-free gilt foil band.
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


def pencil(e, L, paint, mats, rng, teeth=False, gilt=None):
    """Children of empty e. Body from x=-L/2 (sawn back end) to x=L/2-cone; cone + lead to x=+L/2."""
    cedar, lead = mats
    cone = rng.uniform(0.017, 0.021)
    x0, x1 = -L / 2, L / 2 - cone
    # body: hex sweep (seg=6, flat), tooth dents near the back end
    xs = np.linspace(x0, x1, max(8, int((x1 - x0) / 0.002)))
    dents = [(x0 + rng.uniform(0.004, 0.02), rng.uniform(0, 6.28)) for _ in range(7)] if teeth else []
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
    nf = int(rng.integers(4, 7)); fc = np.sort(rng.uniform(0, 2 * np.pi, nf)); fl = rng.uniform(0.7, 1.3, nf)
    deep = np.ones(nf); deep[int(rng.integers(nf))] = 0.82                                                # one side cut deeper
    xs = np.linspace(x1, L / 2 - 0.0015, 40)
    def cone_shape(th, s):
        k = np.argmin(np.abs(np.angle(np.exp(1j * (th[:, None] - fc[None, :])))), 1)                  # facet of each angle
        d = np.angle(np.exp(1j * (th - fc[k])))
        flat = np.cos(np.clip(d, -0.9, 0.9)) / np.cos(0.9) * 0.80 * deep[k]                              # big planar cut -> step edges
        Lc = cone * fl[k]
        r = np.clip(1 - s[:, None] / Lc[None, :], 0.0, 1) * flat[None, :] * 0.93
        return np.maximum(r, 0.0011 / R6)
    P = np.c_[xs, np.zeros_like(xs), np.zeros_like(xs)]
    def cutedge(X):   # 1 at the step between two knife cuts
        th = np.arctan2(X[:, 2], X[:, 1]) % (2 * np.pi)
        dd = np.abs(np.angle(np.exp(1j * (th[:, None] - fc[None, :])))); dd.sort(1)
        return np.clip(1 - (dd[:, 1] - dd[:, 0]) / 0.25, 0, 1)
    wood.sweep(e.name + "_tip", e, [dict(P=P, R=np.full(len(xs), R6), up=(0, 0, 1), shape=cone_shape, side=0, end=None, attrs={"cutedge": cutedge})], [cedar], seg=48)
    lp = [(x1 + cone * 0.55, 0.0010), (L / 2 - 0.0016, 0.0010), (L / 2 - 0.0006, 0.0007), (L / 2, 0.0002)]
    wood.sweep(e.name + "_lead", e, [dict(P=np.c_[[p[0] for p in lp], np.zeros(4), np.zeros(4)], R=np.array([p[1] for p in lp]), up=(0, 0, 1), side=0, end=0)], [lead], seg=12)
    # back end sawn flat (end-grain cap from the body sweep) with a thin paint lip; optional gilt foil band
    lip = np.c_[np.linspace(x0 - 0.0002, x0 + 0.0004, 3), np.zeros(3), np.zeros(3)]
    wood.sweep(e.name + "_lip", e, [dict(P=lip, R=np.full(3, R6 * 1.025), up=(0, 0, 1), side=0, end=None)], [paint], seg=6, smooth=False)
    if gilt is not None:
        bd = np.c_[np.linspace(x0 + 0.02, x0 + 0.026, 3), np.zeros(3), np.zeros(3)]
        wood.sweep(e.name + "_gilt", e, [dict(P=bd, R=np.full(3, R6 * 1.004), up=(0, 0, 1), side=0, end=None)], [gilt], seg=6, smooth=False)


def build(B):
    rng = np.random.default_rng(1974)
    cedar = bpy.data.materials.new("PencilCedar"); cedar.use_nodes = True
    g = wood.G(cedar.node_tree); cb = cedar.node_tree.nodes["Principled BSDF"]
    rough = g.n("ShaderNodeTexNoise", {"Vector": g.n("ShaderNodeTexCoord").outputs["Object"], "Scale": 4000.0, "Detail": 2.0}).outputs["Fac"]
    g.link(g.mix(g.m("MULTIPLY", g.attr("cutedge"), 0.6), (0.55, 0.38, 0.22, 1), (0.25, 0.15, 0.08, 1)), cb.inputs["Base Color"])   # darker at the cut steps
    cb.inputs["Roughness"].default_value = 0.8
    g.link(g.n("ShaderNodeBump", {"Height": rough, "Strength": 0.5, "Distance": 0.0001}).outputs[0], cb.inputs["Normal"])     # rough sawn / knifed grain
    lead = _plain("PencilGraphite", (0.06, 0.06, 0.065), 0.35, 0.3)
    gilt = _plain("PencilGilt", (0.434, 0.266, 0.045), 0.35, 1.0)      # #b08d3c gold foil
    g = wood.G(gilt.node_tree); out = [n for n in gilt.node_tree.nodes if n.type == "OUTPUT_MATERIAL"][0]
    worn = g.rng(g.n("ShaderNodeTexNoise", {"Vector": g.n("ShaderNodeTexCoord").outputs["Object"], "Scale": 1500.0, "Detail": 4.0}).outputs["Fac"], 0.46, 0.50)   # ~60 % rubbed off
    g.link(g.n("ShaderNodeMixShader", {0: worn, 1: gilt.node_tree.nodes["Principled BSDF"].outputs[0], 2: g.n("ShaderNodeBsdfTransparent").outputs[0]}).outputs[0], out.inputs[0])
    spec = {"Pencil_0": (0.150, (0.80, 0.55, 0.05), True), "Pencil_1": (0.165, (0.10, 0.24, 0.48), False), "Pencil_2": (0.090, (0.55, 0.09, 0.07), False)}
    for nm, (L, col, teeth) in spec.items():
        e = bpy.data.objects[nm]
        for c in list(e.children):
            bpy.data.objects.remove(c, do_unlink=True)
        pencil(e, L, paint_mat(f"PencilPaint{nm[-1]}", col), (cedar, lead), rng, teeth, gilt if nm == "Pencil_1" else None)
