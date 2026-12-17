"""Object audit of a built .blend.  usage: python audit.py scene.blend out_prefix [spp]
Writes <out_prefix>.json (per-family stats) and <out_prefix>_sheet_N.png (close-up crop per family, labelled).
Families = regex over object names (FAMILIES below, first match wins). Asserts only."""
import bpy, bmesh, sys, re, json, math, os
from mathutils import Vector
from PIL import Image, ImageDraw

# (family, regex, owner, scene-side note)
FAMILIES = [
    ("floor boards", r"^(Hero_FloorBoards|Floor)$", "UNOWNED", ""),
    ("skirting", r"^Hero_Skirt|^Rail_._skirt", "UNOWNED", ""),
    ("door + casing", r"^Hero_Door_(?!Rose|Knob|Lock|Hinge|Key|Kick)", "UNOWNED", ""),
    ("door hardware", r"^Hero_(Door_(Rose|Knob|Lock|Key|Kick)|Hinge)", "UNOWNED", ""),
    ("switch + socket", r"^Hero_(Switch|Socket)", "UNOWNED", ""),
    ("pencils", r"^Pencil_", "UNOWNED", ""),
    ("pens + cup", r"^(Pen|PenBlack|PenCup|Hero_Pen)", "UNOWNED", ""),
    ("notebook", r"^Notebook", "UNOWNED", ""),
    ("lamp cable", r"^Hero_LampCable", "UNOWNED", ""),
    ("desk plant + pot", r"^DeskPlant", "UNOWNED", ""),
    ("vase", r"^Vase", "UNOWNED", ""),
    ("window sills", r"^(Hero_Win2?_(Sill|Corbel)|Win2?_Sill)", "UNOWNED", ""),
    ("left window jambs", r"^(Hero_Win2?_Jamb|Win2?_L$)", "UNOWNED", ""),
    ("window frame (rest)", r"^Win2?_(Top|R|Mull)", "scene-walls", ""),
    ("window glass", r"^Win2?_Glass|^Clock_WaistGlass", "scene-hero-props", ""),
    ("desk", r"^Desk_", "scene-hero-furniture", ""),
    ("chair", r"^Chair_", "scene-hero-furniture", ""),
    ("bookcase (under window)", r"^BkUnder_(?!book)", "scene-hero-furniture", ""),
    ("clock case", r"^Clock_(Body|WaistBack)|^Events", "scene-hero-furniture", ""),
    ("clock hands/pendulum/weights", r"^Clock_(Hour|Minute|Second|Pendulum|Weight|Cord)", "scene-hero-props", "brass"),
    ("desk lamp", r"^DeskLamp", "scene-hero-furniture", ""),
    ("board frame + cork", r"^(BoardFrame|CorkBoard)", "scene-hero-furniture", ""),
    ("books", r"^(BkUnder_book|DeskBook|book_|magazine|catalogue)", "scene-hero-props", ""),
    ("rug", r"^Rug$", "scene-hero-props", ""),
    ("inkwell", r"^Inkwell$", "scene-hero-props", ""),
    ("notes + pins + papers", r"^(Note_|Pin|Paper_)", "scene-hero-props", ""),
    ("beams", r"^Beam_", "scene-walls", ""),
    ("ceiling", r"^Ceiling$", "scene-walls", ""),
    ("cornice", r"^Cornice_", "scene-walls", ""),
    ("wall shell (plaster)", r"^(Shell_|PlasterUp_)", "scene-walls", ""),
    ("wainscot panels/stiles/rails", r"^(Pan|Stile_|Rail_)", "scene-walls", ""),
    ("exterior (terrain, trees, sky, clouds)", r"^(Terrain|VineRows|Tree|Alps|Ground|Cedar|Cirrus|Cumulus|Icosphere|Sun)", "scene-ext-*", "seen through the window"),
]
SKIP_PREFIX = ("TreeProto",)


def family_of(name):
    for fam, rx, owner, note in FAMILIES:
        if re.search(rx, name): return fam
    return None


