"""Antique Piedmont palettes + per-object micro-variation. Asserts only.
  ramp(t, name, fac)        Color Ramp over a hand-tuned palette, driven by any 0..1 float (object random, board id, ...)
  vary(scene, prefixes, ...) inserts a per-object HSV jitter (Object Info Random) in front of Base Color of already-built materials,
                            so shared materials (books, magazines, plant leaves) never repeat exactly."""
import bpy

def lin(hexs):
    h = hexs.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple((v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c) + (1.0,)

PAL = {   # sRGB hex, dark -> light. Langhe farmhouse: chestnut, walnut, lime, terracotta, sage, madder, indigo, ochre
    "chestnut":   ["#4a2c19", "#59361f", "#6a4125", "#7a4d2d", "#8a5a35", "#98683f"],
    "lacquer":    ["#7a2a1c", "#2d4a3a", "#1f3a5c", "#9a6b1e", "#3a2a22", "#5a2f4a"],   # madder, bottle green, indigo, ochre, umber, aubergine
    "sage_paint": ["#6f7b62", "#7d8a6c", "#8a9477", "#939c80"],
    "lime":       ["#cdbfa0", "#d6c9ac", "#ded3b8", "#e4dac2"],
    "terracotta": ["#8e4a2c", "#a05a36", "#b3683f", "#9a5233"],
    "leather":    ["#3a2216", "#4b2c1a", "#5d3a22", "#2e1d14", "#503019"],
    "cloth":      ["#5a2a24", "#3b4a3a", "#2c3a52", "#6b5a3a", "#4a3b4f", "#6a3b2a"],
}

def ramp(t, name, fac):
    """Linear Color Ramp over PAL[name] evaluated at fac (0..1). t = _T-like helper with .node/.nt."""
    cols = PAL[name]
    n = t.node("ShaderNodeValToRGB")
    cr = n.color_ramp
    while len(cr.elements) < len(cols): cr.elements.new(0.5)
    for i, (e, c) in enumerate(zip(cr.elements, cols)):
        e.position = i / (len(cols) - 1); e.color = lin(c)
    t.put(n.inputs["Fac"], fac)
    return n.outputs["Color"]

PREFIX = ("Book", "book_", "magazine", "catalogue", "decorative_book", "potted_plant", "brass_vase", "Notebook", "Pencil", "Pen", "Desk")

def vary(scene, prefixes=PREFIX, hue=0.018, sat=0.10, val=0.12):
    """HSV jitter per object (Object Info Random) on every Principled Base Color of matching materials. Idempotent via node name."""
    from grime import _T
    done = 0
    for m in bpy.data.materials:
        if not m.use_nodes or not m.name.startswith(prefixes) or m.node_tree.nodes.get("PaletteVary"): continue
        if not any(o.type == "MESH" and any(s.material == m for s in o.material_slots) and not o.hide_render for o in scene.objects): continue
        nt = m.node_tree; t = _T(nt)
        for b in [n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"]:
            sock = b.inputs["Base Color"]
            col = sock.links[0].from_socket if sock.links else tuple(sock.default_value)
            oi = t.node("ShaderNodeObjectInfo", name="PaletteVary")
            hs = t.node("ShaderNodeHueSaturation")
            r = oi.outputs["Random"]
            hs.inputs["Hue"].default_value = 0.5
            nt.links.new(t.math("ADD", 0.5, t.math("MULTIPLY", t.math("SUBTRACT", r, 0.5), 2 * hue)), hs.inputs["Hue"])
            nt.links.new(t.math("ADD", 1.0, t.math("MULTIPLY", t.math("SUBTRACT", t.math("FRACT", t.math("MULTIPLY", r, 7.31)), 0.5), 2 * sat)), hs.inputs["Saturation"])
            nt.links.new(t.math("ADD", 1.0, t.math("MULTIPLY", t.math("SUBTRACT", t.math("FRACT", t.math("MULTIPLY", r, 13.77)), 0.5), 2 * val)), hs.inputs["Value"])
            t.put(hs.inputs["Color"], col)
            nt.links.new(hs.outputs["Color"], sock)
        done += 1
    print(f"palette.vary: {done} materials")
    return done
