"""Small lived-in details: efflorescence (white mineral bloom) on the terracotta pot, one yellowing leaf. Materials only. apply(B, room, el=None, az=None)."""
import bpy, numpy as np
from mathutils import Vector
from books import M, mr, mixc, noise


def blend_into(m, mask_fn, col, rough_add=0.0):
    nt = m.node_tree; b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"); l = b.inputs["Base Color"].links
    old = l[0].from_socket if l else b.inputs["Base Color"].default_value
    tc = nt.nodes.new("ShaderNodeTexCoord"); k = mask_fn(nt, tc.outputs["Object"]); nt.links.new(mixc(nt, k, old if l else tuple(old)[:3], col), b.inputs["Base Color"])
    if rough_add:
        r = b.inputs["Roughness"].links; ro = r[0].from_socket if r else b.inputs["Roughness"].default_value
        nt.links.new(M(nt, "ADD", ro, M(nt, "MULTIPLY", k, rough_add), clamp=True), b.inputs["Roughness"])


def apply(B, room, el=None, az=None):
    pot = bpy.data.materials["potted_plant_02_pot"]; po = bpy.data.objects["DeskPlant_0"]; zmax = max(v.co.z for v in po.data.vertices); zmin = min(v.co.z for v in po.data.vertices)
    def bloom(nt, P):
        sx = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(P, sx.inputs[0])
        zt = mr(nt, sx.outputs["Z"], zmin + 0.78 * (zmax - zmin), zmax, 0.0, 1.0)                    # worst under the rim, where water wicks out
        zb = mr(nt, sx.outputs["Z"], zmin + 0.25 * (zmax - zmin), zmin, 0.0, 0.5)
        return M(nt, "MULTIPLY", M(nt, "MAXIMUM", zt, zb), mr(nt, noise(nt, P, 55, 5), 0.42, 0.62, 0.0, 0.85), clamp=True)
    blend_into(pot, bloom, (0.78, 0.76, 0.70), 0.35)
    lf = bpy.data.objects["DeskPlant_1"]; vs = lf.data.vertices; v = max(vs, key=lambda q: (Vector((q.co.x, q.co.y, 0)).length - 3 * q.co.z))        # an outer, low leaf tip
    c = v.co.copy()
    def yellow(nt, P):
        vm = nt.nodes.new("ShaderNodeVectorMath"); vm.operation = "DISTANCE"; vm.inputs[1].default_value = tuple(c); nt.links.new(P, vm.inputs[0])
        return M(nt, "MULTIPLY", mr(nt, vm.outputs["Value"], 0.07, 0.025, 0.0, 1.0), mr(nt, noise(nt, P, 30, 3), 0.25, 0.6, 0.6, 1.0), clamp=True)
    blend_into(bpy.data.materials["potted_plant_02_leaves"], yellow, (0.46, 0.36, 0.06))
    print("props: pot efflorescence, yellowing leaf at", tuple(round(x, 3) for x in c))
