"""Polished brass for the pendulum bob + weights (Clock_Brass), the dial bezel (metal mask of the clock body material) and the lamp fittings (Brass):
anisotropic lathe-polish streaks (Principled anisotropy with a radial tangent), fingerprints in the roughness (camera rays only), tarnish collecting in crevices
(Ambient Occlusion) that is darker, browner and rougher. Materials only: no clock part is moved. apply(B, room): B is the build module."""
import math, os
import bpy
from books import M, mr, mixc, noise, lin


def polish(m, axis="Z", mask=None, brass=(0.80, 0.58, 0.24), seed=0):
    nt = m.node_tree; b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    def old(name):
        l = b.inputs[name].links; return l[0].from_socket if l else b.inputs[name].default_value
    oc, orr = old("Base Color"), old("Roughness"); mk = mask if mask is not None else 1.0
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (seed * 0.7, seed * 0.3, seed * 0.5); nt.links.new(tc.outputs["Object"], mp.inputs[0]); P = mp.outputs[0]
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 0.006; ao.samples = 8; ao.only_local = True
    tarn = M(nt, "MULTIPLY", mr(nt, ao.outputs["AO"], 0.15, 0.85, 1.0, 0.0), mr(nt, noise(nt, P, 70, 5), 0.35, 0.6, 0.35, 1.0), clamp=True)       # crevices + patchy
    tarn = M(nt, "MAXIMUM", tarn, M(nt, "MULTIPLY", mr(nt, noise(nt, P, 14, 4), 0.62, 0.8, 0.0, 1.0), 0.45))                                          # thin bloom elsewhere
    wv = nt.nodes.new("ShaderNodeTexWave"); wv.wave_profile = "SAW"; wv.inputs["Scale"].default_value = 600; wv.inputs["Distortion"].default_value = 4; nt.links.new(P, wv.inputs["Vector"])
    prints = M(nt, "MULTIPLY", wv.outputs["Fac"], mr(nt, noise(nt, P, 42, 2), 0.58, 0.7, 0.0, 1.0))                                                   # fingerprint ridges in patches
    lp = nt.nodes.new("ShaderNodeLightPath")
    streak = noise(nt, M_vec(nt, P, (400.0, 8.0, 8.0) if axis == "X" else ((8.0, 400.0, 8.0) if axis == "Y" else (8.0, 8.0, 400.0))), 1.0, 3)           # fine polish streaks
    r = M(nt, "ADD", 0.10, M(nt, "MULTIPLY", streak, 0.10)); r = M(nt, "ADD", r, M(nt, "MULTIPLY", M(nt, "MULTIPLY", prints, 0.12), lp.outputs["Is Camera Ray"])); r = M(nt, "ADD", r, M(nt, "MULTIPLY", tarn, 0.45), clamp=True)
    col = mixc(nt, M(nt, "MULTIPLY", tarn, 0.85), tuple(lin(tuple(int(255 * c ** (1 / 2.2)) for c in brass))), (0.055, 0.030, 0.014))
    col = mixc(nt, M(nt, "MULTIPLY", M(nt, "MULTIPLY", prints, 0.35), lp.outputs["Is Camera Ray"]), col, tuple(c * 0.8 for c in lin(tuple(int(255 * c ** (1 / 2.2)) for c in brass))))
    nt.links.new(mixc(nt, mk, oc, col) if mask is not None else col, b.inputs["Base Color"]); nt.links.new(mixc_val(nt, mk, orr, r) if mask is not None else r, b.inputs["Roughness"])
    if mask is None: b.inputs["Metallic"].default_value = 1.0
    nt.links.new(M(nt, "MULTIPLY", mk, 0.75) if mask is not None else M(nt, "ADD", 0.75, 0.0), b.inputs["Anisotropic"])
    tg = nt.nodes.new("ShaderNodeTangent"); tg.direction_type = "RADIAL"; tg.axis = axis; nt.links.new(tg.outputs[0], b.inputs["Tangent"])
    # keep the old bump: streaks as a faint bump too
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = 0.00005; bp.inputs["Strength"].default_value = 0.5; nt.links.new(streak, bp.inputs["Height"])
    if b.inputs["Normal"].links: nt.links.new(b.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"])
    nt.links.new(bp.outputs[0], b.inputs["Normal"])


def M_vec(nt, vec, scale):
    n = nt.nodes.new("ShaderNodeMapping"); n.inputs["Scale"].default_value = scale; nt.links.new(vec, n.inputs[0]); return n.outputs[0]


def mixc_val(nt, f, a, b):
    n = nt.nodes.new("ShaderNodeMix"); n.data_type = "FLOAT"; nt.links.new(f, n.inputs[0]) if not isinstance(f, (int, float)) else setattr(n.inputs[0], "default_value", f)
    for i, v in ((2, a), (3, b)):
        if isinstance(v, (int, float)): n.inputs[i].default_value = v
        else: nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def apply(B, room, el=None, az=None):
    mats = bpy.data.materials
    assert "Clock_Brass" in mats, "clock asset missing"
    for nm, axis, seed in (("Clock_Brass", "Y", 1), ("Brass", "Z", 2)):
        if nm not in mats: continue                                      # furniture2 replaces the lamp brass with its own BrassAged
        m = mats[nm]; assert m.use_nodes; polish(m, axis, None, seed=seed)
    cb = mats["vintage_grandfather_clock_01"]; nt = cb.node_tree; bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    metal = next(l.from_socket for l in bs.inputs["Metallic"].links); dif = next(l.from_socket for l in bs.inputs["Base Color"].links)
    # the metal map covers the whole dial: gold-saturated diffuse = brass (spandrels, boss, bezel); white/black = silvered chapter ring + numerals
    hsv = nt.nodes.new("ShaderNodeSeparateColor"); hsv.mode = "HSV"; nt.links.new(dif, hsv.inputs[0])
    gold = mr(nt, hsv.outputs[1], 0.22, 0.38, 0.0, 1.0); mtl = mr(nt, metal, 0.4, 0.6, 0.0, 1.0)
    # matted (frosted) silvered centre: the gold disc inside the chapter ring, measured from the hand pivot in Clock_Body space (dial plane XZ);
    # the centre boss (r < RB) and everything outside the ring's mid radius (spandrels, bezel) stay brass
    body, hh = bpy.data.objects["Clock_Body"], bpy.data.objects["Clock_HourHand"]
    bpy.context.view_layer.update(); Bi = body.matrix_world.inverted(); Hw = hh.matrix_world
    pv = Bi @ Hw.translation; n = (Bi.to_3x3() @ Hw.to_3x3().col[1]).normalized()          # pivot + dial normal (hands turn about local Y)
    f = (Bi.to_3x3() @ Hw.to_3x3().col[0].normalized()).length * 0.958                      # asset units -> Clock_Body local (build: dial-plane scale 2.10/2.191)
    RB, RO = 0.011 * f, 0.125 * f                                                           # asset units: ring inner edge ~0.09, outer ~0.16
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.object = body
    def V(op, a, b=None):
        v = nt.nodes.new("ShaderNodeVectorMath"); v.operation = op
        for i, x in enumerate((a, b)):
            if x is None: continue
            if isinstance(x, tuple): v.inputs[i].default_value = x
            else: nt.links.new(x, v.inputs[i])
        return v.outputs["Value" if op in ("LENGTH", "DOT_PRODUCT") else "Vector"]
    d = V("SUBTRACT", tc.outputs["Object"], tuple(pv)); dn = V("DOT_PRODUCT", d, tuple(n))
    r = M(nt, "SQRT", M(nt, "MAXIMUM", M(nt, "SUBTRACT", M(nt, "POWER", V("LENGTH", d), 2.0), M(nt, "POWER", dn, 2.0)), 0.0))   # distance from the arbor in the dial plane
    centre = M(nt, "MULTIPLY", M(nt, "MULTIPLY", mr(nt, r, RB, RB + 0.002, 0.0, 1.0), mr(nt, r, RO - 0.004, RO, 1.0, 0.0)), M(nt, "MULTIPLY", mtl, gold))
    brass = M(nt, "MULTIPLY", M(nt, "MULTIPLY", mtl, gold), M(nt, "SUBTRACT", 1.0, centre))
    polish(cb, "Y", brass, seed=3)                                                          # brass polish only on the gold parts outside the centre
    silver = M(nt, "SUBTRACT", mtl, brass)                                                  # ring, numerals, centre: silvered paint, not a mirror
    nt.links.new(M(nt, "MULTIPLY", metal, brass), bs.inputs["Metallic"])
    # matting: fine granular frost (roughness + a faint stipple bump); the texture's engraving survives as a +-12 % tone in the silver
    P = tc.outputs["Object"]; grain = noise(nt, P, 2400, 2, 0.6)
    eng = mr(nt, hsv.outputs[2], 0.25, 0.75, 0.88, 1.06)
    mcol = nt.nodes.new("ShaderNodeMix"); mcol.data_type = "RGBA"; mcol.blend_type = "MULTIPLY"; mcol.inputs[0].default_value = 1.0
    mcol.inputs[6].default_value = (0.62, 0.62, 0.60, 1.0); nt.links.new(M(nt, "MULTIPLY", eng, mr(nt, grain, 0.3, 0.7, 0.96, 1.03)), mcol.inputs[7])
    nt.links.new(mixc(nt, centre, bs.inputs["Base Color"].links[0].from_socket, mcol.outputs[2]), bs.inputs["Base Color"])
    rough = mixc_val(nt, silver, bs.inputs["Roughness"].links[0].from_socket, 0.45)
    nt.links.new(mixc_val(nt, centre, rough, 0.62), bs.inputs["Roughness"])
    nb = bs.inputs["Normal"].links[0].from_socket; bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Distance"].default_value = 0.00002
    nt.links.new(M(nt, "MULTIPLY", grain, centre), bp.inputs["Height"]); nt.links.new(nb, bp.inputs["Normal"]); nt.links.new(bp.outputs[0], bs.inputs["Normal"])
    # second hand: blued steel (was red), dark with a slight sheen like the blackened hour/minute hands
    rs = mats["Clock_RedSteel"].node_tree.nodes["Principled BSDF"]
    rs.inputs["Base Color"].default_value = (0.010, 0.016, 0.040, 1.0); rs.inputs["Metallic"].default_value = 0.7; rs.inputs["Roughness"].default_value = 0.35
    print("brass: polished Clock_Brass, Brass (lamp, pen cap, ferrules), clock-body brass; matted silvered dial centre; blued second hand")
