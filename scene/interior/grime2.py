"""Use-and-age grime that belongs to particular places (called last by details.apply; D = the details module, its helpers are reused).
- dust on up-facing faces of the bookcase, clock, dado/skirting caps, cornice, beams, board frame and window frame; materials shared
  with objects that stay clean (e.g. Walnut on the desk) are copied first; clean footprints under the crank key and where a glass stood
- soot/heat plume on the plaster above the desk lamp
- hand-grease halo round the rotary switch
- chair-back dents and rubs on the N wall dado rail
Asserts only."""
import bpy, fnmatch, math
from mathutils import Vector

DUST = [("BkUnder_*", 0.6), ("Clock_Body", 0.7), ("Rail_*", 0.7), ("Cornice_*", 0.8), ("Beam_*", 0.8), ("BoardFrame_*", 0.7), ("Win_*", 0.5)]
SKIP = ["*book*", "*hole*", "*pin*", "*Glass*", "Det_*"]
DUST_COL = (0.53, 0.48, 0.39)   # warm grey-beige felted dust (reads blue if too neutral under the 2700 K lamp)


def _match(o, pat):
    return o.type == "MESH" and fnmatch.fnmatch(o.name, pat) and not any(fnmatch.fnmatch(o.name.lower(), s.lower()) for s in SKIP)


