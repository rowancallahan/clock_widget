"""Interior Fable polish (--int ...,polish_int, last). Shading only, no geometry.

1. Old wax on every interior wood: lower F0, Fresnel-capped at grazing, broad specular lobe (roughness floor), weak rough
   coat, warm sheen (tacky wax holding dust), slow hand-polish patchiness.
2. Hand wear and contact dirt on the chair (the wood.py furniture carries its own wear attributes): AO-darkened joints,
   lighter rubbed arrises (pointiness) in the hand band 0.6-1.5 m.
3. Mop/shoe scuff band on the bottom 9 cm of the floor-standing furniture.

The material and grime passes run after the --int hooks and rewrite the same sockets, so apply() defers the work by wrapping
B.repair_images (the last build step before the save). polish() also runs standalone on a saved .blend (see __main__).
Asserts only, no try/except."""
import bpy

WAX = ("Walnut", "Chestnut", "ScuroWood", "LintelWood", "Det_KeyWood", "vintage_grandfather_clock_01")   # name prefixes
NOT_WAX = ("vintage_grandfather_clock_01_glass",)
HAND = ("Chestnut",)   # chair only. Tried and dropped: shutters (pointiness x noise speckles the narrow edge faces, "camo"); lintels and dial unverified
FEET = ("Walnut", "Chestnut", "vintage_grandfather_clock_01")   # stand on the floor (desk, shelf, chair, clock)
F0, GRAZE_CUT, R_LO, R_HI, COAT_MAX, COAT_R, SHEEN = 0.34, 0.6, 0.52, 0.78, 0.07, 0.5, 0.16
WAX_TINT = (0.80, 0.62, 0.42, 1.0)


class T:
    def __init__(s, nt): s.nt = nt
    def node(s, idname, **kw):
        n = s.nt.nodes.new(idname)
        for k, v in kw.items(): setattr(n, k, v)
        return n
    def put(s, sock, v):
        for l in list(sock.links): s.nt.links.remove(l)
        if isinstance(v, bpy.types.NodeSocket): s.nt.links.new(v, sock)
        else: sock.default_value = v
    def math(s, op, a, b=None, c=None, clamp=False):
        n = s.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is not None: s.put(n.inputs[i], v)
        return n.outputs[0]
    def rng(s, x, a, b, c=0.0, d=1.0):
        n = s.node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        for i, v in enumerate((x, a, b, c, d)): s.put(n.inputs[i], v)
        return n.outputs[0]
    def mix(s, fac, a, b):
        n = s.node("ShaderNodeMix", data_type="RGBA")
        for k, v in ((0, fac), (6, a), (7, b)): s.put(n.inputs[k], v)
        return n.outputs[2]
    def noise(s, scale, detail=2.0, coord="Object"):
        n = s.node("ShaderNodeTexNoise")
        s.put(n.inputs["Vector"], s.node("ShaderNodeTexCoord").outputs[coord]); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail
        return n.outputs["Fac"]


def _src(sock):
    return sock.links[0].from_socket if sock.links else tuple(sock.default_value) if sock.type == "RGBA" else sock.default_value