def mesh_stats(o, dg):
    ev = o.evaluated_get(dg); me = ev.to_mesh()
    polys = len(me.polygons)
    bm = bmesh.new(); bm.from_mesh(me)
    n = len(bm.edges); soft = 0
    for e in bm.edges:
        if len(e.link_faces) == 2 and 0.05 < e.calc_face_angle(0.0) < 1.45: soft += 1
    bm.free(); ev.to_mesh_clear()
    mods = [m.type for m in o.modifiers]
    return polys, soft / max(n, 1), mods


def mat_stats(m):
    if not m or not m.use_nodes: return dict(img=0, res=0, layers=1, disp=False, bump=False, grime=False, tags=[])
    nt = m.node_tree; imgs = [n.image for n in nt.nodes if n.bl_idname == "ShaderNodeTexImage" and n.image]
    res = max([max(i.size) for i in imgs], default=0)
    types = {n.bl_idname for n in nt.nodes}
    out = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial"), None)
    disp = bool(out and out.inputs["Displacement"].links)
    bump = "ShaderNodeBump" in types or "ShaderNodeNormalMap" in types
    grime = any(n.name.startswith("GrimeV2") for n in nt.nodes)
    pal = any(n.name == "PaletteVary" for n in nt.nodes) or "ShaderNodeValToRGB" in types
    ao = "ShaderNodeAmbientOcclusion" in types
    b = [n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"]
    coat = any(x.inputs["Coat Weight"].default_value > 0.01 or x.inputs["Coat Weight"].links for x in b)
    layers = 1 + (len(imgs) > 0) + bump + coat + grime + pal + ao + ("ShaderNodeMix" in types and len(nt.nodes) > 12)
    return dict(img=len(imgs), res=res, layers=int(layers), disp=disp, bump=bump, grime=grime, tags=[t for t, f in (("palette", pal), ("coat", coat), ("edgewear/AO", ao), ("grime", grime), ("bump/normal", bump)) if f])


def stats(scene):
    dg = bpy.context.evaluated_depsgraph_get(); fams = {}
    cam = scene.camera
    for o in scene.objects:
        if o.type != "MESH" or o.hide_render or o.name.startswith(SKIP_PREFIX): continue
        f = family_of(o.name)
        if f is None:
            if o.parent and family_of(o.parent.name): f = family_of(o.parent.name)
            else: print("UNFAMILIED", o.name); f = "other"
        polys, soft, mods = mesh_stats(o, dg) if not f.startswith("exterior") else (len(o.data.polygons), 0.0, [m.type for m in o.modifiers])
        d = fams.setdefault(f, dict(n=0, polys=0, soft=[], mods=set(), mats={}, objs=[]))
        d["n"] += 1; d["polys"] += polys; d["soft"].append(soft); d["mods"] |= set(mods); d["objs"].append(o.name)
        for sl in o.material_slots:
            if sl.material: d["mats"][sl.material.name] = mat_stats(sl.material)
        if f.startswith("exterior") and d["n"] > 3: continue
    out = {}
    for f, d in fams.items():
        ms = list(d["mats"].values())
        out[f] = dict(n=d["n"], polys=d["polys"], bevel=("Bevel" if "BEVEL" in d["mods"] else "") or ("geom" if sum(d["soft"]) / len(d["soft"]) > 0.18 else "no"),
                      disp=("DISPLACE" in d["mods"]) or any(m["disp"] for m in ms), tex=max([m["res"] for m in ms], default=0), layers=max([m["layers"] for m in ms], default=1),
                      tags=sorted({t for m in ms for t in m["tags"]}), mats=sorted(d["mats"])[:6], rep=d["objs"][0], objs=d["objs"])
    return out


# ----------------------------------------------------------------------------- crops
def bbox(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    return Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))), Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))


