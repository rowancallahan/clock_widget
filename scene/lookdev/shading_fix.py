"""Physically based shading fixes found by lookdev/audit_albedo.py (ranges + sources: docs/shading.md). apply(scene) is run by
`build.py --shading`, last (after --materials and --grime), so the gains act on the final albedo that the audit measured.
  1. albedo   - per-material gain = target mean albedo / measured mean albedo (audit of before.blend); texture + grime variation is kept
  2. clock    - the grandfather-clock atlas wood is 4x darker than the walnut wainscot: gain on brown, non-metal texels only
  3. edges    - Bevel node (mm radius) on hard-edged wood / brass / books: rounded normals catch highlights; wear mask lightens wood edges, polishes brass edges
  4. matte    - lime plaster: roughness floor 0.8, specular level 0.3
  5. paper    - thin-sheet subsurface (light bleeds through 100 um fibre)
  6. light path - interior bounces, no caustics
  7. curvature - lookdev/curvature.py: edge wear + cavity dirt from baked per-vertex curvature
  8. exposure - -0.5 EV: the old +0.8 EV was tuned to albedo that was 1.6-3.7x too dark; walls/ceiling now reflect that much more
Asserts, no error handling."""
import bpy, os, sys, re
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from materials import N, bsdf_of, src, normal_src

# base name -> (measured mean linear RGB in audit_before, target mean linear RGB); gain = target / measured
ALBEDO = {
    "PlasterUp":  ((0.463, 0.335, 0.200), (0.64, 0.55, 0.40)),    # warm lime plaster: lum 0.35 -> 0.56 (measured range 0.45-0.75 clean, 0.30-0.55 aged)
    "Plaster":    ((0.322, 0.276, 0.223), (0.52, 0.44, 0.34)),    # lower wall, damp band keeps it darker: lum 0.28 -> 0.46
    "Ceiling":    ((0.244, 0.194, 0.138), (0.74, 0.69, 0.58)),    # painted ceiling was 0.20; aged white is 0.65-0.8
    "Desk":       ((0.074, 0.032, 0.016), (0.20, 0.115, 0.060)),  # worn wood was 0.04 (almost black); mid-brown wood 0.08-0.2
    "Book_C12":   ((0.604, 0.510, 0.339), (0.42, 0.355, 0.236)),  # cream cloth cover 0.52 -> 0.37
    "NoteInk_0":  ((0.560, 0.510, 0.363), (0.70, 0.640, 0.450)),  # post-it paper is bright
    "NoteInk_1":  ((0.596, 0.443, 0.139), (0.77, 0.580, 0.180)),
    "Cork":       ((0.470, 0.321, 0.188), (0.42, 0.290, 0.170)),  # 0.34 -> 0.31
}
CLOCK_WOOD_GAIN = 2.2                                              # clock case lum 0.03 -> ~0.07 (walnut finish 0.05-0.12)
# base name -> (bevel radius m, wood-edge wear strength, brass-edge polish strength)
EDGES = {"Panel": (0.004, 0.35, 0), "Rail": (0.003, 0.5, 0), "RailVX": (0.003, 0.5, 0), "RailVY": (0.003, 0.5, 0), "Desk": (0.003, 0.5, 0),
         "Frame": (0.002, 0.3, 0), "FrameDark": (0.002, 0.4, 0), "Brass": (0.0015, 0, 0.6), "Clock_Brass": (0.0015, 0, 0.6)}
PAPER = ("Paper", "NotebookPages")
BASE = lambda n: n.split(".")[0]


def used_materials(scene):
    return {s.material.name: s.material for o in scene.objects if o.type == "MESH" and not o.hide_render for s in o.material_slots if s.material}


def albedo(m, gain):
    for b in bsdf_of(m):
        t = N(m.node_tree)
        t.put(b.inputs["Base Color"], t.mul(src(t, b.inputs["Base Color"]), (*gain, 1.0)))


def clock(m):
    (b,) = bsdf_of(m)
    t = N(m.node_tree)
    base = src(t, b.inputs["Base Color"]); metal = src(t, b.inputs["Metallic"])
    cs = t.sep(base)
    brown = t.rng(t.math("SUBTRACT", cs[0], cs[2]), 0.02, 0.08)                                    # warm browns only: not the pale dial, not the metal
    k = t.math("ADD", 1.0, t.math("MULTIPLY", t.math("MULTIPLY", brown, t.math("SUBTRACT", 1.0, metal)), CLOCK_WOOD_GAIN - 1.0))
    t.put(b.inputs["Base Color"], t.mul(base, t.comb(k, k, k)))


