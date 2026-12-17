"""Procedural Blender shader node groups (Cycles/EEVEE, Blender 5.x) as the resolution-independent counterpart of the baked maps.

    import sys; sys.path.insert(0, "scene/texlab"); import nodes
    g = nodes.ensure("TL_MicroScratches")                    # builds the group in bpy.data on first call, reuses afterwards
    n = nt.nodes.new("ShaderNodeGroup"); n.node_tree = g     # then wire Vector (+ params); or use nodes.instance(nt, name, vector=sock, **params)
    nodes.hook(nt, bsdf, n, rough=0.5, bump=0.3)             # Height -> Bump -> Normal, Roughness out -> Roughness (additive, clamped)

Every group is driven by a Vector input: feed world position in metres (Geometry > Position; or Texture Coordinate > Object for object-bound detail); every `Scale` is features per metre. No image
textures and no UVs are involved, so detail stays sharp at any zoom, and layouts are stable across objects (world) or move with them (object).
Common outputs: `Height` (0..1, 0.5 = flat; feed Bump), `Roughness` (delta, add to base), `Mask` (0..1 where the effect is present).
Extra outputs: MicroScratches -> `Tangent` (vector) + `Anisotropy`; PaperFibre/WoodPores -> `Color` (multiply factor 0..1, 1 = unchanged).
Original node setups; nothing adapted.
"""
import math
import bpy

_F, _V = "NodeSocketFloat", "NodeSocketVector"


