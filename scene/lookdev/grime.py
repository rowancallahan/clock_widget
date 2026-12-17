"""Grime v2: ONE unified, extremely light procedural wear layer. apply(scene, strength=GRIME) wraps every interior Principled BSDF
with the "Grime_v2" node group (replaces v1 and build.grunge dirt/dust; build.py zeroes those when --grime is on, so nothing is applied twice).
Masks (all x one global knob GRIME, 0..1, default 0.35 = barely visible at full-frame, readable up close / at grazing light):
  dust    up-facing (normal Z) x noise breakup, less where touched          -> paler, rougher, a little sheen
  cavity  AO (outside) in crevices x noise                                 -> darker albedo
  edge    AO "inside" = convex edges x noise                               -> lighter, glossier, less coat (paint/varnish rubbed through)
  finger  voronoi blobs + concentric ridges, sparse                         -> roughness on glass, brass, varnish
  rings   sparse thin circles on up-facing surfaces (cups)                  -> darker, glossier ring
  fade    up-facing, nearer the window wall (sun side)                      -> desaturated, lighter
Asserts only. Run after materials.apply / hero.apply (reads their Principled sockets)."""
import bpy, math

GRIME_DEFAULT = 0.35
DUST_COL = (0.50, 0.46, 0.40, 1)
CAVITY_COL = (0.20, 0.15, 0.10, 1)
EDGE_COL = (0.62, 0.55, 0.42, 1)
SKIP = ("Cloud", "Sun", "Alps", "Terrain", "Vine", "Tree", "Cedar", "GroundNE", "Atmos", "Mote", "Bulb", "Haze", "lbl", "Lbl", "NoteInk", "Ink", "Cirrus", "Cu", "branches", "leaves", "trunk", "twig", "bark")
EXTERIOR = ("Terrain", "VineRows", "Trees", "Alps", "GroundNE", "Cloud", "Cedar", "Tree", "Sky", "Sun", "Mote", "Atmos", "Haze", "Icosphere", "Cirrus", "Cumulus")
# material-name prefix -> (dust gain, touch 0..1, finger gain, rings gain)
KIND = {"Desk": (0.5, 0.5, 1.0, 1.0), "Floor": (0.7, 0.2, 0.0, 0.0), "Rug": (0.8, 0.0, 0.0, 0.0), "Brass": (0.5, 0.6, 1.0, 0.0), "Clock_Brass": (0.5, 0.3, 1.0, 0.0),
        "Rail": (0.8, 0.1, 0.4, 0.0), "Frame": (1.0, 0.1, 0.0, 0.0), "Panel": (0.6, 0.1, 0.2, 0.0), "vintage_grandfather_clock_01": (0.8, 0.2, 0.7, 0.0),
        "Plaster": (0.2, 0.0, 0.0, 0.0), "Ceiling": (0.0, 0.0, 0.0, 0.0), "LampPaint": (0.7, 0.3, 1.0, 0.0), "Door": (0.8, 0.3, 0.8, 0.0)}


class _T:
    """Tiny node-building helper bound to one node tree."""
    def __init__(s, nt): s.nt = nt
    def node(s, idname, **kw):
        n = s.nt.nodes.new(idname)
        for k, v in kw.items(): setattr(n, k, v)
        return n
    def put(s, sock, v):
        if isinstance(v, (int, float)): sock.default_value = v
        elif isinstance(v, tuple): sock.default_value = v
        else: s.nt.links.new(v, sock)
    def math(s, op, a, b=None, c=None, clamp=False):
        n = s.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is not None: s.put(n.inputs[i], v)
        return n.outputs[0]
    def rng(s, x, a, b, c=0.0, d=1.0):
        n = s.node("ShaderNodeMapRange", clamp=True)
        s.put(n.inputs[0], x)
        for i, v in zip((1, 2, 3, 4), (a, b, c, d)): s.put(n.inputs[i], v)
        return n.outputs[0]
    def noise(s, vec, scale, w, detail):
        n = s.node("ShaderNodeTexNoise", noise_dimensions="4D")
        s.nt.links.new(vec, n.inputs["Vector"])
        n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = scale, detail
        s.put(n.inputs["W"], w)
        return n.outputs["Fac"]
    def mix(s, fac, a, b):
        n = s.node("ShaderNodeMix", data_type="RGBA")
        s.put(n.inputs[0], fac); s.put(n.inputs[6], a); s.put(n.inputs[7], b)
        return n.outputs[2]
    def vmul(s, v, k):
        n = s.node("ShaderNodeVectorMath", operation="MULTIPLY"); s.nt.links.new(v, n.inputs[0]); n.inputs[1].default_value = k if isinstance(k, tuple) else (k, k, k)
        return n.outputs[0]