def edges(m, radius, wear, polish):
    """Rounded-edge normal (Bevel) for every Principled; wood edges get paler (finish rubbed off), brass edges get polished (brighter, smoother)."""
    for b in bsdf_of(m):
        t = N(m.node_tree)
        bv = t.node("ShaderNodeBevel", samples=4); bv.inputs["Radius"].default_value = radius
        old = normal_src(b.inputs["Normal"])
        if old is not None: t.nt.links.new(old, bv.inputs["Normal"])
        t.nt.links.new(bv.outputs[0], b.inputs["Normal"])
        if not (wear or polish): continue
        geo = t.node("ShaderNodeNewGeometry")
        dot = t.node("ShaderNodeVectorMath", operation="DOT_PRODUCT")
        t.nt.links.new(bv.outputs[0], dot.inputs[0]); t.nt.links.new(geo.outputs["Normal"], dot.inputs[1])
        edge = t.rng(dot.outputs["Value"], 0.995, 0.80)                                             # 0 flat .. 1 at >= ~37 deg bevel tilt
        patchy = t.rng(t.noise(geo.outputs["Position"], 45.0, 4), 0.35, 0.7, 0.25, 1.0)           # wear is uneven
        mask = t.math("MULTIPLY", edge, patchy)
        col = src(t, b.inputs["Base Color"])
        if wear:
            t.put(b.inputs["Base Color"], t.mul(col, (1.8, 1.7, 1.55, 1), t.math("MULTIPLY", mask, wear)))
        else:
            t.put(b.inputs["Base Color"], t.mul(col, (1.2, 1.2, 1.15, 1), t.math("MULTIPLY", mask, polish)))
            t.put(b.inputs["Roughness"], t.math("SUBTRACT", src(t, b.inputs["Roughness"]), t.math("MULTIPLY", mask, 0.15 * polish), clamp=True))


def matte_plaster(m):
    for b in bsdf_of(m):
        t = N(m.node_tree)
        t.put(b.inputs["Roughness"], t.math("MAXIMUM", src(t, b.inputs["Roughness"]), 0.8))
        b.inputs["Specular IOR Level"].default_value = 0.3


def paper(m):
    for b in bsdf_of(m):
        b.inputs["Subsurface Weight"].default_value = 0.2
        b.inputs["Subsurface Radius"].default_value = (1.0, 0.7, 0.5)
        b.inputs["Subsurface Scale"].default_value = 0.003      # 3 mm mean free path scale: thin sheet, light bleeds through


def light_path(scene):
    c = scene.cycles
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces, c.transparent_max_bounces = 12, 8, 6, 8, 8
    c.caustics_reflective = c.caustics_refractive = False
    c.sample_clamp_indirect = 10.0      # kills fireflies from sun-on-brass; keep direct unclamped
    c.sample_clamp_direct = 0.0
    c.use_light_tree = True


def apply(scene):
    assert scene.render.engine == "CYCLES"
    done = {"albedo": 0, "clock": 0, "edges": 0, "plaster": 0, "paper": 0}
    for name, m in sorted(used_materials(scene).items()):
        k = BASE(name)
        if k in ALBEDO:
            meas, tgt = ALBEDO[k]
            albedo(m, tuple(t / s for s, t in zip(meas, tgt))); done["albedo"] += 1
        if k == "vintage_grandfather_clock_01": clock(m); done["clock"] += 1
        if k in EDGES: edges(m, *EDGES[k]); done["edges"] += 1
        elif re.match(r"Book_[LC]\d+$", k): edges(m, 0.0015, 0, 0); done["edges"] += 1
        if k in ("Plaster", "PlasterUp", "Ceiling"): matte_plaster(m); done["plaster"] += 1
        if k in PAPER or k.startswith("NoteInk"): paper(m); done["paper"] += 1
    assert done["albedo"] >= len(ALBEDO) - 1 and done["clock"] == 1 and done["plaster"] >= 3, done
    import curvature; curvature.apply(scene)      # 8. numpy-baked curvature: edge wear + cavity dirt (clock, desk, chair, bookcase, wainscot, beams)
    light_path(scene)
    scene.view_settings.exposure -= 0.5
    print("shading_fix:", done)