def _dust(m, strength, cleans):
    """Mix dust into Base Color/Roughness by up-facing normal x world noise x strength, minus the clean footprints
    (each = (empty, kind, size): 'rect' half sizes (hx, hy) or 'disc' radius, in the empty's local XY)."""
    nt = m.node_tree; L = nt.links.new; N = nt.nodes.new
    bs = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"]
    assert len(bs) <= 1, (m.name, len(bs))
    if not bs:   # pure glass/emission materials take no dust layer
        return False
    b = bs[0]
    def src(name):
        i = b.inputs[name]
        if i.is_linked:
            return i.links[0].from_socket
        v = N("ShaderNodeValue") if name == "Roughness" else N("ShaderNodeRGB")
        v.outputs[0].default_value = i.default_value
        return v.outputs[0]
    def mr(x, a, b_, c=0.0, d=1.0):
        n = N("ShaderNodeMapRange"); n.inputs[1].default_value, n.inputs[2].default_value, n.inputs[3].default_value, n.inputs[4].default_value = a, b_, c, d
        L(x, n.inputs[0]); return n.outputs[0]
    def mul(x, y):
        n = N("ShaderNodeMath"); n.operation = "MULTIPLY"
        L(x, n.inputs[0]) if not isinstance(x, float) else None; n.inputs[0].default_value = x if isinstance(x, float) else 0
        L(y, n.inputs[1]); return n.outputs[0]
    geo = N("ShaderNodeNewGeometry")
    sz = N("ShaderNodeSeparateXYZ"); L(geo.outputs["Normal"], sz.inputs[0])
    nz = N("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 260.0; nz.inputs["Detail"].default_value = 8
    L(geo.outputs["Position"], nz.inputs["Vector"])
    cov = mul(mr(sz.outputs["Z"], 0.6, 0.9), mr(nz.outputs["Fac"], 0.35, 0.7, 0.55, 1.0))
    cov = mul(strength * 0.42, cov)   # a thin film: wood and grain must still read through
    for emp, kind, size in cleans:
        tc = N("ShaderNodeTexCoord"); tc.object = emp
        sp = N("ShaderNodeSeparateXYZ"); L(tc.outputs["Object"], sp.inputs[0])
        if kind == "rect":
            ax, ay = N("ShaderNodeMath"), N("ShaderNodeMath"); ax.operation = ay.operation = "ABSOLUTE"
            L(sp.outputs["X"], ax.inputs[0]); L(sp.outputs["Y"], ay.inputs[0])
            keep = N("ShaderNodeMath"); keep.operation = "MAXIMUM"
            L(mr(ax.outputs[0], size[0], size[0] + 0.02, 0.4, 1.0), keep.inputs[0]); L(mr(ay.outputs[0], size[1], size[1] + 0.02, 0.4, 1.0), keep.inputs[1])
            keep = keep.outputs[0]
        else:
            ln = N("ShaderNodeVectorMath"); ln.operation = "LENGTH"
            cxy = N("ShaderNodeCombineXYZ"); L(sp.outputs["X"], cxy.inputs[0]); L(sp.outputs["Y"], cxy.inputs[1]); L(cxy.outputs[0], ln.inputs[0])
            keep = mr(ln.outputs["Value"], size - 0.006, size + 0.012, 0.6, 1.0)   # a glass was lifted recently: a lighter, not spotless, disc
        cov = mul(cov, keep)
    mc = N("ShaderNodeMix"); mc.data_type = "RGBA"; mc.clamp_factor = True
    L(cov, mc.inputs[0]); L(src("Base Color"), mc.inputs[6]); mc.inputs[7].default_value = (*DUST_COL, 1)
    mrr = N("ShaderNodeMix"); mrr.data_type = "FLOAT"; mrr.clamp_factor = True
    L(cov, mrr.inputs[0]); L(src("Roughness"), mrr.inputs[2]); mrr.inputs[3].default_value = 0.9
    L(mc.outputs[2], b.inputs["Base Color"]); L(mrr.outputs[0], b.inputs["Roughness"])
    return True


def dust_tops(D, cleans):
    objs = [o for o in bpy.data.objects if o.type == "MESH"]
    done, n = {}, 0
    for pat, k in DUST:
        hit = [o for o in objs if _match(o, pat)]
        assert hit or pat != "BkUnder_*", "dust: no bookcase (BkUnder_*)"   # rails/cornice/beams/frames differ per layout
        for o in hit:
            for sl in o.material_slots:
                m = sl.material
                if m is None or m.name.startswith("Det_") or not m.use_nodes:
                    continue
                users = [u for u in objs if any(s.material == m for s in u.material_slots)]
                shared = any(not any(_match(u, p) for p, _ in DUST) for u in users)
                key = (m.name, pat if shared else "")
                if key not in done:
                    mm = m.copy() if shared else m
                    if shared:
                        mm.name = f"{m.name}_Dust_{pat.strip('*_')}"
                    if not mm.name.startswith("Det_") and mm.get("det_dust") is None:
                        n += _dust(mm, k, cleans); mm["det_dust"] = 1
                    done[key] = mm
                sl.link = "OBJECT"; sl.material = done[key]
    print(f"grime2: dust on {n} materials")
    assert n >= 3, n


def apply(D, room):
    B = D.B
    key = bpy.data.objects["Det_CrankKey"]
    ck = D.reg(B.new_obj("Det_CleanKey", None, key, (0.03, 0.024, 0)))
    rs = bpy.data.objects["Det_RingShelf"]
    c = Vector([sum(v.co[i] for v in rs.data.vertices) / 4 for i in range(3)])
    cg = D.reg(B.new_obj("Det_CleanGlass", None, room, tuple(c)))
    bpy.context.view_layer.update()
    # the casts must not see our decals: they are all thin quads far from the rays used here
    xw = D.cast((0.0, -0.3, 2.5), (-1, 0, 0))[0].x
    # soot plume above the lamp
    lamp = [o for o in bpy.data.objects if o.name.startswith("DeskLamp") and o.type == "MESH"]
    assert lamp, "no DeskLamp* objects"
    Mi = room.matrix_world.inverted()
    pts = [Mi @ (o.matrix_world @ Vector(v)) for o in lamp for v in o.bound_box]
    ly, lz = sum(p.y for p in pts) / len(pts), max(p.z for p in pts)
    D.quad("Det_Soot", (xw + 0.0009, ly, lz + 0.50), (0, 0.40, 0), (0, 0, 1.0), D.M("Soot", (1, 1, 1), 0.9, img="soot"))
    # hand grease round the switch
    sw = bpy.data.objects["Det_SwBase"].location
    D.quad("Det_Grease", (xw + 0.0010, sw.y, sw.z), (0, 0.16, 0), (0, 0, 0.16), D.M("Grease", (1, 1, 1), 0.32, img="grease"))
    # chair-back dents on the N dado rail
    # chair-back dents: on the N dado rail when there is panelling, else scuffs on the limewashed dado band at crest height
    p, nm = D.cast((-0.80, 1.4, 1.10), (0, 1, 0))
    if not nm.startswith("Rail"):
        assert nm.startswith("PlasterUp"), f"expected the N dado rail or plaster, hit {nm}"
        p, nm = D.cast((-0.80, 1.4, 0.92), (0, 1, 0))
        assert nm.startswith("PlasterUp"), nm
    D.quad("Det_Dents", (-0.80, p.y - 0.0006, p.z), (0.30, 0, 0), (0, 0, 0.04), D.M("Dents", (1, 1, 1), 0.6, img="dents", bump=0.6))
    dust_tops(D, [(ck, "rect", (0.042, 0.036)), (cg, "disc", 0.031)])