def crop(scene, name, objs, path, spp):
    room = bpy.data.objects["Room"]
    lo, hi = bbox([o for o in objs if o.type == "MESH"][:60])
    c = (lo + hi) / 2; diag = min((hi - lo).length, 1.2)
    # for long families (boards, skirting, wainscot ...) crop a 0.5 m window around the item nearest the room centre
    if (hi - lo).length > 1.2:
        near = min(objs, key=lambda o: (bbox([o])[0] + bbox([o])[1]).xy.length)
        lo, hi = bbox([near]); c = (lo + hi) / 2; diag = max(0.35, min((hi - lo).length, 0.9))
        if name.startswith("floor"): c = room.matrix_world @ Vector((0.6, -0.2, 0.0)); diag = 0.6   # lit part of the floor, inside the camera frame
    cam = scene.camera
    cam.data.lens = 50; cam.data.sensor_width = 36
    dist = max(diag * 1.25 * 50 / 36 / 1.0, 0.18)
    dg = bpy.context.evaluated_depsgraph_get()
    names = {o.name for o in objs}
    R = room.matrix_world; Ri = R.inverted()
    hx, hy, hz = 1.65, 1.85, 3.0   # inside-room bounds (room-local)
    ups = (-0.6, -0.3) if name.startswith(("ceiling", "beams", "cornice")) else (0.45, 0.15, 0.8, 0.0)
    best = fallback = None
    for sc_ in (1.0, 0.7, 1.4):
        for up in ups:
            for k in range(12):
                ang = math.radians(30 * k)
                d = Vector((math.cos(ang), math.sin(ang), up)).normalized()
                if name.startswith("floor"): d = Vector((0.5 * math.cos(ang), 0.5 * math.sin(ang), 0.85)).normalized()
                pos = c + d * dist * sc_
                lp = Ri @ pos
                if not (abs(lp.x) < hx and abs(lp.y) < hy and 0.05 < lp.z < hz): continue
                fallback = fallback if fallback is not None else pos
                hit, _, _, _, ho, _ = scene.ray_cast(dg, pos, (c - pos).normalized(), distance=(c - pos).length * 0.97)
                if not hit or ho.name in names or (ho.parent and ho.parent.name in names):
                    # prefer looking from the room side: smaller angle to the room centre direction
                    best = pos; break
            if best is not None: break
        if best is not None: break
    pos = best if best is not None else fallback   # occluded by a neighbouring family: keep the first in-room pose
    assert pos is not None, f"no in-room camera pose for {name}"
    cam.parent = None; cam.location = pos
    cam.rotation_euler = (c - pos).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = path; bpy.ops.render.render(write_still=True)


def main():
    blend, pre = sys.argv[1], sys.argv[2]; spp = int(sys.argv[3]) if len(sys.argv) > 3 else 12
    bpy.ops.wm.open_mainfile(filepath=blend)
    S = bpy.context.scene
    st = stats(S); json.dump(st, open(pre + ".json", "w"), indent=1)
    S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = 360, 270, 100
    S.cycles.samples = spp; S.cycles.use_denoising = True
    tiles = []
    for f, d in st.items():
        if f in ("other",) or f.startswith("exterior"): continue
        objs = [bpy.data.objects[n] for n in d["objs"]]
        p = f"{pre}_tile_{len(tiles):02d}.png"; crop(S, f, objs, p, spp); tiles.append((f, p))
    per = 12
    for si in range(0, len(tiles), per):
        chunk = tiles[si:si + per]; W, Hh = 360, 270
        sheet = Image.new("RGB", (4 * W, 3 * (Hh + 0)), (20, 20, 20)); dr = ImageDraw.Draw(sheet)
        for i, (f, p) in enumerate(chunk):
            im = Image.open(p).convert("RGB"); x, y = (i % 4) * W, (i // 4) * Hh
            sheet.paste(im, (x, y)); dr.rectangle((x, y, x + 250, y + 16), fill=(0, 0, 0)); dr.text((x + 3, y + 2), f, fill=(255, 255, 255))
        sheet.save(f"{pre}_sheet_{si // per}.png")
    print("audit done", len(tiles), "tiles")


if __name__ == "__main__":
    main()
