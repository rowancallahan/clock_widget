"""Pile rug for build.py (--int rug). Keeps the 'Rug' box (2.0 x 3.0 x 0.01, DIMENSIONS.md) as the woven foundation and adds:
 - RugPile: geometry-nodes wool tufts (distribute points on a grid in the rug's local frame -> tilted tapered tufts, realised), shorter where worn;
 - shading on the existing procedural Persian pattern: knot-grid bump (Turkish-knot rows with row offset), sheen, pile-direction brightness,
   worn patches that show the cream foundation, abraded border edges;
 - RugFringe: twisted warp-thread fringe at both short ends (a separate curve object, outside the 2 x 3 body)."""
import bpy, math, random
from mathutils import Vector


def _links(nt, a, b): nt.links.new(a, b)


def shade(B, rug):
    m = rug.material_slots[0].material
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    base_in = b.inputs["Base Color"].links[0].from_socket
    tc = nt.nodes.new("ShaderNodeTexCoord"); sp = nt.nodes.new("ShaderNodeSeparateXYZ"); _links(nt, tc.outputs["Object"], sp.inputs[0])
    # knot grid: ~8 knots/cm along x (warp), rows every 3 mm, alternate rows offset by half a knot
    def M(op, x, y=None, cl=False):
        n = nt.nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = cl
        for k, v in enumerate((x, y)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[k].default_value = v
            else: _links(nt, v, n.inputs[k])
        return n.outputs[0]
    row = M("FLOOR", M("MULTIPLY", sp.outputs[1], 330.0))                                 # row index along y
    off = M("MULTIPLY", M("MODULO", row, 2.0), 0.5)
    ku = M("ADD", M("MULTIPLY", sp.outputs[0], 280.0), off)                              # knot coordinate along x
    fu = M("SUBTRACT", ku, M("FLOOR", ku)); fv = M("SUBTRACT", M("MULTIPLY", sp.outputs[1], 330.0), row)
    knot = M("MULTIPLY", M("SINE", M("MULTIPLY", fu, math.pi)), M("SINE", M("MULTIPLY", fv, math.pi)))   # domed knot
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 700.0; nz.inputs["Detail"].default_value = 3.0; _links(nt, tc.outputs["Object"], nz.inputs["Vector"])
    # worn patches: low-frequency noise x edge proximity of the long/short border
    wn = nt.nodes.new("ShaderNodeTexNoise"); wn.inputs["Scale"].default_value = 3.2; wn.inputs["Detail"].default_value = 7.0; _links(nt, tc.outputs["Object"], wn.inputs["Vector"])
    ax = M("DIVIDE", M("ABSOLUTE", sp.outputs[0]), B.RUG_W / 2); ay = M("DIVIDE", M("ABSOLUTE", sp.outputs[1]), B.RUG_D / 2)
    edge = M("MAXIMUM", M("MULTIPLY", ax, 1.0), M("MULTIPLY", ay, 1.0))
    edgew = M("SUBTRACT", edge, 0.94, True)                                                # 0..0.06 -> abraded rim
    patch = M("MULTIPLY", M("SUBTRACT", wn.outputs["Fac"], 0.60, True), 4.0, True)
    wear = M("MAXIMUM", M("MULTIPLY", edgew, 14.0, True), M("MULTIPLY", patch, M("ADD", 0.10, M("MULTIPLY", M("MAXIMUM", ax, ay), 0.5))), )
    wear = M("MINIMUM", wear, 1.0)
    mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; _links(nt, wear, mx.inputs[0])
    _links(nt, base_in, mx.inputs[6]); mx.inputs[7].default_value = (0.13, 0.085, 0.05, 1)     # worn: cream foundation showing through
    ko = nt.nodes.new("ShaderNodeMix"); ko.data_type, ko.blend_type = "RGBA", "MULTIPLY"; ko.inputs[0].default_value = 1.0
    _links(nt, mx.outputs[2], ko.inputs[6])
    sh = M("MULTIPLY", M("ADD", 0.55, M("MULTIPLY", knot, 0.55)), 1.8)                                           # knot crowns catch light, interstices darker
    ko.inputs[7].default_value = (1, 1, 1, 1)
    shc = nt.nodes.new("ShaderNodeCombineColor"); [_links(nt, sh, shc.inputs[i]) for i in range(3)]
    _links(nt, shc.outputs[0], ko.inputs[7])
    _links(nt, ko.outputs[2], b.inputs["Base Color"])
    for l in list(b.inputs["Normal"].links): nt.links.remove(l)
    hgt = M("ADD", M("MULTIPLY", knot, 1.0), M("MULTIPLY", nz.outputs["Fac"], 0.35))
    hgt = M("MULTIPLY", hgt, M("SUBTRACT", 1.0, M("MULTIPLY", wear, 0.7)))
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 1.0; bp.inputs["Distance"].default_value = 0.002
    _links(nt, hgt, bp.inputs["Height"]); _links(nt, bp.outputs[0], b.inputs["Normal"])
    b.inputs["Sheen Weight"].default_value = 0.3; b.inputs["Sheen Roughness"].default_value = 0.5; b.inputs["Sheen Tint"].default_value = (0.8, 0.4, 0.3, 1)
    b.inputs["Roughness"].default_value = 0.9
    return m


def pile(B, room, rug, mat):
    # foundation grid in the rug's local frame, top of the 0.01 box
    me = bpy.data.meshes.new("RugPileGrid")
    me.from_pydata([(-B.RUG_W / 2, -B.RUG_D / 2, 0.0), (B.RUG_W / 2, -B.RUG_D / 2, 0.0), (B.RUG_W / 2, B.RUG_D / 2, 0.0), (-B.RUG_W / 2, B.RUG_D / 2, 0.0)], [], [(0, 1, 2, 3)])
    me.update()
    o = bpy.data.objects.new("RugPile", me); bpy.context.scene.collection.objects.link(o)
    o.parent = rug.parent; o.location = (rug.location.x, rug.location.y, 0.006); o.rotation_euler = rug.rotation_euler
    me.materials.append(mat)
    # tuft: tapered 3-sided blade, base at origin, 11 mm tall
    tf = bpy.data.meshes.new("Tuft")
    h = 0.009
    tf.from_pydata([(-0.0013, -0.0008, 0), (0.0013, -0.0008, 0), (0.0, 0.0013, 0), (0.0, 0.0, h)], [], [(0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)]); tf.update()
    tfo = bpy.data.objects.new("RugTuft", tf); bpy.context.scene.collection.objects.link(tfo); tfo.hide_render = True; tfo.hide_viewport = True
    ng = bpy.data.node_groups.new("RugPileGN", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry"); ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes; L = ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    dist = N.new("GeometryNodeDistributePointsOnFaces"); dist.distribute_method = "RANDOM"; dist.inputs["Density"].default_value = 90000.0; dist.inputs["Seed"].default_value = 3
    ino = N.new("GeometryNodeObjectInfo"); ino.inputs["Object"].default_value = tfo; ino.transform_space = "RELATIVE"
    inst = N.new("GeometryNodeInstanceOnPoints")
    rr = N.new("FunctionNodeRandomValue"); rr.data_type = "FLOAT_VECTOR"; rr.inputs["Min"].default_value = (-0.3, -0.3, 0.0); rr.inputs["Max"].default_value = (0.3, 0.3, 6.28)
    rs = N.new("FunctionNodeRandomValue"); rs.data_type = "FLOAT"; rs.inputs["Min"].default_value = 0.65; rs.inputs["Max"].default_value = 1.25; rs.inputs["Seed"].default_value = 9
    # shorter pile where worn: noise at the point position
    pos = N.new("GeometryNodeInputPosition"); nzt = N.new("ShaderNodeTexNoise"); nzt.inputs["Scale"].default_value = 3.2; nzt.inputs["Detail"].default_value = 7.0
    L.new(pos.outputs[0], nzt.inputs["Vector"])
    mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 0.52; mr.inputs["From Max"].default_value = 0.68; mr.inputs["To Min"].default_value = 1.0; mr.inputs["To Max"].default_value = 0.35; mr.clamp = True
    L.new(nzt.outputs["Fac"], mr.inputs["Value"])
    mul = N.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; L.new(rs.outputs[0], mul.inputs[0]); L.new(mr.outputs["Result"], mul.inputs[1])
    cs = N.new("ShaderNodeCombineXYZ"); L.new(mul.outputs[0], cs.inputs["Z"]); cs.inputs["X"].default_value = 1.0; cs.inputs["Y"].default_value = 1.0
    cs2 = N.new("ShaderNodeCombineXYZ"); L.new(mul.outputs[0], cs2.inputs["Z"]); L.new(mul.outputs[0], cs2.inputs["X"]); L.new(mul.outputs[0], cs2.inputs["Y"])
    real = N.new("GeometryNodeRealizeInstances")
    L.new(gi.outputs[0], dist.inputs["Mesh"]); L.new(dist.outputs["Points"], inst.inputs["Points"]); L.new(ino.outputs["Geometry"], inst.inputs["Instance"])
    L.new(rr.outputs[0], inst.inputs["Rotation"]); L.new(cs2.outputs[0], inst.inputs["Scale"])
    sm = N.new("GeometryNodeSetMaterial"); sm.inputs["Material"].default_value = mat
    L.new(inst.outputs[0], real.inputs[0]); L.new(real.outputs[0], sm.inputs["Geometry"]); L.new(sm.outputs[0], go.inputs[0])
    md = o.modifiers.new("GN", "NODES"); md.node_group = ng
    return o


def fringe(B, room, rug, rnd):
    cu = bpy.data.curves.new("RugFringe", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.0017; cu.bevel_resolution = 1; cu.resolution_u = 4
    n = 180
    for end in (-1, 1):
        for i in range(n):
            x = -B.RUG_W / 2 + 0.01 + (B.RUG_W - 0.02) * (i + rnd.uniform(-0.25, 0.25)) / (n - 1)
            L = rnd.uniform(0.07, 0.10); sp = cu.splines.new("POLY"); sp.points.add(7)
            tw = rnd.uniform(-0.03, 0.03)
            for k in range(8):
                t = k / 7
                y = end * (B.RUG_D / 2 - 0.004 + t * L)
                sp.points[k].co = (x + tw * t + 0.004 * math.sin(t * 5 + i) * t, y, 0.0035 - 0.0025 * t * t + rnd.uniform(-0.0004, 0.0004), 1)
    o = bpy.data.objects.new("RugFringe", cu); bpy.context.scene.collection.objects.link(o)
    o.parent = rug.parent; o.location = rug.location; o.rotation_euler = rug.rotation_euler
    m = bpy.data.materials.new("RugFringeMat"); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.55, 0.45, 0.30, 1); b.inputs["Roughness"].default_value = 0.9; b.inputs["Sheen Weight"].default_value = 0.5
    tc = nt.nodes.new("ShaderNodeTexCoord"); nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3500.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"]); bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.6; bp.inputs["Distance"].default_value = 0.0008
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    cu.materials.append(m)
    return o


def apply(B, room):
    rug = bpy.data.objects["Rug"]
    mat = shade(B, rug)
    p = pile(B, room, rug, mat)
    f = fringe(B, room, rug, random.Random(11))
    print("rug: pile + fringe added", flush=True)
