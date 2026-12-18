"""Subtle, seeded surface wear. apply(scene, strength=1.0) wires a "Grime_Masks" node group into existing Principled materials:
  dust   - up-facing (world normal Z) x local AO x multi-octave noise: pale albedo, rougher, a little sheen, slightly less metallic
  grime  - local-AO cavities x noise: mild darkening of albedo
  smudge - streaky noise: extra roughness on glass and brass only
strength scales all three masks. Asserts, no error handling."""
import bpy

DUST_COL = (0.50, 0.46, 0.40, 1)
GRIME_COL = (0.28, 0.23, 0.18, 1)
DUST_GAIN = {"Desk": 0.6, "Floor": 0.6, "Rug": 0.6}   # worked surfaces collect less
SKIP = ("Cloud", "Sun", "Alps", "Terrain", "Vine", "Tree", "Cedar", "GroundNE", "Atmos", "Mote", "Bulb", "Haze", "lbl", "Lbl", "NoteInk", "Ink")
EXTERIOR = ("Terrain", "VineRows", "Trees", "Alps", "GroundNE", "Cloud", "Cedar", "Tree", "Sky", "Sun", "Mote", "Atmos", "Haze")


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
        for i, v in zip((1, 2, 3, 4), (a, b, c, d)): n.inputs[i].default_value = v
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


def _group():
    ng = bpy.data.node_groups.new("Grime_Masks", "ShaderNodeTree")
    for name, default in (("Strength", 1.0), ("Seed", 0.0)):
        ng.interface.new_socket(name, in_out="INPUT", socket_type="NodeSocketFloat").default_value = default
    for name in ("Dust", "Grime", "Smudge"):
        ng.interface.new_socket(name, in_out="OUTPUT", socket_type="NodeSocketFloat")
    t = _T(ng)
    gi, go = t.node("NodeGroupInput"), t.node("NodeGroupOutput")
    geo = t.node("ShaderNodeNewGeometry")
    pos, seed, k = geo.outputs["Position"], gi.outputs["Seed"], gi.outputs["Strength"]
    nz = t.node("ShaderNodeSeparateXYZ"); ng.links.new(geo.outputs["Normal"], nz.inputs[0])
    ao = t.node("ShaderNodeAmbientOcclusion", only_local=True, samples=4)
    ao.inputs["Distance"].default_value = 0.1
    occ = t.math("SUBTRACT", 1.0, ao.outputs["AO"])
    n_lo = t.noise(pos, 6.0, seed, 8)                      # broad patches
    n_hi = t.noise(pos, 70.0, t.math("ADD", seed, 10.0), 4)  # fine speckle
    breakup = t.rng(t.math("ADD", t.math("MULTIPLY", n_lo, 0.65), t.math("MULTIPLY", n_hi, 0.35)), 0.38, 0.62, 0.3, 1.0)
    up = t.rng(nz.outputs["Z"], 0.55, 0.95)
    dust = t.math("MULTIPLY", t.math("MULTIPLY", up, t.math("ADD", 0.6, t.math("MULTIPLY", occ, 0.4))), breakup)
    grime = t.math("MULTIPLY", t.rng(occ, 0.25, 0.8), t.rng(n_lo, 0.35, 0.65, 0.4, 1.0))
    sv = t.node("ShaderNodeVectorMath", operation="MULTIPLY"); ng.links.new(pos, sv.inputs[0]); sv.inputs[1].default_value = (2.0, 2.0, 0.6)  # vertical wipe streaks
    smudge = t.math("MULTIPLY", t.rng(t.noise(sv.outputs[0], 5.0, t.math("ADD", seed, 20.0), 6), 0.45, 0.7), t.rng(n_hi, 0.3, 0.7, 0.5, 1.0))
    for name, v in (("Dust", dust), ("Grime", grime), ("Smudge", smudge)):
        ng.links.new(t.math("MULTIPLY", v, k, clamp=True), go.inputs[name])
    return ng