def _group(win_x, room_rot):
    ng = bpy.data.node_groups.new("Grime_v2", "ShaderNodeTree")
    for name, d in (("GRIME", 1.0), ("Seed", 0.0), ("Touch", 0.0)):
        ng.interface.new_socket(name, in_out="INPUT", socket_type="NodeSocketFloat").default_value = d
    for name in ("Dust", "Cavity", "Edge", "Finger", "Rings", "Fade"):
        ng.interface.new_socket(name, in_out="OUTPUT", socket_type="NodeSocketFloat")
    t = _T(ng)
    gi, go = t.node("NodeGroupInput"), t.node("NodeGroupOutput")
    geo, oi = t.node("ShaderNodeNewGeometry"), t.node("ShaderNodeObjectInfo")
    pos, K, touch = geo.outputs["Position"], gi.outputs["GRIME"], gi.outputs["Touch"]
    seed = t.math("ADD", gi.outputs["Seed"], t.math("MULTIPLY", oi.outputs["Random"], 50.0))   # per-object variation
    nz = t.node("ShaderNodeSeparateXYZ"); ng.links.new(geo.outputs["Normal"], nz.inputs[0])
    up = t.rng(nz.outputs["Z"], 0.6, 0.97)
    ao_out = t.node("ShaderNodeAmbientOcclusion", only_local=True, samples=4); ao_out.inputs["Distance"].default_value = 0.06
    ao_in = t.node("ShaderNodeAmbientOcclusion", only_local=True, inside=True, samples=4); ao_in.inputs["Distance"].default_value = 0.012
    lo, hi = t.noise(pos, 5.0, seed, 7), t.noise(pos, 80.0, t.math("ADD", seed, 9.0), 4)
    breakup = t.rng(t.math("ADD", t.math("MULTIPLY", lo, 0.65), t.math("MULTIPLY", hi, 0.35)), 0.38, 0.62, 0.25, 1.0)
    untouched = t.math("SUBTRACT", 1.0, t.math("MULTIPLY", touch, t.rng(t.noise(pos, 9.0, t.math("ADD", seed, 3.0), 3), 0.35, 0.6)))
    dust = t.math("MULTIPLY", t.math("MULTIPLY", up, breakup), untouched)
    cavity = t.math("MULTIPLY", t.rng(t.math("SUBTRACT", 1.0, ao_out.outputs["AO"]), 0.3, 0.85), t.rng(lo, 0.3, 0.65, 0.4, 1.0))
    edge = t.math("MULTIPLY", t.rng(t.math("SUBTRACT", 1.0, ao_in.outputs["AO"]), 0.25, 0.7), t.rng(hi, 0.3, 0.6, 0.2, 1.0))
    # fingerprints: sparse voronoi blobs gated by a per-cell hash, with ridges from distorted distance
    vor = t.node("ShaderNodeTexVoronoi", voronoi_dimensions="4D", feature="F1"); vor.inputs["Scale"].default_value = 46.0
    ng.links.new(t.vmul(pos, 1.0), vor.inputs["Vector"]); t.put(vor.inputs["W"], seed)
    gate = t.rng(t.noise(pos, 3.0, t.math("ADD", seed, 21.0), 2), 0.58, 0.7)
    blob = t.rng(vor.outputs["Distance"], 0.5, 0.18)
    ridges = t.math("ADD", 0.55, t.math("MULTIPLY", t.math("SINE", t.math("MULTIPLY", vor.outputs["Distance"], 90.0)), 0.45))
    smear = t.rng(t.noise(t.vmul(pos, (1.0, 1.0, 0.3)), 14.0, t.math("ADD", seed, 30.0), 5), 0.45, 0.7)
    finger = t.math("MULTIPLY", t.math("MULTIPLY", t.math("MULTIPLY", blob, ridges), gate), t.math("ADD", 0.5, t.math("MULTIPLY", smear, 0.5)))
    # water rings: circles around sparse voronoi centres on up-facing surfaces
    v2 = t.node("ShaderNodeTexVoronoi", voronoi_dimensions="4D", feature="F1"); v2.inputs["Scale"].default_value = 6.0
    ng.links.new(pos, v2.inputs["Vector"]); t.put(v2.inputs["W"], t.math("ADD", seed, 40.0))
    r = t.math("ABSOLUTE", t.math("SUBTRACT", v2.outputs["Distance"], 0.085))
    rings = t.math("MULTIPLY", t.math("MULTIPLY", t.rng(r, 0.006, 0.0), t.rng(t.noise(pos, 4.0, t.math("ADD", seed, 50.0), 2), 0.62, 0.72)), t.rng(nz.outputs["Z"], 0.9, 0.99))
    # sun fade: up-facing, close to the window wall (room-local x)
    mp = t.node("ShaderNodeMapping", vector_type="POINT"); mp.inputs["Rotation"].default_value = (0, 0, -math.radians(room_rot)); ng.links.new(pos, mp.inputs["Vector"])
    sx = t.node("ShaderNodeSeparateXYZ"); ng.links.new(mp.outputs[0], sx.inputs[0])
    near = t.rng(sx.outputs["X"], win_x + 1.9, win_x + 0.1)
    fade = t.math("MULTIPLY", t.math("MULTIPLY", t.math("MULTIPLY", t.math("ADD", 0.35, t.math("MULTIPLY", up, 0.65)), near), t.rng(lo, 0.3, 0.7, 0.5, 1.0)), 1.0)
    for name, v in (("Dust", dust), ("Cavity", cavity), ("Edge", edge), ("Finger", finger), ("Rings", rings), ("Fade", fade)):
        ng.links.new(t.math("MULTIPLY", v, K, clamp=True), go.inputs[name])
    return ng


