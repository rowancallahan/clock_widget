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
    polish(cb, "Y", M(nt, "MULTIPLY", mtl, gold), seed=3)                                    # brass polish only on the gold parts
    silver = M(nt, "MULTIPLY", mtl, M(nt, "SUBTRACT", 1.0, gold))
    nt.links.new(M(nt, "MULTIPLY", metal, gold), bs.inputs["Metallic"])                       # silvered ring: frosted white paint, not a mirror
    nt.links.new(mixc_val(nt, silver, bs.inputs["Roughness"].links[0].from_socket, 0.45), bs.inputs["Roughness"])
    print("brass: polished Clock_Brass, Brass (lamp, pen cap, ferrules), clock-body metal regions")