def wax(m):
    """Old, mildly tacky wax: dull broad highlight that never turns into a mirror at grazing angles, plus a warm sheen."""
    t = T(m.node_tree); bs = [n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"]
    assert bs, m.name
    facing = t.node("ShaderNodeLayerWeight"); facing.inputs["Blend"].default_value = 0.5
    cap = t.math("SUBTRACT", 1.0, t.math("MULTIPLY", t.rng(facing.outputs["Facing"], 0.35, 0.95), GRAZE_CUT))   # 1 head-on -> 0.4 at grazing
    patch = t.math("MULTIPLY", t.math("SUBTRACT", t.noise(3.5, 3.0), 0.5), 0.10)                               # hand-polish patchiness, +-0.05, ~30 cm
    for b in bs:
        assert b.inputs["Metallic"].links or b.inputs["Metallic"].default_value < 0.5 or m.name.startswith("vintage"), m.name
        r = _src(b.inputs["Roughness"])
        r = t.math("ADD", t.rng(r, 0.30, 0.80, R_LO, R_HI), patch) if isinstance(r, bpy.types.NodeSocket) else t.math("ADD", max(R_LO, min(R_HI, r)), patch)
        metal = _src(b.inputs["Metallic"])   # atlas materials (clock dial): the wax stays off the metal texels
        if isinstance(metal, bpy.types.NodeSocket):
            keep = t.node("ShaderNodeMix", data_type="FLOAT"); t.put(keep.inputs[0], metal); t.put(keep.inputs[2], r); t.put(keep.inputs[3], _src(b.inputs["Roughness"])); r = keep.outputs[0]
        t.put(b.inputs["Roughness"], r)
        t.put(b.inputs["Specular IOR Level"], t.math("MULTIPLY", cap, F0))
        cw = _src(b.inputs["Coat Weight"])
        if isinstance(cw, bpy.types.NodeSocket) or cw > 0:
            t.put(b.inputs["Coat Weight"], t.math("MULTIPLY", t.math("MINIMUM", cw, COAT_MAX), cap))
        b.inputs["Coat Roughness"].default_value = COAT_R
        t.put(b.inputs["Sheen Weight"], t.math("ADD", _src(b.inputs["Sheen Weight"]), SHEEN))
        b.inputs["Sheen Roughness"].default_value = 0.55
        t.put(b.inputs["Sheen Tint"], t.mix(0.5, _src(b.inputs["Sheen Tint"]), WAX_TINT))


def hands(m):
    """Contact dirt in the joints and rubbed, lighter, slightly smoother arrises where hands reach (0.6-1.5 m above the floor)."""
    t = T(m.node_tree); bs = [n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"]
    ao = t.node("ShaderNodeAmbientOcclusion", samples=4); ao.inputs["Distance"].default_value = 0.035
    dirt = t.rng(ao.outputs["AO"], 0.35, 0.95, 0.5, 0.0)                                                        # 0.5 in tight joints
    geo = t.node("ShaderNodeNewGeometry")
    z = t.node("ShaderNodeSeparateXYZ"); t.put(z.inputs[0], geo.outputs["Position"])
    band = t.math("MULTIPLY", t.rng(z.outputs["Z"], 0.55, 0.85), t.rng(z.outputs["Z"], 1.7, 1.3))               # world z: the room floor is z = 0
    edge = t.math("MULTIPLY", t.rng(geo.outputs["Pointiness"], 0.52, 0.60), t.rng(t.noise(55.0, 4.0), 0.38, 0.62))
    rub = t.math("MULTIPLY", edge, t.math("MULTIPLY_ADD", band, 0.75, 0.25))                                    # a little everywhere, mostly in the hand band
    for b in bs:
        col = _src(b.inputs["Base Color"])
        col = t.mix(t.math("MULTIPLY", dirt, 0.7), col, (0.035, 0.026, 0.018, 1.0))
        lift = t.node("ShaderNodeVectorMath", operation="SCALE"); t.put(lift.inputs[0], col); lift.inputs["Scale"].default_value = 2.6
        t.put(b.inputs["Base Color"], t.mix(t.math("MULTIPLY", rub, 0.75), col, lift.outputs[0]))
        t.put(b.inputs["Roughness"], t.math("MULTIPLY_ADD", rub, -0.10, t.math("MULTIPLY_ADD", dirt, 0.2, _src(b.inputs["Roughness"])), clamp=True))


def feet(m):
    """Bottom 9 cm of anything standing on the floor: mop water and shoe scuffs leave the wood greyer, drier and wax-free."""
    t = T(m.node_tree)
    z = t.node("ShaderNodeSeparateXYZ"); t.put(z.inputs[0], t.node("ShaderNodeNewGeometry").outputs["Position"])
    k = t.math("MULTIPLY", t.rng(z.outputs["Z"], 0.09, 0.005), t.rng(t.noise(40.0, 3.0), 0.25, 0.7, 0.45, 1.0))   # ragged tide line
    for b in [n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"]:
        t.put(b.inputs["Base Color"], t.mix(t.math("MULTIPLY", k, 0.55), _src(b.inputs["Base Color"]), (0.115, 0.098, 0.082, 1.0)))
        t.put(b.inputs["Roughness"], t.math("MULTIPLY_ADD", k, 0.2, _src(b.inputs["Roughness"]), clamp=True))
        t.put(b.inputs["Sheen Weight"], t.math("MULTIPLY", _src(b.inputs["Sheen Weight"]), t.math("SUBTRACT", 1.0, t.math("MULTIPLY", k, 0.8))))


def polish():
    used = {sl.material.name: sl.material for o in bpy.data.objects if o.type == "MESH" and not o.hide_render for sl in o.material_slots if sl.material}
    woods = [m for n, m in sorted(used.items()) if n.startswith(WAX) and not n.startswith(NOT_WAX)]
    assert len(woods) >= 8, [m.name for m in woods]
    for m in woods:
        assert not m.get("polish_int"), f"{m.name} polished twice"
        m["polish_int"] = 1
        wax(m)
        if m.name.startswith(HAND): hands(m)
        if m.name.startswith(FEET): feet(m)
    print(f"polish_int: old wax on {len(woods)} woods, hand wear on {sum(m.name.startswith(HAND) for m in woods)}", flush=True)


def apply(B, room, el, az):
    late = B.repair_images   # materials.apply and grime.apply run after the --int hooks: polish right after them
    def repair_then_polish():
        late(); polish()
    B.repair_images = repair_then_polish


if __name__ == "__main__":   # python polish_int.py in.blend out.blend
    import sys
    bpy.ops.wm.open_mainfile(filepath=sys.argv[1]); polish(); bpy.ops.wm.save_as_mainfile(filepath=sys.argv[2])