def _kind(m):
    n = m.name.split(".")[0]
    for k in sorted(KIND, key=len, reverse=True):
        if n.startswith(k): return KIND[k]
    return (1.0, 0.0, 0.0, 0.0)


def _wire(m, ng, strength, seed):
    nt = m.node_tree
    assert not any(n.name.startswith("GrimeV2") for n in nt.nodes), f"{m.name} already has grime"
    t = _T(nt)
    g = t.node("ShaderNodeGroup", node_tree=ng, name="GrimeV2", label="Grime v2")
    dgain, touch, fgain, rgain = _kind(m)
    g.inputs["GRIME"].default_value, g.inputs["Seed"].default_value, g.inputs["Touch"].default_value = strength, seed, touch
    mul = lambda sock, k: t.math("MULTIPLY", g.outputs[sock], k)
    dust, cavity, edge, finger, rings, fade = mul("Dust", dgain), g.outputs["Cavity"], mul("Edge", 1.0), mul("Finger", fgain), mul("Rings", rgain), g.outputs["Fade"]
    name = m.name.lower()
    bsdfs = [n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"]
    assert bsdfs, m.name
    def src(sock):
        return sock.links[0].from_socket if sock.links else tuple(sock.default_value) if sock.type == "RGBA" else sock.default_value
    def rough_add(b, amt):
        t.put(b.inputs["Roughness"], t.math("ADD", src(b.inputs["Roughness"]), amt, clamp=True))
    if "glass" in name:
        glass = [b for b in bsdfs if b.inputs["Transmission Weight"].default_value > 0.5 or b.inputs["Alpha"].links or b.inputs["Alpha"].default_value < 1]
        assert glass, f"{m.name}: no glass Principled"
        for b in glass: rough_add(b, t.math("ADD", t.math("MULTIPLY", g.outputs["Finger"], 0.10), t.math("MULTIPLY", dust, 0.05)))   # prints + faint film, no tint
        return
    for b in bsdfs:
        col = src(b.inputs["Base Color"])
        col = t.mix(t.math("MULTIPLY", fade, 0.35), col, t.mix(0.45, col, (0.62, 0.58, 0.50, 1)))   # sun fading: toward a paler, greyer version of itself
        col = t.mix(t.math("MULTIPLY", cavity, 0.35), col, CAVITY_COL)
        col = t.mix(t.math("MULTIPLY", edge, 0.22), col, EDGE_COL)
        col = t.mix(t.math("MULTIPLY", dust, 0.30), col, DUST_COL)
        col = t.mix(t.math("MULTIPLY", rings, 0.10), col, CAVITY_COL)
        t.put(b.inputs["Base Color"], col)
        r = src(b.inputs["Roughness"])
        r = t.math("ADD", r, t.math("MULTIPLY", t.math("SUBTRACT", 0.9, r), t.math("MULTIPLY", dust, 0.5)), clamp=True)   # dust toward matte
        r = t.math("SUBTRACT", r, t.math("ADD", t.math("MULTIPLY", edge, 0.12), t.math("MULTIPLY", rings, 0.08)), clamp=True)   # rubbed edges, wet rings: glossier
        r = t.math("ADD", r, t.math("MULTIPLY", finger, 0.18), clamp=True)   # prints: duller
        t.put(b.inputs["Roughness"], r)
        assert not b.inputs["Sheen Weight"].links
        t.put(b.inputs["Sheen Weight"], t.math("ADD", b.inputs["Sheen Weight"].default_value, t.math("MULTIPLY", dust, 0.35)))
        b.inputs["Sheen Roughness"].default_value, b.inputs["Sheen Tint"].default_value = 0.5, DUST_COL
        if not b.inputs["Coat Weight"].links and b.inputs["Coat Weight"].default_value > 0.01:
            t.put(b.inputs["Coat Weight"], t.math("MULTIPLY", b.inputs["Coat Weight"].default_value, t.math("SUBTRACT", 1.0, t.math("ADD", t.math("MULTIPLY", dust, 0.5), t.math("MULTIPLY", edge, 0.5)))))
        if not b.inputs["Metallic"].links and b.inputs["Metallic"].default_value > 0.01:
            t.put(b.inputs["Metallic"], t.math("MULTIPLY", b.inputs["Metallic"].default_value, t.math("SUBTRACT", 1.0, t.math("MULTIPLY", dust, 0.4))))


def apply(scene, strength=GRIME_DEFAULT, seed=7, win_x=-1.7, room_rot=0.0):
    """strength = the global GRIME knob. win_x/room_rot: window-wall x and room rotation (deg) in room-local space for the sun-fade gradient."""
    assert 0.0 < strength <= 1.0 and scene.render.engine == "CYCLES", "GRIME in (0,1]; AO node needs Cycles"
    mats = {}
    for o in scene.objects:
        if o.type != "MESH" or o.hide_render or o.name.startswith(EXTERIOR): continue
        for sl in o.material_slots:
            m = sl.material
            if m and m.use_nodes and not m.name.startswith(SKIP) and any(n.bl_idname == "ShaderNodeBsdfPrincipled" for n in m.node_tree.nodes):
                mats[m.name] = m
    assert mats
    ng = _group(win_x, room_rot)
    for i, m in enumerate(mats.values()): _wire(m, ng, strength, float(seed) + i * 1.7)
    print(f"grime v2: {len(mats)} materials, GRIME={strength}, seed={seed}")
    return len(mats)