def _wire(m, ng, strength, seed):
    nt = m.node_tree
    assert not any(n.name.startswith("GrimeMasks") for n in nt.nodes), f"{m.name} already has grime"
    t = _T(nt)
    g = t.node("ShaderNodeGroup", node_tree=ng, name="GrimeMasks", label="Grime masks")
    g.inputs["Strength"].default_value, g.inputs["Seed"].default_value = strength, seed
    gain = DUST_GAIN.get(m.name.split(".")[0], 1.0)
    dust, grime, smudge = t.math("MULTIPLY", g.outputs["Dust"], gain), g.outputs["Grime"], g.outputs["Smudge"]
    name = m.name.lower()
    bsdfs = [n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"]
    assert bsdfs, m.name
    def src(sock):
        return sock.links[0].from_socket if sock.links else tuple(sock.default_value) if sock.type == "RGBA" else sock.default_value
    def rough_add(b, amt):   # roughness += smudge * amt
        t.put(b.inputs["Roughness"], t.math("ADD", src(b.inputs["Roughness"]), t.math("MULTIPLY", smudge, amt), clamp=True))
    if name.startswith("glasscyl"):   # lookdev/farm.py window glass carries its own (weak, arc-shaped, grazing-only) wipe marks
        return
    if "glass" in name:
        glass = [b for b in bsdfs if b.inputs["Transmission Weight"].default_value > 0.5 or b.inputs["Alpha"].links or b.inputs["Alpha"].default_value < 1]   # transmissive or alpha-blended
        if not glass:   # opaque cased glass (lamp shade, furniture2): carries its own dust; smudge roughness only
            assert m.name.startswith("ShadeGreenGlass"), f"{m.name}: no glass Principled"
            glass = bsdfs
        for b in glass: rough_add(b, 0.08)
        return
    for b in bsdfs:
        col = t.mix(t.math("MULTIPLY", grime, 0.4), src(b.inputs["Base Color"]), GRIME_COL)
        col = t.mix(t.math("MULTIPLY", dust, 0.4), col, DUST_COL)
        t.put(b.inputs["Base Color"], col)
        r = src(b.inputs["Roughness"])
        r = t.math("ADD", r, t.math("MULTIPLY", t.math("SUBTRACT", 0.9, r), t.math("MULTIPLY", dust, 0.6)), clamp=True)   # toward 0.9
        t.put(b.inputs["Roughness"], r)
        own_sheen = bool(b.inputs["Sheen Weight"].links)   # e.g. furniture2 wax: keep its sheen tint/roughness, only add dust on top
        t.put(b.inputs["Sheen Weight"], t.math("ADD", src(b.inputs["Sheen Weight"]), t.math("MULTIPLY", dust, 0.5), clamp=True))
        if not own_sheen:
            b.inputs["Sheen Roughness"].default_value = 0.5
            b.inputs["Sheen Tint"].default_value = DUST_COL
        if not b.inputs["Metallic"].links and b.inputs["Metallic"].default_value > 0.01:
            t.put(b.inputs["Metallic"], t.math("MULTIPLY", b.inputs["Metallic"].default_value, t.math("SUBTRACT", 1.0, t.math("MULTIPLY", dust, 0.5))))
        if "brass" in name:
            rough_add(b, 0.25)


ROOM_R = 4.5   # m from the room origin; the headon2 room is 3.4 x 3.8 x 3.1 centred on it


def _outdoors(o):
    from mathutils import Vector
    c = o.matrix_world @ (sum((Vector(b) for b in o.bound_box), Vector()) / 8)
    return c.length > ROOM_R


def apply(scene, strength=1.0, seed=7):
    assert 0.0 < strength <= 2.0 and scene.render.engine == "CYCLES", "AO node needs Cycles"
    mats = {}
    for o in scene.objects:
        if o.type != "MESH" or o.hide_render or o.name.startswith(EXTERIOR): continue
        if _outdoors(o): continue   # grime is an interior pass: anything centred outside the room (hills, meadow, settlements...) is skipped by position, not by name
        for sl in o.material_slots:
            m = sl.material
            if m and m.use_nodes and not m.name.startswith(SKIP) and any(n.bl_idname == "ShaderNodeBsdfPrincipled" for n in m.node_tree.nodes):
                mats[m.name] = m
    assert mats
    for nm in ("Hills", "HillsNear", "MeadowGround"):
        o = scene.objects.get(nm)
        assert o is None or _outdoors(o), f"grime would dust exterior {nm}"
    ng = _group()
    for m in mats.values(): _wire(m, ng, strength, float(seed))
    print(f"grime: {len(mats)} materials, strength={strength}, seed={seed}")
    return len(mats)