class _B:
    def __init__(s, name):
        s.ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
        s.gi, s.go = s.ng.nodes.new("NodeGroupInput"), s.ng.nodes.new("NodeGroupOutput")
        s.outs = []

    def inp(s, name, default, kind=_F, lo=None, hi=None):
        sk = s.ng.interface.new_socket(name, in_out="INPUT", socket_type=kind)
        sk.default_value = default
        if lo is not None: sk.min_value = lo
        if hi is not None: sk.max_value = hi
        return s.gi.outputs[name]

    def out(s, name, sock, kind=_F):
        s.ng.interface.new_socket(name, in_out="OUTPUT", socket_type=kind)
        s.outs.append((name, sock))

    def _set(s, node, key, v):
        if v is None: return
        if hasattr(v, "node"): s.ng.links.new(v, node.inputs[key])
        else: node.inputs[key].default_value = v

    def n(s, typ, ins=(), out=0, **props):
        nd = s.ng.nodes.new(typ)
        for k, v in props.items(): setattr(nd, k, v)
        for k, v in dict(ins).items(): s._set(nd, k, v)
        return nd

    def m(s, op, a, b=None, c=None, clamp=False):
        nd = s.n("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)): s._set(nd, i, v)
        return nd.outputs[0]

    def vm(s, op, a, b=None, scale=None):
        nd = s.n("ShaderNodeVectorMath", operation=op)
        s._set(nd, 0, a); s._set(nd, 1, b)
        if scale is not None: s._set(nd, "Scale", scale)
        return nd.outputs["Vector"] if op not in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else nd.outputs["Value"]

    def rng(s, v, a, b, c=0.0, d=1.0, clamp=True):
        return s.n("ShaderNodeMapRange", {"Value": v, 1: a, 2: b, 3: c, 4: d}, clamp=clamp).outputs[0]

    def noise(s, vec, scale, detail=3.0, rough=0.5, dist=0.0):
        return s.n("ShaderNodeTexNoise", {"Vector": vec, "Scale": scale, "Detail": detail, "Roughness": rough, "Distortion": dist}, noise_dimensions="3D").outputs["Fac"]

    def vor(s, vec, scale, feature="F1", rnd=1.0):
        return s.n("ShaderNodeTexVoronoi", {"Vector": vec, "Scale": scale, "Randomness": rnd}, voronoi_dimensions="3D", feature=feature)

    def stretch(s, vec, axis, along, across):
        """Anisotropic noise space: frequency `along` the unit vector `axis`, `across` perpendicular (features elongated along axis)."""
        d = s.vm("DOT_PRODUCT", vec, axis)
        perp = s.vm("SUBTRACT", vec, s.vm("SCALE", axis, scale=d))
        return s.vm("ADD", s.vm("SCALE", s.vm("SCALE", axis, scale=d), scale=along), s.vm("SCALE", perp, scale=across))

    def rot(s, vec, angle, axis=(0, 0, 1)):
        return s.n("ShaderNodeVectorRotate", {"Vector": vec, "Angle": angle, "Axis": axis}, rotation_type="AXIS_ANGLE").outputs[0]

    def done(s):
        for name, sock in s.outs: s.ng.links.new(sock, s.go.inputs[name])
        return s.ng


def _vec(b, d=(0, 0, 0)): return b.inp("Vector", d, _V)


def _scratches():
    b = _B("TL_MicroScratches"); v = _vec(b)
    sc = b.inp("Scale", 600.0, lo=1); den = b.inp("Density", 0.5, lo=0, hi=1); w = b.inp("Width", 0.06, lo=0.005, hi=0.4)
    ax = b.inp("Direction", (1.0, 0.0, 0.0), _V); sp = b.inp("Spread", 0.35, lo=0, hi=2); st = b.inp("Strength", 1.0, lo=0, hi=2)
    axn = b.vm("NORMALIZE", ax)
    tot = None
    for k in range(3):                                      # 3 layers of different orientation (spread) & scale; each = thin ridge of stretched noise
        a = b.rot(axn, b.m("MULTIPLY", sp, (k - 1) * 0.8))
        q = b.stretch(v, a, b.m("MULTIPLY", sc, 0.002 * (1 + k)), sc)                # long along the scratch, fine across
        line = b.m("SUBTRACT", 1.0, b.rng(b.m("ABSOLUTE", b.m("SUBTRACT", b.noise(q, 1.0, 1.0, 0.5, 0.0), 0.5)), 0.0, w))
        on = b.rng(b.noise(b.vm("ADD", v, (k * 7.3, 1.9, 4.1)), 25.0, 1.0), b.m("SUBTRACT", 0.75, b.m("MULTIPLY", den, 0.5)), 0.85)   # sparse: not every line exists
        s_ = b.m("MULTIPLY", line, on); tot = s_ if tot is None else b.m("MAXIMUM", tot, s_)
    mask = b.m("MULTIPLY", tot, st, clamp=True)
    b.out("Height", b.m("SUBTRACT", 0.5, b.m("MULTIPLY", mask, 0.5))); b.out("Roughness", b.m("MULTIPLY", mask, 0.4)); b.out("Mask", mask)
    b.out("Tangent", axn, _V); b.out("Anisotropy", b.m("MULTIPLY", mask, 1.0, clamp=True))
    return b.done()


def _dust():
    b = _B("TL_DustCrevice"); v = _vec(b)
    sc = b.inp("Scale", 40.0, lo=1); amt = b.inp("Amount", 0.8, lo=0, hi=1.5); dist = b.inp("CreviceDistance", 0.04, lo=0.001, hi=0.5)
    geo = b.n("ShaderNodeNewGeometry"); nz = b.n("ShaderNodeSeparateXYZ", {0: geo.outputs["Normal"]}).outputs["Z"]
    up = b.rng(nz, 0.35, 0.95)                                                       # up-facing (gravity), soft cutoff on slopes
    ao = b.n("ShaderNodeAmbientOcclusion", {"Distance": dist}, inside=False, only_local=False).outputs["AO"]
    crev = b.m("ADD", 0.25, b.m("MULTIPLY", b.m("SUBTRACT", 1.0, ao), 1.5))         # crevices collect more (and corners where AO < 1), open flats still get some
    cl = b.rng(b.noise(v, sc, 5.0, 0.6), 0.3, 0.7, 0.4, 1.0)
    fine = b.rng(b.noise(v, b.m("MULTIPLY", sc, 14.0), 2.0), 0.35, 0.65, 0.7, 1.0)
    mask = b.m("MULTIPLY", b.m("MULTIPLY", b.m("MULTIPLY", up, crev), b.m("MULTIPLY", cl, fine)), amt, clamp=True)
    b.out("Height", b.m("ADD", 0.5, b.m("MULTIPLY", mask, 0.1))); b.out("Roughness", b.m("MULTIPLY", mask, 0.55)); b.out("Mask", mask)
    b.out("Color", b.m("SUBTRACT", 1.0, b.m("MULTIPLY", mask, 0.0)))                # placeholder 1.0; lighten via Mask (mix toward dust colour)
    return b.done()


def _fingerprint():
    b = _B("TL_Fingerprint"); v = _vec(b)
    sc = b.inp("Scale", 55.0, lo=1, hi=400); pitch = b.inp("RidgesPerPrint", 24.0, lo=4, hi=80); sp = b.inp("Sparsity", 0.55, lo=0, hi=1); st = b.inp("Strength", 1.0, lo=0, hi=2)
    cell = b.vor(v, sc, "F1")                                                         # one candidate print per Voronoi cell (~18 mm at Scale ~55/m)
    local = b.vm("SUBTRACT", v, b.vm("SCALE", cell.outputs["Position"], scale=b.m("DIVIDE", 1.0, sc)))  # position relative to the cell centre (m)
    loc = b.vm("SCALE", b.vm("MULTIPLY", local, (1.0, 1.25, 1.0)), scale=b.m("MULTIPLY", sc, 2.0))     # ~unit radius = print edge, elliptical
    ang = b.m("MULTIPLY", b.n("ShaderNodeSeparateColor", {0: cell.outputs["Color"]}).outputs[0], 6.2832)
    loc = b.rot(loc, ang)                                                             # random finger rotation per print
    r = b.vm("LENGTH", loc)
    warp = b.noise(b.vm("MULTIPLY", loc, (3, 3, 3)), 1.0, 2.0, 0.5)                   # ridge flow wobble + minutiae-like breaks
    ph = b.m("ADD", b.m("MULTIPLY", r, pitch), b.m("MULTIPLY", b.m("SUBTRACT", warp, 0.5), 3.0))
    ridge = b.rng(b.m("ADD", 0.5, b.m("MULTIPLY", b.m("SINE", b.m("MULTIPLY", ph, 6.2832)), 0.5)), 0.35, 0.65)
    env = b.rng(r, 1.0, 0.45, 0.0, 1.0)                                               # pressure envelope
    brk = b.rng(b.noise(b.vm("MULTIPLY", loc, (2.5, 2.5, 2.5)), 1.0, 3.0), 0.25, 0.6)
    pres = b.n("ShaderNodeSeparateColor", {0: cell.outputs["Color"]}).outputs[1]
    exist = b.rng(pres, sp, b.m("ADD", sp, 0.05))                                      # sparse: only cells whose random value exceeds Sparsity
    oil = b.m("MULTIPLY", b.m("MULTIPLY", b.m("MULTIPLY", ridge, env), brk), b.m("MULTIPLY", exist, st), clamp=True)
    b.out("Height", b.m("ADD", 0.5, b.m("MULTIPLY", oil, 0.04))); b.out("Roughness", b.m("MULTIPLY", oil, -0.15)); b.out("Mask", oil)
    return b.done()


def _wood():
    b = _B("TL_WoodPores"); v = _vec(b)
    sc = b.inp("Scale", 900.0, lo=10); ax = b.inp("Grain", (1.0, 0.0, 0.0), _V); dens = b.inp("Density", 0.5, lo=0, hi=1); ring = b.inp("RingScale", 60.0, lo=1)
    a = b.vm("NORMALIZE", ax)
    q = b.stretch(v, a, b.m("MULTIPLY", sc, 0.03), sc)                                # pores are long thin slits along the grain
    pore = b.rng(b.noise(q, 1.0, 2.0, 0.6), b.m("SUBTRACT", 0.72, b.m("MULTIPLY", dens, 0.12)), 0.8)
    perp = b.vm("SUBTRACT", v, b.vm("SCALE", a, scale=b.vm("DOT_PRODUCT", v, a)))
    rings = b.n("ShaderNodeTexWave", {"Vector": perp, "Scale": ring, "Distortion": 3.0, "Detail": 3.0}, wave_type="RINGS").outputs["Fac"]
    late = b.rng(rings, 0.4, 0.9)                                                     # latewood is denser/darker; pores concentrate in earlywood
    mask = b.m("MULTIPLY", pore, b.m("SUBTRACT", 1.3, late), clamp=True)
    b.out("Height", b.m("SUBTRACT", 0.5, b.m("MULTIPLY", mask, 0.5))); b.out("Roughness", b.m("MULTIPLY", mask, 0.3)); b.out("Mask", mask)
    b.out("Color", b.m("SUBTRACT", 1.0, b.m("ADD", b.m("MULTIPLY", mask, 0.35), b.m("MULTIPLY", late, 0.12))))
    return b.done()


def _leather():
    b = _B("TL_LeatherGrain"); v = _vec(b)
    sc = b.inp("Scale", 450.0, lo=10); dp = b.inp("Depth", 0.5, lo=0, hi=1); wear = b.inp("Wear", 0.3, lo=0, hi=1)
    vo = b.vor(v, sc, "DISTANCE_TO_EDGE")                                             # pebble grain: creases = cell borders
    crease = b.m("SUBTRACT", 1.0, b.rng(vo.outputs["Distance"], 0.0, 0.18))
    big = b.n("ShaderNodeTexVoronoi", {"Vector": b.vm("ADD", v, b.noise(v, 30.0, 2.0)), "Scale": b.m("MULTIPLY", sc, 0.18)}, voronoi_dimensions="3D", feature="DISTANCE_TO_EDGE").outputs["Distance"]
    wr = b.m("SUBTRACT", 1.0, b.rng(big, 0.0, 0.1))
    mask = b.m("MAXIMUM", b.m("MULTIPLY", crease, dp), b.m("MULTIPLY", wr, 0.6 * 1.0), clamp=True)
    rub = b.rng(b.noise(v, 14.0, 3.0), 0.4, 0.75)                                      # worn patches: cell tops polished (lower roughness), creases keep dirt
    b.out("Height", b.m("SUBTRACT", 0.5, b.m("MULTIPLY", mask, 0.5)))
    b.out("Roughness", b.m("SUBTRACT", b.m("MULTIPLY", mask, 0.25), b.m("MULTIPLY", b.m("MULTIPLY", rub, wear), 0.25))); b.out("Mask", mask)
    return b.done()


def _plaster():
    b = _B("TL_PlasterTrowel"); v = _vec(b)
    sc = b.inp("Scale", 6.0, lo=0.5); st = b.inp("Strength", 0.6, lo=0, hi=1.5)
    cell = b.vor(v, sc, "F1")
    loc = b.vm("SUBTRACT", v, b.vm("SCALE", cell.outputs["Position"], scale=b.m("DIVIDE", 1.0, sc)))
    ang = b.m("MULTIPLY", b.n("ShaderNodeSeparateColor", {0: cell.outputs["Color"]}).outputs[0], 3.1416)
    lr = b.rot(loc, ang)                                                              # each trowel stroke has its own direction
    q = b.vm("ADD", b.vm("MULTIPLY", lr, (1.0, 1.0, 1.0)), b.vm("SCALE", (0.0, 0.0, 0.0), scale=0.0))
    bands = b.n("ShaderNodeTexWave", {"Vector": b.vm("SCALE", lr, scale=b.m("MULTIPLY", sc, 14.0)), "Scale": 1.0, "Distortion": 2.5, "Detail": 2.0}, wave_type="BANDS", bands_direction="X").outputs["Fac"]
    edge = b.n("ShaderNodeTexVoronoi", {"Vector": v, "Scale": sc}, voronoi_dimensions="3D", feature="DISTANCE_TO_EDGE").outputs["Distance"]
    ridge = b.m("SUBTRACT", 1.0, b.rng(edge, 0.0, 0.06))                              # raised lap lines where strokes overlap
    mott = b.noise(v, b.m("MULTIPLY", sc, 3.0), 5.0, 0.6)
    h = b.m("ADD", b.m("ADD", b.m("MULTIPLY", bands, 0.3), b.m("MULTIPLY", ridge, 0.4)), b.m("MULTIPLY", mott, 0.3))
    b.out("Height", b.m("ADD", 0.5, b.m("MULTIPLY", b.m("SUBTRACT", h, 0.5), b.m("MULTIPLY", st, 0.5))))
    b.out("Roughness", b.m("MULTIPLY", b.m("SUBTRACT", mott, 0.5), 0.3)); b.out("Mask", ridge)
    return b.done()


def _paper():
    b = _B("TL_PaperFibre"); v = _vec(b)
    sc = b.inp("Scale", 1200.0, lo=50); dens = b.inp("Density", 0.5, lo=0, hi=1); st = b.inp("Strength", 0.6, lo=0, hi=1.5)
    tot = None
    for k in range(4):                                                                # fibres in 4 random-ish orientations
        a = b.vm("NORMALIZE", (math.cos(k * 0.79 + 0.3), math.sin(k * 0.79 + 0.3), 0.4 * math.sin(k * 2.1)))
        q = b.stretch(b.vm("ADD", v, (k * 3.7, k * 1.3, 0.0)), a, b.m("MULTIPLY", sc, 0.05), sc)
        f = b.rng(b.m("ABSOLUTE", b.m("SUBTRACT", b.noise(q, 1.0, 1.0, 0.5), 0.5)), b.m("SUBTRACT", 0.05, b.m("MULTIPLY", dens, 0.03)), 0.0, 1.0, 0.0)
        tot = f if tot is None else b.m("ADD", tot, f)
    fib = b.m("MULTIPLY", tot, st, clamp=True)
    cloud = b.noise(v, 300.0, 4.0)                                                    # formation: cloudy density variation of the sheet
    b.out("Height", b.m("ADD", 0.5, b.m("MULTIPLY", b.m("ADD", fib, b.m("SUBTRACT", cloud, 0.5)), 0.15))); b.out("Roughness", b.m("MULTIPLY", fib, 0.1)); b.out("Mask", fib)
    b.out("Color", b.m("SUBTRACT", 1.0, b.m("ADD", b.m("MULTIPLY", fib, 0.05), b.m("MULTIPLY", b.m("SUBTRACT", cloud, 0.5), 0.06))))
    return b.done()


def _stone():
    b = _B("TL_StonePitting"); v = _vec(b)
    sc = b.inp("Scale", 260.0, lo=5); dens = b.inp("Density", 0.4, lo=0, hi=1); dp = b.inp("Depth", 0.7, lo=0, hi=1.5)
    pits = None
    for k, s_ in enumerate((1.0, 2.7)):                                              # two pit size classes
        vo = b.vor(b.vm("ADD", v, (k * 5.1, 2.3, 0.7)), b.m("MULTIPLY", sc, s_), "F1")
        rnd = b.n("ShaderNodeSeparateColor", {0: vo.outputs["Color"]}).outputs[0]
        radius = b.m("MULTIPLY", b.m("SUBTRACT", rnd, b.m("SUBTRACT", 1.0, dens)), 0.55 if k == 0 else 0.4)        # only cells with rnd > 1-density carry a pit
        depth = b.rng(b.m("SUBTRACT", radius, vo.outputs["Distance"]), 0.0, 0.2)
        pits = depth if pits is None else b.m("MAXIMUM", pits, depth)
    grain = b.noise(v, b.m("MULTIPLY", sc, 0.1), 6.0, 0.6)
    mask = b.m("MULTIPLY", pits, dp, clamp=True)
    b.out("Height", b.m("ADD", b.m("SUBTRACT", 0.5, b.m("MULTIPLY", mask, 0.5)), b.m("MULTIPLY", b.m("SUBTRACT", grain, 0.5), 0.06)))
    b.out("Roughness", b.m("ADD", b.m("MULTIPLY", mask, 0.3), b.m("MULTIPLY", b.m("SUBTRACT", grain, 0.5), 0.1))); b.out("Mask", mask)
    return b.done()


BUILDERS = {"TL_MicroScratches": _scratches, "TL_DustCrevice": _dust, "TL_Fingerprint": _fingerprint, "TL_WoodPores": _wood,
            "TL_LeatherGrain": _leather, "TL_PlasterTrowel": _plaster, "TL_PaperFibre": _paper, "TL_StonePitting": _stone}


def ensure(name):
    """The node group `name`, built on first use (idempotent within one .blend session)."""
    assert name in BUILDERS, f"unknown group {name}; have {sorted(BUILDERS)}"
    return bpy.data.node_groups.get(name) or BUILDERS[name]()


def instance(nt, name, vector, **params):
    """Add a group node to node tree `nt`, link `vector` socket and set numeric/vector params by input name."""
    n = nt.nodes.new("ShaderNodeGroup"); n.node_tree = ensure(name)
    nt.links.new(vector, n.inputs["Vector"])
    for k, v in params.items():
        n.inputs[k].default_value = v
    return n


def hook(nt, bsdf, grp, rough=1.0, bump=0.3):
    """Height -> Bump -> Principled Normal; Roughness = clamp(existing + rough*delta). Existing roughness (value or link) is preserved."""
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = 0.002
    nt.links.new(grp.outputs["Height"], bp.inputs["Height"])
    if bsdf.inputs["Normal"].links: nt.links.new(bsdf.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"])
    nt.links.new(bp.outputs[0], bsdf.inputs["Normal"])
    mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = rough; nt.links.new(grp.outputs["Roughness"], mul.inputs[0])
    add = nt.nodes.new("ShaderNodeMath"); add.operation = "ADD"; add.use_clamp = True
    if bsdf.inputs["Roughness"].links: nt.links.new(bsdf.inputs["Roughness"].links[0].from_socket, add.inputs[0])
    else: add.inputs[0].default_value = bsdf.inputs["Roughness"].default_value
    nt.links.new(mul.outputs[0], add.inputs[1]); nt.links.new(add.outputs[0], bsdf.inputs["Roughness"])
    return add
