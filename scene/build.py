"""Rough-layout 3D study scene (Langhe, Friday 19 July 1974). Placement matters, quality does not (yet).

    python scene/build.py --time 15:00 --quality draft|final --clouds 0..4 --out scene/out/x.png
    extra: --plan (orthographic top view), --no-render (just save <out>.blend), --parts a,b,c

World: +Y north, +X east, +Z up. The room is built in local axes under an empty "Room" rotated
+20 deg about Z so its -X wall (the window wall) has its outward normal at azimuth 250 deg.
Exterior, camera and furniture are children of "Room"; sun and sky are in world space.
Room local: x = depth (window wall at x=-RX/2), y = along the window wall (+y = right of the
camera's view, i.e. north-ish), z up.
"""
import argparse, csv, math, os, random, sys, time as _time

import bpy
import numpy as np
from mathutils import Vector, Matrix, Euler

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fetch, skyaim  # noqa: E402
sys.path.insert(0, os.path.join(HERE, "lookdev"))
import farm  # noqa: E402

ROOM_ROT = -15.0           # deg (CCW about Z): local -X wall normal -> azimuth 270 - ROOM_ROT = 285 (west window: afternoon sun, sunset)
WALL_AZ = 285.0   # main window facing; --facing overrides (ROOM_ROT = 270 - WALL_AZ)
LAYOUT = os.environ.get("LAYOUT", "")   # "headon": smaller window + library bookcases; "headon2": closer view, 3.4 x 3.8 room, 3.1 ceiling, board + desk + chair on the window wall, south window at the left edge
HEADON2 = LAYOUT == "headon2"
HEADON = LAYOUT in ("headon", "headon2")
RX, RY, H = (3.4, 3.8, 3.1) if HEADON2 else (3.6, 4.2, 2.7)  # room (DIMENSIONS.md): depth (x), width along the window wall (y), ceiling height
DADO = 1.10 if HEADON2 else 0.90   # panelling (wainscot) height; headon2: warm lime plaster above
WAINSCOT = os.environ.get("WAINSCOT", "b")   # headon2 only (user picked b): "a" limewash to the floor + painted dado band, "b" panelling painted faded grey-green (lookdev/farm.py)
assert WAINSCOT in ("a", "b"), WAINSCOT
WALL_T = 0.6 if os.environ.get('LAYOUT') == 'headon2' else 0.3   # headon2: 0.60 m stone wall (docs/interior-style.md s4)
ASPECT = 2880 / 1864       # 15-inch MacBook Air screen (2880 x 1864): render aspect for drafts and finals
def _res_h(w):            # render height for width w at ASPECT
    return int(round(w / ASPECT))
if HEADON2:   # along the 3.8 m wall: clock | 0.20 | window 1.30 | desk + board; window kept at the same 0.20 gap from the clock
    WIN_Y0, WIN_Y1, SILL, WIN_TOP = -1.04, 0.38, 0.75, 2.25
elif HEADON:   # main window along local y: 1.30 wide x 1.40 high, sill top 0.85 (head 2.25)
    WIN_Y0, WIN_Y1, SILL, WIN_TOP = -0.95, 0.35, 0.85, 2.25
else:        # 1.5 wide x 1.5 high, sill top 0.85
    WIN_Y0, WIN_Y1, SILL, WIN_TOP = -0.85, 0.65, 0.85, 2.35
WIN2_TOP = 2.35            # south window head (unchanged by LAYOUT)
SHELF_PITCH, SHELF_T, SHELF_D = 0.33, 0.03, 0.30   # library bookcase: board pitch, board thickness, depth
WIN2_X0, WIN2_X1 = (-0.42, 0.43) if HEADON2 else (0.1, 1.6)   # second window on the left (south) wall, behind/left of the camera
PAN = 0.03                 # panelling build-up from the wall surface (furniture stands off this surface)
CAM_BASE_INSET = 0.43      # base standing spot: this far from both walls of the SE corner (m)
CAM_FWD = 1.4              # wanted walk toward the clock from the base spot (about 2 steps); reduced if the framing needs it
CAM_YAW0, CAM_PITCH0 = 26.0, 6.0   # deg: base look (yaw from -X towards +Y, pitch down)
CAM_POSE_DEFAULT = (3.85, -0.73, 1.40, 6.0, 0.0, 55.0) if HEADON2 else (-0.379, -1.583, 1.55, 45.36, 1.82, 88.0)   # room x, y, eye z, yaw, pitch(down), hfov
EYE_Z = 1.62               # standing adult eye height (DIMENSIONS.md)
HFOV_MIN, HFOV_MAX, PITCH_MAX = 65.0, 84.0, 8.0   # horizontal field of view limits (deg), max look-down (deg)
CLOCK_Y = -1.52 if HEADON2 else -1.45            # clock centre along the window wall (left of the window)
DOX, DOY = -(RX / 2 - 1.8), RY / 2 - 2.1   # shift of the desk-top props authored for the old 3.6 x 4.2 room
RUG_W, RUG_D = 2.0, 3.0    # rug footprint (x, y), DIMENSIONS.md
A = {}  # args
APPROVED_EXT = "sky,hills,vineyard,trees,settlements,meadow,alps,coherence,polish_ext,stars,aerial"
APPROVED_INT = "furniture,details,coherence,books,polish_int,rug,glass,brass,props"
EXT_QUALITY = os.environ.get("EXT_QUALITY", "preview")   # read by scene/exterior/*.py: "preview" (fast) or "final" (plate render)
assert EXT_QUALITY in ("preview", "final"), EXT_QUALITY
assert os.environ.get("GPU") != "1" or os.environ.get("INT_QUALITY") == "final", "GPU run must build the final interior: INT_QUALITY=final (run.sh exports it)"


def tag_exterior(before):
    """Mark every object created since `before` (a set of names) as exterior: the split render (gpurender/split.py) hides these from
    camera/transmission rays in the interior pass and renders only them in the plate pass."""
    new = [o for o in bpy.data.objects if o.name not in before and o.type not in ("LIGHT", "CAMERA")]   # exterior-only lights (SunExt, SkyFillExt, SunFog) are light-linked to exterior objects and stay on in every split pass
    for o in new:
        o["exterior"] = 1
    return new
room_ref = [None]


# ----------------------------------------------------------------------------- helpers
def sun_at(hhmm):
    if os.environ.get("SUN_SRC") == "noaa":   # the movie pipeline's sun (gpurender/sun.py): lets a direct build and a timeofday-moved build see the identical sun
        sys.path.insert(0, os.path.join(HERE, "gpurender" + "/..")); from gpurender import sun as _sun; p = _sun.at(hhmm); return p["el"], p["az"]
    rows = list(csv.reader(open(os.path.join(HERE, "..", "docs", "sun_langhe_2026-07-19.csv"))))[1:]
    tt = [int(r[0][:2]) * 60 + int(r[0][3:]) for r in rows]
    m = int(hhmm[:2]) * 60 + int(hhmm[3:])
    return float(np.interp(m, tt, [float(r[1]) for r in rows])), float(np.interp(m, tt, [float(r[2]) for r in rows]))


def sun_vec(el, az):
    """Unit vector towards the sun; az is clockwise from north (+Y), +X east."""
    e, a = math.radians(el), math.radians(az)
    return Vector((math.cos(e) * math.sin(a), math.cos(e) * math.cos(a), math.sin(e)))


def new_obj(name, data, parent=None, loc=(0, 0, 0), rot=(0, 0, 0)):
    o = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(o)
    o.parent = parent
    o.location, o.rotation_euler = loc, rot
    return o


def mesh_from(name, verts, faces, smooth=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    return me


def box(name, c, s, mat, parent, rotz=0.0):
    x, y, z = s[0] / 2, s[1] / 2, s[2] / 2
    v = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    o = new_obj(name, mesh_from(name, v, f), parent, c, (0, 0, rotz))
    o.data.materials.append(mat)
    return o


def cyl(name, c, r, h, mat, parent, rot=(0, 0, 0), seg=16):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=h)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = new_obj(name, me, parent, c, rot)
    o.data.materials.append(mat)
    return o


def rod(name, p0, p1, r, mat, parent, seg=12):
    """Cylinder between two points (parent-local)."""
    a, b = Vector(p0), Vector(p1)
    d = b - a
    assert d.length > 1e-6, name
    o = cyl(name, tuple((a + b) / 2), r, d.length, mat, parent, seg=seg)
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return o


def desk_lamp(parent, loc, rotz, el):
    """Clean articulated desk lamp: base 0.18 across, 0.50 tall, shade over the base. Scaled to those exact sizes."""
    import bmesh
    paint = plain("LampPaint", (0.75, 0.22, 0.05), 0.35, metal=0.3)
    steel = brass_mat()
    e = new_obj("DeskLamp", None, parent, loc, (0, 0, rotz))
    cyl("DeskLampBase", (0, 0, 0.012), 0.09, 0.024, paint, e, seg=32)
    cyl("DeskLampBaseTop", (0, 0, 0.03), 0.03, 0.02, steel, e, seg=16)
    p1, p2, p3 = (0, 0, 0.04), (-0.03, 0, 0.26), (0.0, 0, 0.42)
    for i, (a_, b_) in enumerate(((p1, p2), (p2, p3))):
        rod(f"DeskLampArm{i}", a_, b_, 0.006, paint, e)
        d = (Vector(b_) - Vector(a_)); n = Vector((0, 1, 0)).cross(d).normalized() * 0.012
        rod(f"DeskLampArmB{i}", Vector(a_) + n, Vector(b_) + n, 0.003, steel, e, seg=8)
    for i, p in enumerate((p1, p2, p3)):
        cyl(f"DeskLampJoint{i}", p, 0.014, 0.03, steel, e, rot=(math.radians(90), 0, 0), seg=16)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=32, radius1=0.07, radius2=0.025, depth=0.10)
    me = bpy.data.meshes.new("DeskLampShade"); bm.to_mesh(me); bm.free()
    sh = new_obj("DeskLampShade", me, e, (p3[0] + 0.02, 0, p3[2] - 0.005), (0, math.radians(-35), 0))
    for p_ in me.polygons:
        p_.use_smooth = True
    sh.data.materials.append(paint)
    bulb = plain("LampBulb", (1.0, 0.85, 0.6), 0.3, emit=(3.0 if el < 8 else 0.0))
    cyl("DeskLampBulb", (p3[0] + 0.045, 0, p3[2] - 0.045), 0.02, 0.05, bulb, e, rot=(0, math.radians(-35), 0), seg=12)
    # exact overall size from the children's local boxes
    pts = [c.matrix_basis @ Vector(cc) for c in e.children for cc in c.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    e.scale = (min(1.0, 0.18 / (hi.x - lo.x)), 0.18 / (hi.y - lo.y), 0.50 / (hi.z - lo.z))
    cxl = (lo.x + hi.x) / 2
    e.location = (loc[0] - cxl * e.scale[0], loc[1], loc[2] - lo.z * e.scale[2])
    return e


def img_node(nt, path, noncolor=False):
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = bpy.data.images.load(path, check_existing=True)
    if noncolor:
        n.image.colorspace_settings.name = "Non-Color"
    n.projection, n.projection_blend = "BOX", 0.25
    return n


def pbr(name, tex_id=None, scale=1.0, tint=(1, 1, 1), rough=0.6, color=(0.5, 0.5, 0.5), metal=0.0, rot=(0, 0, 0), vary=False, gain=None, world=False):
    """Material from a Poly Haven texture id, box-projected on object coords (no UVs needed).
    draft: diffuse + roughness. final: + normal map + displacement."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Base Color"].default_value = (*color, 1)
    m.diffuse_color = (*color, 1)
    if tex_id:
        maps = fetch.fetch_texture(tex_id, A["quality"])
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (scale,) * 3
        mp.inputs["Rotation"].default_value = rot
        if world:   # shared room-local coords (Room empty): one continuous, axis-aligned texture across all pieces and corners
            assert "Room" in bpy.data.objects, "Room must exist before world materials"
            tc.object = bpy.data.objects["Room"]
            nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        else:
            nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        rnd_ = None
        if vary:   # each board shows a different patch of the texture, and a slightly different brightness
            oi = nt.nodes.new("ShaderNodeObjectInfo")
            cx = nt.nodes.new("ShaderNodeCombineXYZ")
            for k_, f_ in enumerate((5.0, 7.3, 3.1)):
                mm = nt.nodes.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; mm.inputs[1].default_value = f_
                nt.links.new(oi.outputs["Random"], mm.inputs[0]); nt.links.new(mm.outputs[0], cx.inputs[k_])
            nt.links.new(cx.outputs[0], mp.inputs["Location"])
            br = nt.nodes.new("ShaderNodeMath"); br.operation = "MULTIPLY_ADD"
            br.inputs[1].default_value = 0.5; br.inputs[2].default_value = 0.78
            nt.links.new(oi.outputs["Random"], br.inputs[0])
            rnd_ = br.outputs[0]
        d = img_node(nt, maps["Diffuse"])
        nt.links.new(mp.outputs[0], d.inputs["Vector"])
        dcol = d.outputs["Color"]
        if world:   # anti-tiling: second sample at another scale/rotation, mixed by large-scale noise
            mp2 = nt.nodes.new("ShaderNodeMapping")
            mp2.inputs["Scale"].default_value = (scale * 0.37,) * 3
            mp2.inputs["Rotation"].default_value = (0.4, 0.7, 0.55); mp2.inputs["Location"].default_value = (0.31, 0.77, 0.13)
            nt.links.new(tc.outputs["Object"], mp2.inputs["Vector"])
            d2 = img_node(nt, maps["Diffuse"]); nt.links.new(mp2.outputs[0], d2.inputs["Vector"])
            nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.7; nz.inputs["Detail"].default_value = 2
            nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
            mx2 = nt.nodes.new("ShaderNodeMix"); mx2.data_type = "RGBA"
            nt.links.new(nz.outputs["Fac"], mx2.inputs[0]); nt.links.new(dcol, mx2.inputs[6]); nt.links.new(d2.outputs["Color"], mx2.inputs[7])
            dcol = mx2.outputs[2]
        if gain:   # keep only the texture's luminance detail (colour comes from tint)
            bw = nt.nodes.new("ShaderNodeRGBToBW"); nt.links.new(dcol, bw.inputs[0])
            gm = nt.nodes.new("ShaderNodeMath"); gm.operation = "MULTIPLY"; gm.inputs[1].default_value = gain
            nt.links.new(bw.outputs[0], gm.inputs[0]); dcol = gm.outputs[0]
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
        mix.inputs[0].default_value = 1.0
        mix.inputs[7].default_value = (*tint, 1)
        nt.links.new(dcol, mix.inputs[6])
        out_col = mix.outputs[2]
        if rnd_ is not None:
            mv = nt.nodes.new("ShaderNodeMix"); mv.data_type, mv.blend_type = "RGBA", "MULTIPLY"
            mv.inputs[0].default_value = 1.0
            nt.links.new(out_col, mv.inputs[6]); nt.links.new(rnd_, mv.inputs[7])
            out_col = mv.outputs[2]
        nt.links.new(out_col, b.inputs["Base Color"])
        r = img_node(nt, maps["Rough"], True)
        nt.links.new(mp.outputs[0], r.inputs["Vector"])
        nt.links.new(r.outputs["Color"], b.inputs["Roughness"])
        if A["quality"] == "final":
            n = img_node(nt, maps["nor_gl"], True)
            nt.links.new(mp.outputs[0], n.inputs["Vector"])
            nm = nt.nodes.new("ShaderNodeNormalMap")
            nt.links.new(n.outputs["Color"], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
            if "Displacement" in maps:
                dp = img_node(nt, maps["Displacement"], True)
                nt.links.new(mp.outputs[0], dp.inputs["Vector"])
                dn = nt.nodes.new("ShaderNodeDisplacement")
                dn.inputs["Scale"].default_value = 0.02
                nt.links.new(dp.outputs["Color"], dn.inputs["Height"])
                nt.links.new(dn.outputs[0], nt.nodes["Material Output"].inputs["Displacement"])
                m.displacement_method = "BUMP"   # shading only: true displacement (BOTH) moved the plaster +-10 mm and swallowed the calendar and the wall decals (ghost frame, holes, cracks: 0.5-0.7 mm off); walls are seen head-on, so no silhouette is lost
    return m


def plain(name, color, rough=0.6, emit=0.0, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emit
    m.diffuse_color = (*color, 1)
    return m


_MC = {}


def brass_mat():
    """Brushed brass: metallic, anisotropic-looking noise on roughness and bump (no CC0 brass texture is reachable)."""
    if "b" in _MC:
        return _MC["b"]
    m = bpy.data.materials.new("Brass"); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.80, 0.58, 0.24, 1); b.inputs["Metallic"].default_value = 1.0
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (300.0, 6.0, 6.0)
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.0; nz.inputs["Detail"].default_value = 3
    nt.links.new(mp.outputs[0], nz.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs[3].default_value = 0.22; mr.inputs[4].default_value = 0.5
    nt.links.new(nz.outputs["Fac"], mr.inputs[0]); nt.links.new(mr.outputs[0], b.inputs["Roughness"])
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.15
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    m.diffuse_color = (0.8, 0.58, 0.24, 1)
    _MC["b"] = m
    return m


def cork_mat():
    """Cork board: voronoi granules + dark flecks, bumpy."""
    m = bpy.data.materials.new("Cork"); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.92
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vo = nt.nodes.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 140.0
    nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 9.0; nz.inputs["Detail"].default_value = 6
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = (0.20, 0.10, 0.04, 1); cr.color_ramp.elements[1].color = (0.62, 0.42, 0.22, 1)
    cr.color_ramp.elements[0].position = 0.25; cr.color_ramp.elements[1].position = 0.75
    mu = nt.nodes.new("ShaderNodeMath"); mu.operation = "MULTIPLY"
    nt.links.new(vo.outputs["Distance"], mu.inputs[0]); nt.links.new(nz.outputs["Fac"], mu.inputs[1])
    sc_ = nt.nodes.new("ShaderNodeMath"); sc_.operation = "MULTIPLY"; sc_.inputs[1].default_value = 2.2
    nt.links.new(mu.outputs[0], sc_.inputs[0]); nt.links.new(sc_.outputs[0], cr.inputs[0])
    nt.links.new(cr.outputs[0], b.inputs["Base Color"])
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.6; bp.inputs["Distance"].default_value = 0.002
    nt.links.new(vo.outputs["Distance"], bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    m.diffuse_color = (0.5, 0.35, 0.2, 1)
    return m


def note_mat(i, color):
    """Post-it paper: plain colour in Base Color (a later pass swaps in a text texture), paper-fibre bump."""
    m = plain(f"NoteInk_{i}", color, 0.88)
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (500.0, 40.0, 500.0)
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.0; nz.inputs["Detail"].default_value = 4
    nt.links.new(mp.outputs[0], nz.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.12; bp.inputs["Distance"].default_value = 0.0005
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    return m


def book_mat(col, leather):
    key = (col, leather)
    if key not in _MC:
        if leather:
            _MC[key] = pbr(f"Book_L{len(_MC)}", "brown_leather", 2.0, tuple(3.2 * c for c in col), gain=4.0, rough=0.5)
        else:
            _MC[key] = pbr(f"Book_C{len(_MC)}", "quatrefoil_jacquard_fabric", 3.0, tuple(3.8 * c for c in col), gain=6.0, rough=0.8)
    return _MC[key]


def glass_mat(name, uaxis):
    """Window glass with a faint grey-brown grime film: heavier at the corners and bottom edge, smudgy streaks, see-through."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree
    for n_ in list(nt.nodes):
        if n_.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n_)
    out = nt.nodes["Material Output"]
    gl = nt.nodes.new("ShaderNodeBsdfPrincipled")
    gl.inputs["Base Color"].default_value = (1, 1, 1, 1); gl.inputs["Roughness"].default_value = 0.0
    gl.inputs["Transmission Weight"].default_value = 1.0; gl.inputs["IOR"].default_value = 1.0
    dd = nt.nodes.new("ShaderNodeBsdfPrincipled")
    dd.inputs["Base Color"].default_value = (0.26, 0.21, 0.15, 1); dd.inputs["Roughness"].default_value = 0.75
    dd.inputs["Specular IOR Level"].default_value = 0.25
    tc = nt.nodes.new("ShaderNodeTexCoord"); sp = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sp.inputs[0])
    def mth(op, a=None, b=None, c=None, clamp=False):
        n_ = nt.nodes.new("ShaderNodeMath"); n_.operation = op; n_.use_clamp = clamp
        for i, v in enumerate((a, b, c)):
            if isinstance(v, (int, float)):
                n_.inputs[i].default_value = v
            elif v is not None:
                nt.links.new(v, n_.inputs[i])
        return n_.outputs[0]
    u, v = sp.outputs[uaxis], sp.outputs["Z"]
    def rng_(x, a, b, c, d):
        n_ = nt.nodes.new("ShaderNodeMapRange"); n_.clamp = True
        for i, val in zip((1, 2, 3, 4), (a, b, c, d)):
            n_.inputs[i].default_value = val
        nt.links.new(x, n_.inputs[0]); return n_.outputs[0]
    edge_u = rng_(mth("MINIMUM", u, mth("SUBTRACT", 1.0, u)), 0.0, 0.14, 1.0, 0.0)
    edge_v = rng_(mth("MINIMUM", v, mth("SUBTRACT", 1.0, v)), 0.0, 0.14, 1.0, 0.0)
    corner = mth("MULTIPLY", edge_u, edge_v)
    edges = mth("MAXIMUM", mth("MULTIPLY", edge_u, 0.45), mth("MULTIPLY", edge_v, 0.45))
    bottom = rng_(v, 0.0, 0.35, 1.0, 0.0)
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.5; nz.inputs["Detail"].default_value = 6
    mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.0, 1.0, 5.0)   # vertical wipe streaks
    nt.links.new(tc.outputs["Generated"], mp.inputs[0]); nt.links.new(mp.outputs[0], nz.inputs["Vector"])
    smudge = rng_(nz.outputs["Fac"], 0.42, 0.7, 0.0, 1.0)
    base = mth("ADD", mth("ADD", mth("MULTIPLY", bottom, 0.45), edges), mth("MULTIPLY", corner, 0.5))
    fac = mth("ADD", mth("MULTIPLY", mth("ADD", base, 0.15), mth("ADD", 0.35, mth("MULTIPLY", smudge, 0.65))), 0.03, clamp=True)
    fac = mth("MULTIPLY", fac, 0.3, clamp=True)
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fac, mx.inputs[0]); nt.links.new(gl.outputs[0], mx.inputs[1]); nt.links.new(dd.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    return m


def bev(o, w=0.008, seg=2):
    m = o.modifiers.new("bev", "BEVEL")
    m.width = min(w, min(o.dimensions) * 0.35); m.segments = seg; m.limit_method = "ANGLE"
    return o


def rug_mat():
    """Muted Persian/Oriental rug, procedural in object coords (x +-RUG_W/2, y +-RUG_D/2): deep red field, indigo central
    medallion with ochre outlines, indigo corner spandrels, guarded border with an alternating check, fringe, woven bump."""
    m = bpy.data.materials.new("Rug")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.95; b.inputs["Specular IOR Level"].default_value = 0.0
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sp = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sp.inputs[0])
    def M(op, a, bb=None, clamp=False):
        n = nt.nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
        for k, v in enumerate((a, bb)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[k].default_value = v
            else: nt.links.new(v, n.inputs[k])
        return n.outputs[0]
    a = M("DIVIDE", M("ABSOLUTE", sp.outputs[0]), RUG_W / 2)     # 0..1 across the width
    c = M("DIVIDE", M("ABSOLUTE", sp.outputs[1]), RUG_D / 2)     # 0..1 along the length
    rect = M("MAXIMUM", a, c)
    dia = M("ADD", M("DIVIDE", a, 0.62), M("DIVIDE", c, 0.62))     # diamond metric inside the field (1.0 at the medallion tips of a 0.62 field)
    def ramp(inp, stops):
        r = nt.nodes.new("ShaderNodeValToRGB"); r.color_ramp.interpolation = "CONSTANT"
        r.color_ramp.elements[0].position = stops[0][0]; r.color_ramp.elements[0].color = (*stops[0][1], 1)
        for p, col in stops[1:]:
            e = r.color_ramp.elements.new(p); e.color = (*col, 1)
        nt.links.new(inp, r.inputs[0])
        return r.outputs[0]
    RED, RED2 = (0.105, 0.024, 0.02), (0.085, 0.02, 0.02)
    IND, IND2 = (0.014, 0.016, 0.03), (0.024, 0.026, 0.04)
    OCH, CRM = (0.20, 0.125, 0.045), (0.24, 0.20, 0.13)
    field = ramp(dia, [(0.0, IND), (0.22, IND2), (0.32, IND), (0.40, OCH), (0.43, RED), (0.50, CRM), (0.53, RED), (0.78, IND2), (0.82, OCH),
                       (0.86, RED), (1.30, OCH), (1.36, IND), (2.2, IND)])
    # border: guard stripes, main band, guard stripes, fringe
    ck = nt.nodes.new("ShaderNodeTexChecker"); ck.inputs["Scale"].default_value = 16.0
    ck.inputs["Color1"].default_value = (1, 1, 1, 1); ck.inputs["Color2"].default_value = (0, 0, 0, 1)
    nt.links.new(tc.outputs["Object"], ck.inputs["Vector"])
    bord_main = nt.nodes.new("ShaderNodeMix"); bord_main.data_type = "RGBA"; bord_main.inputs[0].default_value = 0.0
    nt.links.new(ck.outputs["Fac"], bord_main.inputs[0])
    bord_main.inputs[6].default_value = (*RED2, 1); bord_main.inputs[7].default_value = (0.05, 0.032, 0.05, 1)
    stripes = ramp(rect, [(0.0, RED), (0.58, OCH), (0.60, IND), (0.64, CRM), (0.66, RED), (0.67, RED), (0.9, RED), (0.91, OCH), (0.935, IND),
                          (0.955, OCH), (0.97, CRM), (1.1, CRM)])
    inband = M("MULTIPLY", M("GREATER_THAN", rect, 0.67), M("LESS_THAN", rect, 0.90))
    bord = nt.nodes.new("ShaderNodeMix"); bord.data_type = "RGBA"
    nt.links.new(inband, bord.inputs[0]); nt.links.new(stripes, bord.inputs[6]); nt.links.new(bord_main.outputs[2], bord.inputs[7])
    inborder = M("GREATER_THAN", rect, 0.58)
    fin = nt.nodes.new("ShaderNodeMix"); fin.data_type = "RGBA"
    nt.links.new(inborder, fin.inputs[0]); nt.links.new(field, fin.inputs[6]); nt.links.new(bord.outputs[2], fin.inputs[7])
    # woven look: fine weave checker + wool noise modulate brightness
    wv = nt.nodes.new("ShaderNodeTexChecker"); wv.inputs["Scale"].default_value = 160
    wv.inputs["Color1"].default_value = (1, 1, 1, 1); wv.inputs["Color2"].default_value = (0.82, 0.82, 0.82, 1)
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6.0; nz.inputs["Detail"].default_value = 4
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    mu = nt.nodes.new("ShaderNodeMix"); mu.data_type, mu.blend_type = "RGBA", "MULTIPLY"; mu.inputs[0].default_value = 1
    nt.links.new(fin.outputs[2], mu.inputs[6]); nt.links.new(wv.outputs["Color"], mu.inputs[7])
    mu2 = nt.nodes.new("ShaderNodeMix"); mu2.data_type, mu2.blend_type = "RGBA", "MULTIPLY"; mu2.inputs[0].default_value = 0.6   # worn patches
    nt.links.new(mu.outputs[2], mu2.inputs[6]); nt.links.new(nz.outputs["Color"], mu2.inputs[7])
    nt.links.new(mu2.outputs[2], b.inputs["Base Color"])
    fz = nt.nodes.new("ShaderNodeTexNoise"); fz.inputs["Scale"].default_value = 300.0; fz.inputs["Detail"].default_value = 2
    nt.links.new(tc.outputs["Object"], fz.inputs["Vector"])
    fb = nt.nodes.new("ShaderNodeBump"); fb.inputs["Strength"].default_value = 0.5; fb.inputs["Distance"].default_value = 0.003
    nt.links.new(fz.outputs["Fac"], fb.inputs["Height"]); nt.links.new(fb.outputs[0], b.inputs["Normal"])
    m.diffuse_color = (0.17, 0.035, 0.03, 1)
    return m


def append_objs(blend, pred=None):
    with bpy.data.libraries.load(blend) as (src, dst):
        dst.objects = [n for n in src.objects if (pred is None or pred(n))]
    objs = [o for o in dst.objects if o is not None]
    for o in objs:
        bpy.context.scene.collection.objects.link(o)
        o.parent = None
        for c in list(o.users_collection):
            pass
    return objs


def world_bbox(objs):
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))))


def place_fit(objs, name, parent, loc, rotz=0.0, height=None):
    """Group appended objects under an empty. Recentres xy on the bbox centre, floor at z=0, and
    optionally scales to a target height. loc = where the footprint centre / base goes."""
    lo, hi = world_bbox(objs)
    s = (height / (hi.z - lo.z)) if height else 1.0
    off = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z)) * s
    off.rotate(Euler((0, 0, rotz)))
    e = new_obj(name, None, parent, (loc[0] - off.x, loc[1] - off.y, loc[2] - off.z), (0, 0, rotz))
    e.scale = (s, s, s)
    for o in objs:
        o.parent = e
    return e


# ----------------------------------------------------------------------------- room
def moulding(name, w, t0, t1, z0, z1, base, prof, mat, parent):
    """Mitred picture-frame moulding as ONE welded mesh around the opening (t0..t1, z0..z1) on wall w.
    prof = [(inset from opening edge outward... measured inward into the frame, depth above wall)]; consecutive profile points are joined by quads, so corners mitre exactly."""
    import bmesh
    bm = bmesh.new()
    rings = []
    for u, d in prof:
        pts = [(t0 + u, z0 + u), (t1 - u, z0 + u), (t1 - u, z1 - u), (t0 + u, z1 - u)]
        rings.append([bm.verts.new(_wall_pt(w, t, z, d)) for t, z in pts])
    for a, b in zip(rings, rings[1:]):
        for k in range(4):
            bm.faces.new((a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = new_obj(name, me, parent)
    o.data.materials.append(mat)
    m = o.modifiers.new("es", "EDGE_SPLIT"); m.split_angle = math.radians(35)
    for p in me.polygons: p.use_smooth = True
    return o


def _wall_pt(w, t, z, d):
    c = w.pos + w.sgn * d
    return (c, t, z) if w.axis == "x" else (t, c, z)


class Wall:
    """Wall in room-local coordinates; t = coordinate along the wall, z up, o = distance into the room."""
    def __init__(self, axis, pos, sgn, half):
        self.axis, self.pos, self.sgn, self.half = axis, pos, sgn, half

    def box(self, name, t0, t1, z0, z1, o0, o1, mat, parent):
        d = o1 - o0
        c = self.pos + self.sgn * (o0 + d / 2)
        if self.axis == "x":
            return box(name, (c, (t0 + t1) / 2, (z0 + z1) / 2), (d, t1 - t0, z1 - z0), mat, parent)
        return box(name, ((t0 + t1) / 2, c, (z0 + z1) / 2), (t1 - t0, d, z1 - z0), mat, parent)


def cut(t0, t1, z0, z1, op):
    """Rectangle minus an opening (ot0, ot1, oz0, oz1): list of rectangles."""
    if not op or op[1] <= t0 or op[0] >= t1 or op[3] <= z0 or op[2] >= z1:
        return [(t0, t1, z0, z1)]
    ot0, ot1, oz0, oz1 = max(op[0], t0), min(op[1], t1), max(op[2], z0), min(op[3], z1)
    r = []
    if ot0 > t0: r.append((t0, ot0, z0, z1))
    if ot1 < t1: r.append((ot1, t1, z0, z1))
    if oz0 > z0: r.append((ot0, ot1, z0, oz0))
    if oz1 < z1: r.append((ot0, ot1, oz1, z1))
    return r


REVEAL_R = 0.025   # plaster arris radius
LINTEL_H, LINTEL_LAP = 0.14, 0.012   # headon2 timber lintel height; plaster overlaps its sides and top by this much


def deep_window(room, mats, nm, w, I, O, back_t, name_prefix, glass_axis):
    """Splayed 0.6 m reveal: ONE welded plaster shell (outer face, splay with rounded arris, inner strip), stone sill, frame set 0.15 m in
    from the outer face, 2x3 panes, folded scuri, timber lintel. w = Wall (t along the wall, d into the room), I/O = inner/outer opening (t0,t1,z0,z1)."""
    import bmesh
    T, r = WALL_T, REVEAL_R
    total = T + PAN                       # depth from the plaster face to the outer face
    lerp = lambda a, b, s: tuple(x + (y - x) * s for x, y in zip(a, b))
    def rect(R, o):                       # expand sides + head by o (the sill edge stays put)
        return [(R[0] - o, R[2]), (R[1] + o, R[2]), (R[1] + o, R[3] + o), (R[0] - o, R[3] + o)]
    rings = []
    for k in range(6):                    # quarter-round arris
        th = math.radians(90 * k / 5); o, b = r * (1 - math.sin(th)), r * (1 - math.cos(th))
        rings.append((b, rect(lerp(I, O, b / total), o)))
    rings.append((total, rect(O, 0.0)))
    bm = bmesh.new()
    def ring_v(b, pts):
        return [bm.verts.new(_wall_pt(w, t, z, PAN - b)) for t, z in pts]
    rv = [ring_v(b, p) for b, p in rings]
    bt = back_t
    ringA = ring_v(PAN, rect(I, r - 0.002))      # short step back to the wall plane, 2 mm inside the plaster/wainscot cut edges (covers them)
    bfront = ring_v(PAN, [(bt[0], bt[2]), (bt[1], bt[2]), (bt[1], bt[3]), (bt[0], bt[3])])
    bback = ring_v(total, [(bt[0], bt[2]), (bt[1], bt[2]), (bt[1], bt[3]), (bt[0], bt[3])])
    def strip(a, b):
        for k in range(4): bm.faces.new((a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]))
    for a, b in zip(rv, rv[1:]): strip(a, b)
    strip(rv[0], ringA); strip(ringA, bfront); strip(bfront, bback); strip(bback, rv[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(nm); bm.to_mesh(me); bm.free()
    sh = new_obj(nm, me, room); sh.data.materials.append(mats["plaster"])
    for p in me.polygons: p.use_smooth = True
    sp = sh.modifiers.new("es", "EDGE_SPLIT"); sp.split_angle = math.radians(35)
    # frame 0.15 m in from the outer face; rect there
    sf = (total - 0.15) / total
    R = lerp(I, O, sf)
    farm.sash(sys.modules[__name__], room, w, R, PAN - (total - 0.15), name_prefix, farm.frame_paint(sys.modules[__name__]))   # rebated two-leaf casement + cylinder glass
    # stone sill (pietra di Langa): 0.45+ deep, 0.05 thick, top slopes 6 mm toward the room, sits in the jambs
    zt = I[2]; st0, st1 = I[0] - 0.04, I[1] + 0.04
    dF, dB = PAN, PAN - total + 0.15 + 0.0           # front flush with the plaster face; back at the frame
    pts = []
    for d, ztop in ((dF, zt - 0.003), (dB, zt + 0.003)):
        for t in (st0, st1): pts += [(t, zt - 0.05, d), (t, ztop, d)]
    v = [_wall_pt(w, t, z, d) for t, z, d in pts]
    faces = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    so = new_obj(f"{name_prefix}_Sill", mesh_from(f"{name_prefix}_Sill", v, faces), room)
    so.data.materials.append(mats["stone"])
    bm2 = bmesh.new(); bm2.from_mesh(so.data); bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces); bm2.to_mesh(so.data); bm2.free()
    # folded scuri: per side two 0.35 leaves stacked against the splayed jamb
    ang = math.atan2(((O[0] - I[0]) if True else 0), total)
    for side in (0, 1):
        sg = 1 if side == 0 else -1
        for leaf in range(2):
            b0 = (total - 0.15 - 0.045) - 0.35 * 0 - 0.0   # frame back face
            sm = (total - 0.15 - 0.04 - 0.175) / total     # leaf mid depth fraction along the splay
            Rm = lerp(I, O, sm)
            tj = Rm[0] if side == 0 else Rm[1]
            thick = 0.026
            off = (thick / 2 + 0.002 + leaf * (thick + 0.003)) * sg   # leaf 2 stacks on leaf 1 (folded)
            tc = tj + off
            dmid = PAN - (total - 0.15 - 0.04 - 0.175)
            zlo, zhi = Rm[2] + 0.012, Rm[3] - 0.01   # 12 mm clear of the stone sill (its top slopes +3 mm toward the frame)
            cx, cy = _wall_pt(w, tc, 0, dmid)[:2]
            size = (0.35, thick, zhi - zlo) if w.axis == "x" else (thick, 0.35, zhi - zlo)
            rz = (-sg if w.axis == "x" else sg) * ang * (1 if w.sgn > 0 else 1)
            ob = box(f"{name_prefix.replace('Win', 'Scuro')}_{side}{leaf}", (cx, cy, (zlo + zhi) / 2), size, mats["rail"], room, rotz=rz)
            ob["leaf"] = 1
    # timber lintel on the plaster face above the head
    w.box(f"Lintel_{name_prefix}", I[0] - 0.20, I[1] + 0.20, I[3] + r, I[3] + r + LINTEL_H, 0.0, PAN - 0.005, farm.lintel_mat("Y" if w.axis == "x" else "X"), room)   # flush: 5 mm behind the plaster face, plaster laps its edges
    return R


def build_room(room, mats):
    rj = random.Random(3)
    hx, hy = RX / 2, RY / 2
    for nm_, zz in (("Floor", 0.0), ("Ceiling", H)):   # zero-thickness planes so floor..ceiling measures exactly H
        pl_ = new_obj(nm_, mesh_from(nm_, [(-hx, -hy, zz), (hx, -hy, zz), (hx, hy, zz), (-hx, hy, zz)], [(0, 1, 2, 3) if nm_ == "Floor" else (0, 3, 2, 1)]), room)   # ceiling normal points down into the room
        pl_.data.materials.append((farm.mortar_mat() if HEADON2 else mats["floor"]) if nm_ == "Floor" else mats["ceiling"])
    if HEADON2:   # farmhouse: travi e assi ceiling, cotto tiles (the Floor plane at z=0 is the mortar bed)
        farm.ceiling(sys.modules[__name__], room); farm.beam_bearings(sys.modules[__name__], room); farm.floor(sys.modules[__name__], room); farm.hex_plaster(mats["plaster"], mats["plasterup"]); farm.trowel(mats["plaster"], mats["plasterup"])
        if WAINSCOT == "a": mats["plasterup"] = farm.dado_band(sys.modules[__name__], mats["plasterup"])
    for i, x in enumerate(()) if HEADON2 else enumerate in enumerate((-RX / 3, 0.0, RX / 3)):
        box(f"Beam_x{i}", (x, 0, H - 0.06), (0.16, RY, 0.12), mats["rail"], room)
    for i, y in enumerate(() if HEADON2 else (-RY / 3, 0.0, RY / 3)):
        box(f"Beam_y{i}", (0, y, H - 0.05), (RX, 0.16, 0.10), mats["rail"], room)   # joists sit 2 cm higher than the girders: crossing soffits were coplanar (z-fight = black/white coffer squares)
    # plaster shell (window opening in the west wall)
    win = (WIN_Y0, WIN_Y1, SILL, WIN_TOP)
    xw = -hx - WALL_T / 2
    if not HEADON2:
      for i, (t0, t1, z0, z1) in enumerate(cut(-hy, hy, 0, H, win)):
        box(f"Shell_W{i}", (xw, (t0 + t1) / 2, (z0 + z1) / 2), (WALL_T, t1 - t0, z1 - z0), mats["plaster"], room)
    box("Shell_E", (hx + WALL_T / 2, 0, H / 2), (WALL_T, RY, H), mats["plaster"], room)
    box("Shell_N", (0, hy + WALL_T / 2, H / 2), (RX + 2 * WALL_T, WALL_T, H), mats["plaster"], room)
    win2 = (WIN2_X0, WIN2_X1, SILL, WIN2_TOP)
    if not HEADON2:
      for i, (t0, t1, z0, z1) in enumerate(cut(-hx - WALL_T, hx + WALL_T, 0, H, win2)):
        box(f"Shell_S{i}", ((t0 + t1) / 2, -hy - WALL_T / 2, (z0 + z1) / 2), (t1 - t0, WALL_T, z1 - z0), mats["plaster"], room)
    walls = {"W": Wall("x", -hx, +1, hy), "E": Wall("x", hx, -1, hy), "S": Wall("y", -hy, +1, hx), "N": Wall("y", hy, -1, hx)}
    if HEADON2:   # deep splayed reveals (welded shells); wainscot/plaster cut around the arris-expanded openings
        rr = REVEAL_R
        outer1 = (WIN_Y0 + 0.135, WIN_Y1 - 0.135, SILL, SILL + 1.40)
        outer2 = (WIN2_X0 + 0.07, WIN2_X1 - 0.07, SILL, WIN2_TOP - 0.10)
        deep_window(room, mats, "Shell_W", walls["W"], win, outer1, (-hy, hy, 0, H), "Win", "Y")
        deep_window(room, mats, "Shell_S", walls["S"], win2, outer2, (-hx - WALL_T, hx + WALL_T, 0, H), "Win2", "X")
        farm.scuri(sys.modules[__name__], room)
        win = (win[0] - rr, win[1] + rr, win[2], win[3] + rr); win2 = (win2[0] - rr, win2[1] + rr, win2[2], win2[3] + rr)
    def lap_cut(t0, t1, z0, z1, op, k=""):   # plaster around the opening, the flush lintel (lapped by LINTEL_LAP) and the beam-end pockets (W, E walls)
        holes = [(op[0] + REVEAL_R - 0.20 + LINTEL_LAP, op[1] - REVEAL_R + 0.20 - LINTEL_LAP, op[3], op[3] + LINTEL_H - LINTEL_LAP)] if HEADON2 and op else []
        rs = cut(t0, t1, z0, z1, op)
        for h_ in holes: rs = [r_ for r in rs for r_ in cut(*r, h_)]
        if HEADON2 and k in ("W", "E"):   # pockets only inside a top band, so their cut lines don't run down the wall as seams
            pk = farm.beam_pockets(); zb = min(p_[2] for p_ in pk) - 0.012
            band = [r for r in rs if r[3] > zb]
            rs = [r for r in rs if r[3] <= zb] + [(r[0], r[1], r[2], zb) for r in band if r[2] < zb]
            top = [(r[0], r[1], max(r[2], zb), r[3]) for r in band]
            for h_ in pk: top = [r_ for r in top for r_ in cut(*r, h_)]
            rs += top
        return rs
    for k, w in walls.items():
        op = win if k == "W" else (win2 if k == "S" else None)
        L = 2 * w.half
        if HEADON2 and WAINSCOT == "a":   # no panelling: limewashed plaster from the floor (dado band painted in the material)
            for i, (t0, t1, a, b) in enumerate(lap_cut(-w.half, w.half, 0, H - (farm.PLANK_T + farm.PLASTER_TOP_GAP if HEADON2 else 0.0), op, k)):
                w.box(f"PlasterUp_{k}{i}", t0, t1, a, b, 0, PAN, mats["plasterup"], room)
            continue
        opp = (op[0] - 0.045, op[1] + 0.045, op[2] - 0.05, op[3]) if HEADON2 and op else op   # stiles/panels stop 0.05 under the stone sill and clear its 0.04 ears
        ears = (op[0] - 0.045, op[1] + 0.045, op[2] - 0.05, op[2] + 0.005) if HEADON2 and op else None
        # backing slab up to the top rail (headon2: also cut around the sill ears)
        for i, (t0, t1, z0, z1) in enumerate([r_ for r in cut(-w.half, w.half, 0, DADO + 0.03 if HEADON2 else 2.5, op) for r_ in cut(*r, ears)]):
            w.box(f"PanSlab_{k}{i}", t0, t1, z0, z1, 0, 0.012, mats["panel"], room)
        # traditional layout: moulded skirting (0.15), dado rail at 0.90, stiles 0.10, tall raised panels 0.45-0.60 wide, two tiers
        vm = mats["rail_vx"] if w.axis == "x" else mats["rail_vy"]
        rails = {"skirt": (0, 0.15, 0.022), "skirtcap": (0.15, 0.17, 0.03), "chair": (DADO - 0.025, DADO + 0.015, 0.024),
                 "chaircap": (DADO + 0.015, DADO + 0.03, 0.03), "top": (2.42, 2.5, 0.03)}
        if HEADON2:   # wainscot only: no top rail, plaster above the dado
            rails.pop("top")
            for i, (t0, t1, a, b) in enumerate(lap_cut(-w.half, w.half, DADO + 0.03, H - (farm.PLANK_T + farm.PLASTER_TOP_GAP if HEADON2 else 0.0), op, k)):
                w.box(f"PlasterUp_{k}{i}", t0, t1, a, b, 0, PAN, mats["plasterup"], room)
        for rn, (z0, z1, dep) in rails.items():
            for i, (t0, t1, a, b) in enumerate(cut(-w.half, w.half, z0, z1, op)):
                bev(w.box(f"Rail_{k}_{rn}{i}", t0, t1, a, b, 0, dep, mats["rail"], room), 0.004, 2)
        n = max(3, round(L / 0.6))
        sw = 0.10
        zones = ((0.17, DADO - 0.025),) if HEADON2 else ((0.17, 0.875), (0.93, 2.42))
        for j in range(n + 1):
            t = -w.half + j * L / n
            for zi, (z0, z1) in enumerate(zones):
                for i, (t0, t1, a, b) in enumerate(cut(t - sw / 2, t + sw / 2, z0, z1, opp)):
                    bev(w.box(f"Stile_{k}{j}_{zi}{i}", max(t0, -w.half), min(t1, w.half), a, b, 0, 0.022, vm, room), 0.004, 2)
        bays = []
        for j in range(n):
            ta, tb = -w.half + j * L / n + sw / 2, -w.half + (j + 1) * L / n - sw / 2
            for zi, (z0, z1) in enumerate(zones):
                if opp and opp[1] > ta and opp[0] < tb and opp[3] > z0 and opp[2] < z1:
                    if HEADON2:   # split at the opening: full-height panels beside the jambs, a short one under the sill
                        if opp[0] - ta >= 0.12: bays.append((j, zi, "a", ta, opp[0], z0, z1))
                        if tb - opp[1] >= 0.12: bays.append((j, zi, "b", opp[1], tb, z0, z1))
                        if zi == 0 and opp[2] - 0.015 - z0 >= 0.30: bays.append((j, zi, "", max(ta, opp[0]), min(tb, opp[1]), z0, opp[2] - 0.015))   # top under the bookcase top
                        continue
                    if zi == 0 and op[2] - 0.04 - z0 >= 0.30:
                        z1 = op[2] - 0.04
                    else:
                        continue
                bays.append((j, zi, "", ta, tb, z0, z1))
        for j, zi, sfx, ta, tb, z0, z1 in bays:
                if tb - ta < (0.12 if HEADON2 else 0.3):
                    continue
                dj = rj.uniform(-0.001, 0.001)
                ins, bw = 0.045, 0.02
                bev(w.box(f"PanRaised_{k}{j}_{zi}{sfx}", ta + ins, tb - ins, z0 + ins, z1 - ins, 0, 0.028 + dj, vm, room), 0.008, 3)
                # sticking moulding around the panel: one mitred welded mesh (ogee-ish profile), not four butted boxes
                moulding(f"PanMould_{k}{j}_{zi}{sfx}", w, ta, tb, z0, z1, 0.022,
                         [(0, 0.022 + 0.0), (0, 0.030), (0.004, 0.0345), (0.010, 0.036), (0.016, 0.0345), (0.021, 0.031), (0.027, 0.0245), (0.033, 0.0165)], mats["rail"], room)
        # cornice (stepped)
        for ci, (z0, z1, dep) in enumerate(() if HEADON2 else ((2.5, 2.58, 0.06), (2.58, 2.65, 0.10), (2.65, 2.7, 0.14))):   # no cornice under a beam ceiling
            z0, z1 = z0 + H - 2.7, z1 + H - 2.7   # cornice hangs from the ceiling
            w.box(f"Cornice_{k}{ci}", -w.half, w.half, z0, z1, 0, dep, mats["rail"], room)
    if not HEADON2:
        # window frame + mullions (no glass in draft)
        f, wm = 0.07, mats["frame"]
        cy, wl = (WIN_Y0 + WIN_Y1) / 2, WIN_Y1 - WIN_Y0
        zc = (SILL + WIN_TOP) / 2
        box("Win_Sill", (-hx + 0.01, cy, SILL - 0.015), (0.22, 1.6, 0.03), wm, room)
        box("Win_Top", (-hx - 0.04, cy, WIN_TOP - f / 2), (0.1, wl, f), wm, room)
        box("Win_L", (-hx - 0.04, WIN_Y0 + f / 2, zc), (0.1, f, WIN_TOP - SILL), wm, room)
        box("Win_R", (-hx - 0.04, WIN_Y1 - f / 2, zc), (0.1, f, WIN_TOP - SILL), wm, room)
        for i, yy in enumerate((WIN_Y0 + wl / 3, WIN_Y0 + 2 * wl / 3)):
            box(f"Win_MullV{i}", (-hx - 0.04, yy, zc), (0.06, 0.05, WIN_TOP - SILL), wm, room)
        box("Win_MullH", (-hx - 0.04, cy, zc + 0.1), (0.06, wl, 0.05), wm, room)
        if A["quality"] == "final":
            g = glass_mat("Win_Glass", "Y")
            gl = box("Win_Glass", (-hx - 0.09, cy, zc), (0.01, wl, WIN_TOP - SILL), g, room)
            gl.visible_shadow = gl.visible_diffuse = gl.visible_transmission = False   # sun and sky light pass straight in
        # second window, south (left) wall (same frame and glass; own portal light is made in build_sky)
        cx2, wl2 = (WIN2_X0 + WIN2_X1) / 2, WIN2_X1 - WIN2_X0
        yw = -hy - 0.04
        box("Win2_Sill", (cx2, -hy + 0.01, SILL - 0.015), (wl2 + 0.1 if HEADON2 else 1.6, 0.22, 0.03), wm, room)
        box("Win2_Top", (cx2, yw, WIN2_TOP - f / 2), (wl2, 0.1, f), wm, room)
        box("Win2_L", (WIN2_X0 + f / 2, yw, zc), (f, 0.1, WIN2_TOP - SILL), wm, room)
        box("Win2_R", (WIN2_X1 - f / 2, yw, zc), (f, 0.1, WIN2_TOP - SILL), wm, room)
        for i, xx in enumerate((WIN2_X0 + wl2 / 3, WIN2_X0 + 2 * wl2 / 3)):
            box(f"Win2_MullV{i}", (xx, yw, zc), (0.05, 0.06, WIN2_TOP - SILL), wm, room)
        box("Win2_MullH", (cx2, yw, zc + 0.1), (wl2, 0.06, 0.05), wm, room)
        if A["quality"] == "final":
            gl2 = box("Win2_Glass", (cx2, -hy - 0.09, zc), (wl2, 0.01, WIN2_TOP - SILL), glass_mat("Win2_Glass", "X"), room)
            gl2.visible_shadow = gl2.visible_diffuse = gl2.visible_transmission = False




def fill_bookcase(e, shelf_blend, books, rnd, tops, flat_prob=0.12):
    sh = append_objs(shelf_blend)
    for o in sh:
        o.parent = e
    for ti, zt in enumerate(tops):
        gap = (tops[ti + 1] if ti + 1 < len(tops) else 2.06) - zt - 0.02
        x = -0.60
        guard = 0
        while x < 0.58 and guard < 200:
            guard += 1
            src = rnd.choice(books)
            if rnd.random() < 0.035:
                x += rnd.uniform(0.04, 0.14)   # small gap / leaning space
                continue
            flat = rnd.random() < flat_prob
            rot = Euler((0, math.radians(-90) if flat else 0, 0))
            loc0 = src.location.copy()
            M = Matrix.LocRotScale(loc0, rot, src.scale)
            pts = [M @ Vector(c) for c in src.bound_box]
            lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
            hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
            w = hi.x - lo.x
            if hi.z - lo.z > gap or x + w > 0.62:
                if x + 0.05 > 0.58:
                    break
                x += 0.02
                guard += 5
                continue
            n_stack = rnd.randint(2, 3) if flat else 1
            z = zt
            for k in range(n_stack):
                src2 = src if k == 0 else rnd.choice(books)
                M2 = Matrix.LocRotScale(src2.location, rot, src2.scale)
                p2 = [M2 @ Vector(c) for c in src2.bound_box]
                lo2 = Vector((min(p.x for p in p2), min(p.y for p in p2), min(p.z for p in p2)))
                hi2 = Vector((max(p.x for p in p2), max(p.y for p in p2), max(p.z for p in p2)))
                if z + (hi2.z - lo2.z) > zt + gap:
                    break
                o = src2.copy()                # shares mesh data
                bpy.context.scene.collection.objects.link(o)
                o.parent = e
                o.rotation_euler = rot
                o.location = src2.location + Vector((x - lo2.x, -0.24 - lo2.y, z - lo2.z))
                z += hi2.z - lo2.z
            x += w + 0.002


def desk_props(room, zt):
    """Pencils, a pen in a cup, a black pen and a closed A5 notebook (own RNG: leaves the layout stream untouched)."""
    wood = plain("PencilYellow", (0.85, 0.62, 0.08), 0.4)
    tipm = plain("PencilWood", (0.75, 0.55, 0.35), 0.8)
    lead = plain("PencilLead", (0.03, 0.03, 0.03), 0.5)
    eras = plain("PencilEraser", (0.8, 0.45, 0.45), 0.8)
    ferr = brass_mat()
    L = 0.175
    import bmesh
    def pencil(name, x, y, rz, col=wood):
        e = new_obj(name, None, room, (x, y, zt + 0.004), (0, 0, math.radians(rz)))
        cyl(name + "_body", (0, 0, 0), 0.004, L, col, e, rot=(0, math.radians(90), 0), seg=6)
        bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.004, radius2=0.0004, depth=0.016)
        me = bpy.data.meshes.new(name + "_tip"); bm.to_mesh(me); bm.free()
        t = new_obj(name + "_tip", me, e, (L / 2 + 0.008, 0, 0), (0, math.radians(90), 0)); t.data.materials.append(tipm)
        cyl(name + "_lead", (L / 2 + 0.0165, 0, 0), 0.0006, 0.003, lead, e, rot=(0, math.radians(90), 0), seg=6)
        cyl(name + "_ferr", (-L / 2 - 0.002, 0, 0), 0.0042, 0.006, ferr, e, rot=(0, math.radians(90), 0), seg=8)
        cyl(name + "_eras", (-L / 2 - 0.007, 0, 0), 0.0038, 0.006, eras, e, rot=(0, math.radians(90), 0), seg=8)
    pencil("Pencil_0", DOX - 0.90, DOY + 1.44, 10)
    pencil("Pencil_1", DOX - 0.89, DOY + 1.47, 22, plain("PencilBlue", (0.1, 0.25, 0.5), 0.4))
    pencil("Pencil_2", DOX - 0.91, DOY + 1.41, -6, plain("PencilRed", (0.6, 0.1, 0.08), 0.4))
    pen = plain("PenBlack", (0.02, 0.02, 0.03), 0.25)
    e = new_obj("PenBlack", None, room, (DOX - 0.60, DOY + 1.43, zt + 0.0045), (0, 0, math.radians(-20)))
    cyl("PenBlack_body", (0, 0, 0), 0.0045, 0.14, pen, e, rot=(0, math.radians(90), 0), seg=16)
    cyl("PenBlack_cap", (0.045, 0, 0), 0.0049, 0.05, brass_mat(), e, rot=(0, math.radians(90), 0), seg=16)
    # pen standing in a small cup: "Pen" is 0.008 across and 0.14 tall
    cyl("PenCup", (DOX - 1.06, DOY + 1.93, zt + 0.045), 0.04, 0.09, plain("PenCupGlaze", (0.15, 0.2, 0.3), 0.3), room, seg=24)
    cyl("Pen", (DOX - 1.06, DOY + 1.93, zt + 0.07), 0.004, 0.14, plain("PenGoldBody", (0.7, 0.55, 0.15), 0.3, metal=1.0), room, seg=16)
    # A5 notebook 0.148 x 0.21 x 0.015
    cov = pbr("NotebookCover", "brown_leather", 1.5, (0.20, 0.60, 0.42), gain=4.0, rough=0.55)
    pag = plain("NotebookPages", (0.85, 0.8, 0.65), 0.9)
    nb = new_obj("Notebook", None, room, (DOX - 1.45, DOY + 1.55, zt), (0, 0, 0))
    box("Notebook_bottom", (0, 0, 0.0015), (0.148, 0.21, 0.003), cov, nb)
    box("Notebook_top", (0, 0, 0.0135), (0.148, 0.21, 0.003), cov, nb)
    box("Notebook_spine", (-0.071, 0, 0.0075), (0.006, 0.21, 0.015), cov, nb)
    box("Notebook_pages", (0.002, 0, 0.0075), (0.14, 0.2, 0.009), pag, nb)
    box("Notebook_band", (0.045, 0, 0.0075), (0.012, 0.21, 0.015), plain("NotebookBand", (0.02, 0.02, 0.02), 0.5), nb)


def library_case(name, y0, y1, nshelf, mat, rnd, x0):
    """Built-in library bookcase on the window wall, back at x0, spanning y0..y1: sides and boards 0.03, depth 0.30, board pitch 0.33
    (clear height 0.30), nshelf+1 boards (floor board .. top board), books 0.15-0.28 tall, 0.02-0.05 thick, 0.17-0.24 deep."""
    W, D, T = y1 - y0, SHELF_D, SHELF_T
    top = nshelf * SHELF_PITCH + T
    box(f"{name}_back", (x0 + 0.005, (y0 + y1) / 2, top / 2), (0.01, W, top), mat, room_ref[0])
    for sy in (y0 + T / 2, y1 - T / 2):
        box(f"{name}_side", (x0 + D / 2, sy, top / 2), (D, T, top), mat, room_ref[0])
    cols = [(0.3, 0.05, 0.04), (0.06, 0.15, 0.08), (0.06, 0.08, 0.2), (0.35, 0.22, 0.08), (0.45, 0.38, 0.25), (0.22, 0.1, 0.12), (0.12, 0.12, 0.14)]
    for k in range(nshelf + 1):
        zb = k * SHELF_PITCH
        box(f"{name}_board", (x0 + D / 2, (y0 + y1) / 2, zb + T / 2), (D, W - 2 * T, T), mat, room_ref[0])
        if k == nshelf:
            break
        yy = y0 + T + 0.01
        yend = y1 - T - 0.01 - (rnd.uniform(0.0, 0.18) if k % 2 else 0.0)   # some shelves end with a gap
        while True:
            w, hb, dep = rnd.uniform(0.02, 0.05), rnd.uniform(0.15, 0.28), rnd.uniform(0.17, 0.24)
            if yy + w > yend:
                break
            bk = box(f"{name}_book{k}_{int(yy * 1000)}", (x0 + 0.012 + dep / 2, yy + w / 2, zb + T + hb / 2), (dep, w, hb),
                     book_mat(rnd.choice(cols), rnd.random() < 0.6), room_ref[0])
            bev(bk, 0.003, 1)
            yy += w + 0.002


NOTE_TODO = ["call\nthe vet", "pay\nrent"]


def add_note_text(m, i, col):
    """Handwritten to-do text (Caveat) on the paper colour, plugged into the NoteInk Base Color."""
    from PIL import Image, ImageDraw, ImageFont
    import tempfile
    if os.environ.get("NOTE_TEXT", "1") == "0":   # app deliverables: blank paper, the app draws the live to-dos on the Note_* quads (frames.json)
        print(f"note {i}: blank (NOTE_TEXT=0)", flush=True)
        return
    W_, H_ = 432, 558
    enc = lambda c: 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055   # the PNG is read as sRGB: encode the linear paper colour
    im = Image.new("RGB", (W_, H_), tuple(round(enc(c) * 255) for c in col)); d = ImageDraw.Draw(im)
    f_ = ImageFont.truetype(os.path.join(HERE, "overlay", "Caveat.ttf"), 156)   # widest line ~70 % of the sheet width, centred
    lines = NOTE_TODO[i].split("\n")
    ln_h = 135
    y0 = (H_ - ln_h * len(lines)) // 2 - 30
    for k_, ln_ in enumerate(lines):
        d.text((W_ / 2, y0 + k_ * ln_h), ln_, font=f_, fill=(18, 18, 40), anchor="mt")
    p_ = os.path.join(tempfile.gettempdir(), f"note_todo_{i}.png"); im.save(p_)
    nt = m.node_tree; t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(p_); t.image.pack()
    nt.links.new(t.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])


DIAL_EV = [(9.0, 10.5, (0.85, 0.30, 0.22)), (13.0, 14.0, (0.15, 0.55, 0.65)), (16.0, 17.5, (0.40, 0.62, 0.25))]   # (h0, h1, linear albedo)
DIAL_DY, DIAL_R0, DIAL_R1, DIAL_CZ, DIAL_ALPHA = -0.1215, 0.07, 0.128, 1.732, 0.75   # sector plane (clock local), radii, centre height, glaze alpha


def add_dial_events(clock_root, EV=None):
    """Sample event sectors: coloured glaze pie slices on the dial face (just in front of the glass, under the hands).
    DIAL_EVENTS=0 (run.sh default): clean dial, the app draws the live sectors (live/dial.py relight layers)."""
    import bmesh
    if EV is None and os.environ.get("DIAL_EVENTS", "1") == "0":
        print("dial events: none (DIAL_EVENTS=0)", flush=True)
        return None
    EV = DIAL_EV if EV is None else EV
    DY = DIAL_DY
    bm = bmesh.new()
    for k_, (h0, h1, col) in enumerate(EV):
        a0, a1 = (h0 % 12) * 30, (h1 % 12) * 30
        n = max(2, int((a1 - a0) / 3)); ring = []
        for j in range(n + 1):
            a = math.radians(a0 + (a1 - a0) * j / n)
            for r in (DIAL_R0, DIAL_R1):
                ring.append(bm.verts.new((r * math.sin(a), DY, DIAL_CZ + r * math.cos(a))))
        for j in range(n):
            f = bm.faces.new((ring[2 * j], ring[2 * j + 1], ring[2 * j + 3], ring[2 * j + 2])); f.material_index = k_
    me = bpy.data.meshes.new("Events"); bm.to_mesh(me); bm.free()
    ev = bpy.data.objects.new("Events", me); bpy.context.scene.collection.objects.link(ev); ev.parent = clock_root
    for h0, h1, col in EV:
        m = bpy.data.materials.new("Ev"); m.use_nodes = True; bs = m.node_tree.nodes["Principled BSDF"]
        bs.inputs["Base Color"].default_value = (*col, 1); bs.inputs["Roughness"].default_value = 0.6; bs.inputs["Alpha"].default_value = DIAL_ALPHA
        me.materials.append(m)
    return ev


def build_furniture(room, mats):
    rnd = random.Random(7)
    r2 = random.Random(41)
    room_ref[0] = room
    hx, hy = RX / 2, RY / 2
    q = A["quality"]
    wall_w, wall_n = -hx + PAN, hy - PAN     # panelled wall surfaces (west = window wall, north = desk wall)
    box("Rug", (-0.4, 0.0, 0.0105) if HEADON2 else (-0.4, 0.3, 0.0105), (RUG_W, RUG_D, 0.021), mats["rug"], room)
    # --- desk 1.40 x 0.70 x 0.75 against the north (right) wall, 0.02 gap
    seg0 = set(bpy.data.objects.keys())
    dx0 = wall_w + 0.02
    dx1 = dx0 + 1.40
    dy = wall_n - 0.02 - 0.35
    dcx = (dx0 + dx1) / 2
    box("Desk_Top", (dcx, dy, 0.725), (1.40, 0.70, 0.05), mats["desk"], room)
    for sx, nm in ((dx0 + 0.2, "L"), (dx1 - 0.2, "R")):
        box(f"Desk_Ped{nm}", (sx, dy, 0.35), (0.4, 0.66, 0.70), mats["desk"], room)
    box("Desk_Modesty", (dcx, dy + 0.3, 0.45), (1.0, 0.03, 0.5), mats["desk"], room)
    zt = 0.75
    paper = plain("Paper", (0.9, 0.88, 0.8), 0.9)
    for i in range(5):   # US Letter 0.216 x 0.279; Paper_0 square to the desk
        rr_ = rnd.uniform(-30, 30); ox_, oy_ = rnd.uniform(-0.2, 0.2), rnd.uniform(-0.15, 0.1)
        box(f"Paper_{i}", (DOX - 1.20 + (0.012 * i if i else 0), DOY + 1.62 + (0.01 * i if i else 0), zt + 0.0015 * i + 0.0005), (0.216, 0.279, 0.001), paper, room,
            rotz=0.0 if i == 0 else math.radians(rr_ / 6))
    desk_lamp(room, (dx0 + 0.15, dy + 0.15, zt), 0.0, sun_at(A["time"])[0])
    bs = append_objs(fetch.fetch_model("decorative_book_set_01", q), lambda n: "cover" in n)
    for i in range(3):    # stack of books on the desk
        s_ = bs[i * 7 % len(bs)]
        o = s_.copy(); bpy.context.scene.collection.objects.link(o)
        o.parent = None
        o.rotation_euler = (0, math.radians(-90), 0)
        M = Matrix.LocRotScale(s_.location, o.rotation_euler, s_.scale)
        pts = [M @ Vector(c) for c in s_.bound_box]
        mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        o.location = s_.location + Vector((DOX - 1.02 - mn.x, DOY + 1.60 - mn.y, zt + 0.03 * i - mn.z))
        o.parent = room
        o.name = f"DeskBook_{i}"
    bs_t = bs
    pl = append_objs(fetch.fetch_model("potted_plant_02", q))
    pe = place_fit(pl, "DeskPlant", room, (dx1 - 0.2, dy + 0.15, zt), 0.0, 0.45)
    for k_, o in enumerate(pl):
        o.name = f"DeskPlant_{k_}"
    cyl("Inkwell", (DOX - 0.86, DOY + 1.93, zt + 0.03), 0.035, 0.06, plain("Ink", (0.02, 0.02, 0.05), 0.2, metal=0.4), room)
    vase = append_objs(fetch.fetch_model("brass_vase_01", q))
    ve = place_fit(vase, "Vase", room, (DOX - 1.32, DOY + 1.93, zt), 0.0, 0.25)
    ve.scale = (ve.scale[0] * 0.10 / 0.082 * 1.0, ve.scale[1] * 0.10 / 0.082 * 1.0, ve.scale[2])   # 0.10 wide x 0.25 tall
    for k_, o in enumerate(vase):
        o.name = f"Vase_{k_}"
    desk_props(room, zt)
    # --- cork board with its frame 1.20 x 0.90 (centre 1.60 above the floor) on the north wall above the desk, 4 Letter sheets
    bx, bz = dcx, 1.60
    by = wall_n - 0.015
    box("CorkBoard", (bx, by, bz), (1.14, 0.02, 0.84), mats["cork"], room)
    box("BoardFrame_T", (bx, by, bz + 0.435), (1.2, 0.03, 0.03), mats["frame_dark"], room)
    box("BoardFrame_B", (bx, by, bz - 0.435), (1.2, 0.03, 0.03), mats["frame_dark"], room)
    box("BoardFrame_L", (bx - 0.585, by, bz), (0.03, 0.03, 0.84), mats["frame_dark"], room)
    box("BoardFrame_R", (bx + 0.585, by, bz), (0.03, 0.03, 0.84), mats["frame_dark"], room)
    for _ in range(12):   # keep the rnd stream identical to the older 12-note layout (the shelf books depend on it)
        rnd.uniform(-0.03, 0.03); rnd.uniform(-0.03, 0.03)
    # 4 sheets of US Letter paper (0.216 x 0.279 m, portrait), pinned at the top, gently curled; UV "UV" 0..1, V up
    note_pos = [(-0.22, 0.02, 0.0), (0.20, -0.01, 0.0)]
    note_col = [(0.80, 0.77, 0.66), (0.86, 0.80, 0.52), (0.58, 0.68, 0.74), (0.80, 0.60, 0.56)]   # warm white, pale legal yellow (fresh sheet: luminance 0.79, was 0.72 at (0.82, 0.72, 0.42); check_notes.py)
    PIN_COLS = [(0.75, 0.08, 0.06), (0.10, 0.25, 0.65), (0.90, 0.75, 0.10), (0.12, 0.50, 0.20), (0.92, 0.92, 0.88), (0.85, 0.35, 0.60), (0.95, 0.45, 0.10), (0.08, 0.08, 0.08)]
    pin_ms = [plain(f"PinHead{n_}", c_, 0.3) for n_, c_ in enumerate(PIN_COLS)]
    def pin_at(nm_, x_, z_, surf_y, ci_):
        """Push pin on a surface at y = surf_y (faces -y): 9.5 mm round head sitting on it, short steel shaft into the cork."""
        cyl(nm_, (x_, surf_y - 0.002, z_), 0.00475, 0.004, pin_ms[ci_], room, rot=(math.radians(90), 0, 0), seg=16)
        cyl(nm_ + "_shaft", (x_, surf_y + 0.002, z_), 0.0008, 0.004, brass_mat(), room, rot=(math.radians(90), 0, 0), seg=6)
    nface = by - 0.01 - 0.0015
    for i in range(12):
        rr = rnd.uniform(-8, 8)
        if i >= 2:
            continue
        dxx, dz, rd = note_pos[i]
        sw_, sh_n = 0.216, 0.279
        nu, nv = 8, 12
        ph = (i * 1.7, i * 0.9)
        pts = {}
        for jv in range(nv + 1):
            for iu in range(nu + 1):
                u_, v_ = iu / nu, jv / nv
                curl = 0.018 * (1 - v_) ** 2.5 * (1.0 + 0.5 * (u_ - 0.5) * (-1 if i % 2 else 1))
                wav = 0.002 * (1 + math.sin(u_ * 4.5 + ph[0]) * math.sin(v_ * 3.2 + ph[1])) / 2 * (1 - v_)
                pts[(iu, jv)] = (-sw_ / 2 + u_ * sw_, -(curl + wav), -sh_n / 2 + v_ * sh_n, u_, v_)
        order = [(0, 0), (nu, 0), (nu, nv), (0, nv)] + [k_ for k_ in pts if k_ not in ((0, 0), (nu, 0), (nu, nv), (0, nv))]   # BL, BR, TR, TL first
        idx_ = {k_: n_ for n_, k_ in enumerate(order)}
        verts_ = [pts[k_][:3] for k_ in order]
        faces_ = [(idx_[(iu, jv)], idx_[(iu + 1, jv)], idx_[(iu + 1, jv + 1)], idx_[(iu, jv + 1)]) for jv in range(nv) for iu in range(nu)]
        me_ = mesh_from(f"Note_{i}", verts_, faces_, smooth=True)
        uv = me_.uv_layers.new(name="UV")
        for lp in me_.loops:
            uv.data[lp.index].uv = pts[order[lp.vertex_index]][3:5]
        o = new_obj(f"Note_{i}", me_, room, (bx + dxx, nface, bz + dz), (0, 0, math.radians(rd)))
        nm_i = note_mat(i, note_col[i])
        add_note_text(nm_i, i, note_col[i])
        o.data.materials.append(nm_i)   # NoteInk_i: swap Base Color for a text texture (UV "UV", 0..1)
        for sgn_ in ((-1, 1) if i == 0 else (1,)):   # note 0: both top corners; note 1: top-right corner (its left corner is a free-hanging curl)
            pin_at(f"Pin_{i}_{sgn_}", bx + dxx + sgn_ * 0.088, bz + dz + 0.125, nface, i)
    # assortment of push pins stuck in the cork (own RNG), plus empty pin holes; heads 9.5 mm, back face on the cork surface
    rp = random.Random(11)
    cork_y = by - 0.01
    free = [(-0.47, 0.30, 0), (-0.40, -0.31, 4), (-0.10, 0.33, 1), (0.02, -0.28, 2), (0.44, 0.31, 3), (0.47, -0.05, 5), (0.05, 0.12, 6), (-0.47, -0.02, 7)]
    for k_, (px_, pz_, ci_) in enumerate(free):
        pin_at(f"Pin_cork{k_}", bx + px_, bz + pz_, cork_y, ci_)
    hole_m = plain("PinHole", (0.05, 0.035, 0.02), 0.9)
    for k_, (px_, pz_) in enumerate(((-0.30, 0.34), (0.30, -0.33), (0.39, 0.12))):
        cyl(f"PinHole_{k_}", (bx + px_, cork_y - 0.0003, bz + pz_), 0.0011, 0.0007, hole_m, room, rot=(math.radians(90), 0, 0), seg=8)
    if HEADON2:   # desk, props, board and notes were laid out on the north wall; swing them onto the window wall, right of the window
        ycd = 1.13
        M = Matrix.Translation(Vector((wall_w + wall_n, ycd - dcx, 0))) @ Matrix.Rotation(math.radians(90), 4, "Z")
        for nm_ in set(bpy.data.objects.keys()) - seg0:
            o = bpy.data.objects[nm_]
            if o.parent == room:
                o.matrix_basis = M @ o.matrix_basis
            elif o.parent is None:
                print("WARN unparented in desk segment", nm_)
        # wooden desk chair (seat 0.45, overall 0.95), pulled out and angled
        chair = new_obj("ChairRoot", None, room, (-0.55, 0.85, 0), (0, 0, math.radians(165 + 0)))
        cm = mats["desk"]
        def cb(nm, p, sz):
            return box(f"Chair_{nm}", p, sz, cm, chair)
        cb("Seat", (0, 0, 0.43), (0.44, 0.42, 0.04))
        for i_, (lx, ly) in enumerate(((0.19, 0.18), (0.19, -0.18), (-0.19, 0.18), (-0.19, -0.18))):
            cb(f"Leg{i_}", (lx, ly, 0.205), (0.04, 0.04, 0.41))
        for i_, ly in enumerate((0.18, -0.18)):   # rear posts run up to 0.95
            cb(f"Post{i_}", (-0.19, ly, 0.70), (0.04, 0.04, 0.49))
        for i_, zz in enumerate((0.88, 0.76)):
            cb(f"Rail{i_}", (-0.19, 0, zz), (0.03, 0.32, 0.07 if i_ == 0 else 0.05))
        for i_, ly in enumerate((-0.08, 0.0, 0.08)):
            cb(f"Slat{i_}", (-0.19, ly, 0.64), (0.02, 0.03, 0.12))
        cb("Stretch", (0, 0, 0.12), (0.34, 0.03, 0.03))
    # --- no bookcases: panelled walls only
    enc = append_objs(fetch.fetch_model("book_encyclopedia_set_01", q), lambda n: "book" in n)
    for o in enc + bs_t:
        o.hide_render = o.hide_viewport = True
    if HEADON:
        # library bookcases flush to the panelling (x0 = panelling face): under the window (0.69 high) and a full-height case right of it
        xc = wall_w + PAN
        rb = random.Random(5)
        library_case("BkUnder", WIN_Y0, WIN_Y1, 2, mats["desk"], rb, xc)
        if not HEADON2:
            library_case("BkTall", WIN_Y1 + 0.20, WIN_Y1 + 0.95, 6, mats["desk"], rb, xc)
    else:
        # low shelf under the window: 1.20 x 0.30 x 0.55, books 0.20-0.27 tall and 0.02-0.05 thick standing on it
        cyw = (WIN_Y0 + WIN_Y1) / 2
        sx = wall_w + 0.015 + 0.15
        box("LowShelf", (sx, cyw, 0.275), (0.30, 1.20, 0.55), mats["desk"], room)
        bcol = [(0.3, 0.05, 0.04), (0.06, 0.15, 0.08), (0.06, 0.08, 0.2), (0.35, 0.22, 0.08), (0.45, 0.38, 0.25)]
        yy = cyw - 0.6 + 0.03
        while True:
            w, hb = rnd.uniform(0.02, 0.05), rnd.uniform(0.20, 0.27)
            if yy + w > cyw + 0.6 - 0.03:
                break
            bc_ = rnd.choice(bcol)
            bk = box("SmallBook", (sx + 0.02, yy + w / 2, 0.55 + hb / 2), (0.18, w, hb), book_mat(bc_, r2.random() < 0.6), room)
            bev(bk, 0.003, 1)
            bk.name = f"SmallBook_{len(_MC)}_{int(yy * 1000)}"
            yy += w + 0.004
    # --- grandfather clock against the west wall, left of the window, facing +X, back 0.015 from the panelled wall.
    # Asset 0.626 x 0.426 x 2.19 -> uniform in the dial plane (H 2.10, no dial distortion), depth squeezed to 0.28.
    clk = A['clock']
    with bpy.data.libraries.load(clk) as (src, dst):
        dst.objects = list(src.objects)
    co = [o for o in dst.objects if o]
    for o in co:
        bpy.context.scene.collection.objects.link(o)
        o.parent = None
    sc_ = 2.10 / 2.191
    sy_ = 0.28 / 0.426
    place_fit_clock = new_obj("Clock", None, room, (wall_w + 0.015 + 0.188 * sy_, CLOCK_Y, 0), (0, 0, math.radians(90)))
    place_fit_clock.scale = (sc_, sy_, sc_)
    tex_dir = os.path.join(os.path.dirname(fetch.fetch_model('vintage_grandfather_clock_01', q)), 'textures')
    for im in bpy.data.images:
        if 'vintage_grandfather_clock' in im.filepath:
            im.filepath = os.path.join(tex_dir, os.path.basename(im.filepath))
    for o in co:
        o.parent = place_fit_clock
    add_dial_events(place_fit_clock)
    # soft room light: big diffuse warm-white ceiling panel (daylight normally drowns it; keeps the walls/clock readable)
    ld = bpy.data.lights.new("CeilingLight", "AREA"); ld.shape = "SQUARE"; ld.energy, ld.size = 15.0 * RX * RY / 15.12, 3.0 * RX / 3.6
    ld.color = (1.0, 0.78, 0.55)   # ~3500 K
    ld.spread = math.radians(180)
    if HEADON2:   # fill panel just under the plank soffit: only the 3 cm plank band is above it, so no hard boundary on the walls (an area
        # sheet under the beams left a dark band above it; an omni at 2.3 m over-lit the upper walls, which then mirrored in the glass)
        ld.shape, ld.size, ld.size_y = "RECTANGLE", RX - 0.3, RY - 0.3
    new_obj("CeilingLight", ld, room, (0.0, 0.0, H - (farm.PLANK_T + 0.006 if HEADON2 else 0.14)))   # points down (default -Z)
    hh, mh, sh_ = [bpy.data.objects.get(n) for n in ("Clock_HourHand", "Clock_MinuteHand", "Clock_SecondHand")]
    h, mi = int(A["time"][:2]) % 12, int(A["time"][3:])
    t = h * 3600 + mi * 60
    for o, ang in ((hh, t / 43200 * 2 * math.pi - math.radians(226.8)), (mh, (t % 3600) / 3600 * 2 * math.pi), (sh_, 0)):
        if o:
            o.rotation_euler = (0, ang, 0)
    body = bpy.data.objects.get("Clock_Body")
    if body:   # darken the wood ~30%
        for m in {s.material for s in body.material_slots if s.material}:
            nt = m.node_tree
            b = nt.nodes.get("Principled BSDF")
            if not b:
                continue
            inp = b.inputs["Base Color"]
            mx = nt.nodes.new("ShaderNodeMix")
            mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"
            mx.inputs[0].default_value = 1.0
            mx.inputs[7].default_value = (0.7, 0.7, 0.7, 1)
            if inp.links:
                nt.links.new(inp.links[0].from_socket, mx.inputs[6])
            else:
                mx.inputs[6].default_value = inp.default_value
            nt.links.new(mx.outputs[2], inp)


def assert_dimensions(room):
    """Measure room-space bounding boxes and assert (1) the DIMENSIONS.md sizes within 2 % (+3 mm), (2) nothing pokes into a wall,
    (3) no two furniture groups overlap by more than 5 mm."""
    import fnmatch
    bpy.context.view_layer.update()
    inv = room.matrix_world.inverted()
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and not o.hide_render]
    def group(pats):
        obs = [o for o in meshes if any(fnmatch.fnmatch(o.name, p) for p in pats.split(","))]
        assert obs, f"no objects for {pats}"
        pts = [inv @ (o.matrix_world @ Vector(c)) for o in obs for c in o.bound_box]
        lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
        return lo, hi
    def close(a, b):
        return abs(a - b) <= 0.02 * b + 0.003
    SPEC = [  # label, patterns, footprint (sorted, largest first), height (None = two largest sides compared)
        ("Room", "Floor,Ceiling", (RY, RX), H), ("Window sill board", "Win_Sill", (1.50, 0.48), 0.05) if HEADON2 else ("Window sill board", "Win_Sill", (1.60, 0.22), 0.03),
        ("Grandfather clock", "Clock_Body", (0.60, 0.28), 2.10), ("Desk", "Desk_*", (1.40, 0.70), 0.75),
        ("Desk lamp", "DeskLamp*", (0.18,), 0.50), ("Pen", "Pen", (0.008,), 0.14), ("Notebook A5", "Notebook_*", (0.21, 0.148), 0.015),
        ("Paper Letter", "Paper_0", (0.279, 0.216), None), ("Vase", "Vase_*", (0.10,), 0.25),
        ("Cork board + frame", "CorkBoard,BoardFrame_*", (1.20, 0.03), 0.90), ("Note sheet 0", "Note_0", (0.279, 0.216), None),
        ("Note sheet 1", "Note_1", (0.279, 0.216), None),
        *((("Bookcase under window", "BkUnder_*", (round(WIN_Y1 - WIN_Y0, 2), 0.30), 2 * SHELF_PITCH + SHELF_T),
           *(() if HEADON2 else (("Bookcase tall", "BkTall_*", (0.75, 0.30), 6 * SHELF_PITCH + SHELF_T),))) if HEADON else (("Low shelf", "LowShelf", (1.20, 0.30), 0.55),)),
        ("Rug", "Rug", (RUG_D, RUG_W), 0.021)]
    for label, pats, foot, hh_ in SPEC:
        lo, hi = group(pats); d = hi - lo
        if hh_ is None:
            got = sorted(d, reverse=True)[:2]; want = list(foot)
        else:
            got = sorted([d.x, d.y], reverse=True)[:len(foot)]; want = list(foot)
            assert close(d.z, hh_), f"{label}: height {d.z:.3f} != {hh_}"
        print(f"DIM {label:20s} {[round(v, 3) for v in got]} h {d.z:.3f}")
        assert all(close(a, b) for a, b in zip(got, want)), f"{label}: footprint {got} != {want}"
    GROUPS = {"Clock": "Clock_*", "Desk": "Desk_*", "Lamp": "DeskLamp*", "Board": "CorkBoard,BoardFrame_*", **({"CaseUnder": "BkUnder_*", **({} if HEADON2 else {"CaseTall": "BkTall_*"}), **({"Chair": "Chair_*"} if HEADON2 else {})} if HEADON else {"Shelf": "LowShelf", "SmallBooks": "SmallBook_*"}),
              "DeskBooks": "DeskBook_*", "Plant": "DeskPlant_*", "Vase": "Vase_*", "PenCup": "PenCup,Pen",
              "Ink": "Inkwell", "Notebook": "Notebook_*", "Papers": "Paper_*", "Pencils": "Pencil_*", "PenBlack": "PenBlack_*"}
    box_ = {k: group(v) for k, v in GROUPS.items()}
    for k_, (l_, h_) in box_.items():
        print(f"BOX {k_:10s} x {l_.x:.2f}..{h_.x:.2f} y {l_.y:.2f}..{h_.y:.2f} z {l_.z:.2f}..{h_.z:.2f}")
    tol = 0.005
    hx, hy = RX / 2, RY / 2
    for k, (lo, hi) in box_.items():   # inside the room, clear of the panelled walls
        assert lo.x >= -hx + PAN - tol and hi.x <= hx - PAN + tol and lo.y >= -hy + PAN - tol and hi.y <= hy - PAN + tol, f"{k} pokes into a wall {tuple(lo)} {tuple(hi)}"
        assert lo.z >= -tol and hi.z <= H, f"{k} outside floor/ceiling"
    ks = list(box_)
    for i, a in enumerate(ks):
        for b in ks[i + 1:]:
            (l1, h1), (l2, h2) = box_[a], box_[b]
            ov = [min(h1[j], h2[j]) - max(l1[j], l2[j]) for j in range(3)]
            assert not all(v > tol for v in ov), f"{a} intersects {b}: overlap {[round(v, 3) for v in ov]}; {a} {[round(v, 3) for v in l1]}..{[round(v, 3) for v in h1]} {b} {[round(v, 3) for v in l2]}..{[round(v, 3) for v in h2]}"
    print("assert_dimensions: all sizes within 2 %, no wall or object intersections")


# ----------------------------------------------------------------------------- exterior
HOUSE_Z = -2.5   # ground level at the house relative to the floor

# Preview camera (scene/overlay/camera_view.py args): position, yaw (deg clockwise from the window normal), hfov.
# The cedar is placed on the ray through the horizontal middle of the window (~1 deg right of the camera axis).
PV_CAM, PV_YAW, PV_WIN_DEG = (-0.2, -0.05), 26.0, 1.0
CRATE_U = 100.0                                          # distance of the crest (and the cedar) from the window wall
_t = (CRATE_U + RX / 2 + WALL_T + PV_CAM[0]) / math.cos(math.radians(PV_YAW + PV_WIN_DEG))
CRATE_V = PV_CAM[1] + _t * math.sin(math.radians(PV_YAW + PV_WIN_DEG))   # ~77.6: lateral position of the crest
VINE_U0 = 40.0   # vineyards start this far from the house: open meadow in front
ROW_PITCH, ROW_ALPHA = 2.2, math.radians(30.0)   # vine rows run up the fall line towards the view (angle in the (u, v) plane)
ROW_D = (math.cos(ROW_ALPHA), math.sin(ROW_ALPHA))
ROW_N = (-ROW_D[1], ROW_D[0])


def row_rho(u, v):
    """Distance from the crest (m): keeps the cedar's crest clear of vines and trees."""
    return np.hypot(np.asarray(u, float) - CRATE_U, np.asarray(v, float) - CRATE_V)


def in_vine(u, v):
    """Vineyard area: on the slopes beyond the meadow, not on the cedar's crest."""
    return (u > VINE_U0) & (u < 520) & (v > -420) & (v < 380) & (row_rho(u, v) > 30.0)


def terrain_h(u, v, dip=True):
    """Height (m, relative to room floor) at distance u outward from the window wall, lateral
    v (room-local y). A hill whose crest (CRATE_U, CRATE_V) carries the cedar; vineyards slope down
    around it; distant Langhe hills behind, kept low (1-3 deg) with a notch at the sunset bearing."""
    u = np.asarray(u, float)
    v = np.asarray(v, float)
    th = np.degrees(np.arctan2(v - 0.45, u + 3.15))   # bearing from the camera, deg clockwise from the window normal
    dip_far = 1.0 - 0.93 * np.exp(-(((th - (299.0 - WALL_AZ)) / 10.0) ** 2))
    if not dip:
        dip_far = 1.0
    h = HOUSE_Z + 7.0 * np.tanh((v - 30) / 90.0) + 1.2          # tilt: lower to the left
    h = h + 9.0 * np.exp(-(((u - CRATE_U) / 80.0) ** 2 + ((v - CRATE_V) / 38.0) ** 2))      # the knoll under the cedar
    h = h + 3.0 * np.exp(-(((u - 200.0) / 160.0) ** 2 + ((v - 90.0) / 170.0) ** 2))          # broad swell carrying the vineyards
    for (cu, cv, ht, wu, wv) in [(650, -250, 90, 250, 260), (800, 150, 140, 280, 300), (1050, -450, 170, 300, 380),
                                 (500, 520, 80, 220, 250), (1150, 350, 190, 330, 420), (380, -520, 40, 150, 200)]:
        h = h + dip_far * 0.28 * ht * np.exp(-(((u - cu) / wu) ** 2 + ((v - cv) / wv) ** 2))
    h = h + 0.8 * np.sin(u / 23.0 + v / 31.0) * np.exp(-u / 300.0)
    return h


def haze_color(el, az_vec=None):
    """Horizon haze colour (linear) for the sun elevation: pale blue by day, warm pink-orange at sunset."""
    k = min(1.0, max(0.0, el / 25.0)); k = k * k * (3 - 2 * k)
    day, eve = np.array([0.50, 0.62, 0.80]), np.array([0.62, 0.42, 0.38])
    return tuple((eve * (1 - k) + day * k).tolist())


def hazify(mat, L, gain=1.0, cap=0.9):
    """Aerial perspective: mix the surface towards the horizon haze colour by 1-exp(-distance/L). Camera and
    transmission (through the window glass) rays only, so the room lighting is untouched."""
    nt = mat.node_tree
    out = nt.nodes["Material Output"]
    assert out.inputs["Surface"].links, mat.name
    src = out.inputs["Surface"].links[0].from_socket
    N_ = nt.nodes.new
    cam = N_("ShaderNodeCameraData")
    d = N_("ShaderNodeMath"); d.operation = "DIVIDE"; d.inputs[1].default_value = L
    nt.links.new(cam.outputs["View Distance"], d.inputs[0])
    ng = N_("ShaderNodeMath"); ng.operation = "MULTIPLY"; ng.inputs[1].default_value = -1.0
    nt.links.new(d.outputs[0], ng.inputs[0])
    ex = N_("ShaderNodeMath"); ex.operation = "EXPONENT"
    nt.links.new(ng.outputs[0], ex.inputs[0])
    f = N_("ShaderNodeMath"); f.operation = "SUBTRACT"; f.inputs[0].default_value = 1.0
    nt.links.new(ex.outputs[0], f.inputs[1])
    f2 = N_("ShaderNodeMath"); f2.operation = "MULTIPLY"; f2.inputs[1].default_value = cap
    nt.links.new(f.outputs[0], f2.inputs[0])
    lp = N_("ShaderNodeLightPath")
    mx = N_("ShaderNodeMath"); mx.operation = "MAXIMUM"
    nt.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0]); nt.links.new(lp.outputs["Is Transmission Ray"], mx.inputs[1])
    fz = N_("ShaderNodeMath"); fz.operation = "MULTIPLY"
    nt.links.new(f2.outputs[0], fz.inputs[0]); nt.links.new(mx.outputs[0], fz.inputs[1])
    # haze colour = the sky at the horizon in the viewing direction (same sky settings as the world), toned like camera rays
    sk = N_("ShaderNodeTexSky")
    sk.sky_type = "MULTIPLE_SCATTERING" if A["quality"] == "final" else "SINGLE_SCATTERING"
    sk.sun_disc = False
    skyaim.aim(sk, A["sun_dir"])
    sk.air_density, sk.aerosol_density, sk.ozone_density = 3.0, 0.3, 1.5
    gm = N_("ShaderNodeNewGeometry")
    vs = N_("ShaderNodeVectorMath"); vs.operation = "MULTIPLY"; vs.inputs[1].default_value = (-1.0, -1.0, 0.0)   # view dir, flattened to the horizon
    nt.links.new(gm.outputs["Incoming"], vs.inputs[0])
    vz = N_("ShaderNodeVectorMath"); vz.operation = "ADD"; vz.inputs[1].default_value = (0.0, 0.0, 0.03)
    nt.links.new(vs.outputs[0], vz.inputs[0]); nt.links.new(vz.outputs[0], sk.inputs["Vector"])
    em = N_("ShaderNodeEmission"); em.inputs["Strength"].default_value = 0.18 * gain
    nt.links.new(sk.outputs["Color"], em.inputs["Color"])
    ms = N_("ShaderNodeMixShader")
    nt.links.new(fz.outputs[0], ms.inputs[0]); nt.links.new(src, ms.inputs[1]); nt.links.new(em.outputs[0], ms.inputs[2])
    nt.links.new(ms.outputs[0], out.inputs["Surface"])


def build_terrain(room):
    N, M, UMAX, VMAX = 230, 120, 1600.0, 1000.0
    us = UMAX * (np.arange(N + 1) / N) ** 2.2 + 0.5
    ts = np.linspace(-1, 1, 2 * M + 1)
    vs = VMAX * np.sign(ts) * np.abs(ts) ** 1.8
    U, V = np.meshgrid(us, vs, indexing="ij")
    Z = terrain_h(U, V)
    x0 = -RX / 2 - WALL_T
    verts = np.stack([x0 - U, V, Z], -1).reshape(-1, 3)
    W = len(vs)
    idx = np.arange((N + 1) * W).reshape(N + 1, W)
    quad = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    me = mesh_from("Terrain", verts.tolist(), quad.tolist(), smooth=True)
    vine = in_vine(U, V) * np.clip((U - VINE_U0) / 55.0, 0.0, 1.0)   # fades in: no hard front edge
    col = np.concatenate([np.zeros(U.shape + (3,)), vine[..., None]], -1).reshape(-1, 4)   # alpha = vineyard mask
    attr = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    attr.data.foreach_set("color", col.flatten())
    o = new_obj("Terrain", me, room)
    m = bpy.data.materials.new("Terrain")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.95; b.inputs["Specular IOR Level"].default_value = 0.0
    a = nt.nodes.new("ShaderNodeAttribute"); a.attribute_name = "Col"
    N_ = nt.nodes.new
    def math_(op, a_=None, b_=None, c_=None):
        n_ = N_("ShaderNodeMath"); n_.operation = op
        for i, val in enumerate((a_, b_, c_)):
            if isinstance(val, (int, float)):
                n_.inputs[i].default_value = val
            elif val is not None:
                nt.links.new(val, n_.inputs[i])
        return n_.outputs[0]
    tc = N_("ShaderNodeTexCoord")
    # ---- dry July meadow: large golden / green patches, mid-scale clumps, fine speckle
    def noise(scale, detail=3, rough=0.55):
        n_ = N_("ShaderNodeTexNoise"); n_.inputs["Scale"].default_value = scale; n_.inputs["Detail"].default_value = detail
        n_.inputs["Roughness"].default_value = rough
        nt.links.new(tc.outputs["Object"], n_.inputs["Vector"])
        return n_.outputs["Fac"]
    patch, mid, fine = noise(0.035, 4), noise(0.5, 4), noise(7.0, 3)
    ramp = N_("ShaderNodeMix"); ramp.data_type = "RGBA"
    ramp.inputs[6].default_value = (0.07, 0.10, 0.018, 1)    # green-olive
    ramp.inputs[7].default_value = (0.24, 0.16, 0.035, 1)    # straw gold
    nt.links.new(math_("MINIMUM", math_("MAXIMUM", math_("MULTIPLY", math_("SUBTRACT", patch, 0.30), 3.0), 0.0), 1.0), ramp.inputs[0])
    for sc_, amp in ((mid, 0.3), (fine, 0.4)):
        mm = N_("ShaderNodeMix"); mm.data_type, mm.blend_type = "RGBA", "MULTIPLY"; mm.inputs[0].default_value = 1.0
        g_ = N_("ShaderNodeMapRange"); g_.inputs["To Min"].default_value = 1.0 - amp / 2; g_.inputs["To Max"].default_value = 1.0 + amp / 2
        g_.inputs["From Min"].default_value = 0.3; g_.inputs["From Max"].default_value = 0.7
        nt.links.new(sc_, g_.inputs[0])
        nt.links.new(ramp.outputs[2], mm.inputs[6]); nt.links.new(g_.outputs[0], mm.inputs[7])
        mm.inputs[7].default_value = (1, 1, 1, 1)
        gc = N_("ShaderNodeCombineColor"); 
        for ch in ("Red", "Green", "Blue"):
            nt.links.new(g_.outputs[0], gc.inputs[ch])
        nt.links.new(gc.outputs[0], mm.inputs[7])
        ramp = mm
    meadow = ramp.outputs[2]
    if A["quality"] == "final":   # real grass texture multiplied into the colours
        maps = fetch.fetch_texture("grass_ground", "final")
        mp = N_("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.5, 0.5, 0.5)
        d = img_node(nt, maps["Diffuse"])
        nt.links.new(tc.outputs["Object"], mp.inputs[0]); nt.links.new(mp.outputs[0], d.inputs[0])
        mx = N_("ShaderNodeMix"); mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"; mx.inputs[0].default_value = 0.3
        hs = N_("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = 0.1; hs.inputs["Value"].default_value = 1.1
        nt.links.new(d.outputs["Color"], hs.inputs["Color"])
        nt.links.new(meadow, mx.inputs[6]); nt.links.new(hs.outputs["Color"], mx.inputs[7])
        base_sock = mx.outputs[2]
    else:
        base_sock = meadow
    bp0 = N_("ShaderNodeBump"); bp0.inputs["Strength"].default_value = 0.35; bp0.inputs["Distance"].default_value = 0.05
    nt.links.new(fine, bp0.inputs["Height"]); nt.links.new(bp0.outputs["Normal"], b.inputs["Normal"])
    # row-aware soil shader: dark under-vine strip, grass verge, brown tilled alley centre (ROW_PITCH apart, the same
    # parallel rows as the VineRows geometry). Fades to plain colours with distance to avoid moire.
    dot = N_("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["Object"], dot.inputs[0])
    # plan coordinate across the rows: s = -u sin(a) + v cos(a), with u = x0 - X
    sc_ = math_("ADD", math_("MULTIPLY", dot.outputs["X"], ROW_D[1]), math_("ADD", math_("MULTIPLY", dot.outputs["Y"], ROW_D[0]), -ROW_D[1] * x0))
    s1 = math_("ADD", math_("MULTIPLY", sc_, 1 / ROW_PITCH), 0.5)
    dist = math_("ABSOLUTE", math_("SUBTRACT", math_("WRAP", s1, 1.0, 0.0), 0.5))   # 0 on the row line .. 0.5 mid-alley
    def band(lo, hi):
        return math_("MINIMUM", math_("MAXIMUM", math_("DIVIDE", math_("SUBTRACT", dist, lo), hi - lo), 0.0), 1.0)
    cam = N_("ShaderNodeCameraData")
    far = math_("MINIMUM", math_("MAXIMUM", math_("DIVIDE", math_("SUBTRACT", cam.outputs["View Z Depth"], 400.0), 500.0), 0.0), 1.0)
    vmask = math_("MULTIPLY", a.outputs["Alpha"], math_("SUBTRACT", 1.0, far))
    f_grass = math_("SUBTRACT", 1.0, math_("MULTIPLY", math_("SUBTRACT", 1.0, band(0.16, 0.24)), vmask))   # 0 = under-vine strip
    f_soil = math_("MULTIPLY", band(0.30, 0.36), vmask)     # grass verge -> bare brown alley
    soil_c = N_("ShaderNodeMix"); soil_c.data_type = "RGBA"
    soil_c.inputs[6].default_value = (0.26, 0.17, 0.09, 1); soil_c.inputs[7].default_value = (0.34, 0.24, 0.13, 1)
    nt.links.new(mid, soil_c.inputs[0])
    under = N_("ShaderNodeMix"); under.data_type = "RGBA"; under.inputs[6].default_value = (0.012, 0.035, 0.008, 1)
    nt.links.new(f_grass, under.inputs[0]); nt.links.new(base_sock, under.inputs[7])
    soil = N_("ShaderNodeMix"); soil.data_type = "RGBA"
    nt.links.new(f_soil, soil.inputs[0]); nt.links.new(under.outputs[2], soil.inputs[6]); nt.links.new(soil_c.outputs[2], soil.inputs[7])
    nt.links.new(soil.outputs[2], b.inputs["Base Color"])
    m.diffuse_color = (0.3, 0.3, 0.1, 1)
    o.data.materials.append(m)
    hazify(m, 4000.0)

    # ---- vine rows: thin canopy (0.26 m wide, 1.3 m tall) on a trellis, straight parallel rows running up and over the hill.
    # Geometry only where it is resolvable (u < umax); beyond, the terrain shader stripes carry the rows.
    spacing = ROW_PITCH
    step = 3.0 if A["quality"] == "draft" else 1.5
    umax = 150.0 if A["quality"] == "draft" else 260.0
    rng = np.random.default_rng(5)
    prof = [(-0.03, 0.0), (-0.03, 0.42), (-0.08, 0.55), (-0.10, 1.0), (-0.08, 1.2), (0.08, 1.2), (0.10, 1.0), (0.08, 0.55), (0.03, 0.42), (0.03, 0.0)]
    prof_shade = np.array([0.2, 0.2, 0.5, 0.8, 1.0, 1.0, 0.8, 0.5, 0.2, 0.2])
    NP = len(prof)
    allv, allf, alls = [], [], []
    nv = 0
    d_, n_ = np.array(ROW_D), np.array(ROW_N)
    for k in range(-240, 240):
        t0 = np.arange(0, 700, step)
        pts = k * spacing * n_[None, :] + t0[:, None] * d_[None, :]
        ok = in_vine(pts[:, 0], pts[:, 1]) & (pts[:, 0] < umax) & (pts[:, 1] > -200) & (pts[:, 1] < 450)
        for run in np.split(np.where(ok)[0], np.where(np.diff(np.where(ok)[0]) > 1)[0] + 1):
            if len(run) < 3:
                continue
            m_ = len(run)
            pu, pv = pts[run, 0], pts[run, 1]
            z = terrain_h(pu, pv)
            hj = np.clip(1.0 + 0.12 * np.sin(np.arange(m_) * 0.9 + rng.random() * 6) + 0.1 * rng.standard_normal(m_), 0.7, 1.2)
            wj = np.clip(1.0 + 0.2 * rng.standard_normal(m_), 0.6, 1.5)
            hj[rng.random(m_) < 0.04] = 0.45                                  # dead / missing vine
            ramp_ = np.clip((pu - VINE_U0) / 90.0, 0.04, 1.0) ** 1.5 * np.clip((row_rho(pu, pv) - 30.0) / 40.0, 0.04, 1.0)   # rows grow from the ground: no fat front row, no cut ends
            hj = hj * ramp_; wj = wj * ramp_
            vv = np.zeros((m_, NP, 3))
            for j, (lat, hh) in enumerate(prof):
                ph = hh if hh < 0.45 else 0.42 + (hh - 0.42) * hj
                lat_j = lat * (wj if abs(lat) > 0.05 else 1.0)
                vv[:, j, 0] = x0 - (pu + lat_j * n_[0])
                vv[:, j, 1] = pv + lat_j * n_[1]
                vv[:, j, 2] = z + ph
            allv.append(vv.reshape(-1, 3))
            alls.append(np.tile(prof_shade, m_) * (0.8 + 0.4 * rng.random(m_ * NP)))
            ii = np.arange(m_ - 1)[:, None] * NP + np.arange(NP - 1)[None, :]
            allf.append(np.stack([ii, ii + 1, ii + 1 + NP, ii + NP], -1).reshape(-1, 4) + nv)
            nv += m_ * NP
    assert nv > 0, "no vine rows"
    rv = np.concatenate(allv); rf = np.concatenate(allf)
    me2 = mesh_from("VineRows", rv.tolist(), rf.tolist(), smooth=True)
    shade = np.concatenate(alls)
    vc = me2.color_attributes.new("Shade", "FLOAT_COLOR", "POINT")
    vc.data.foreach_set("color", np.stack([shade, shade, shade, np.ones_like(shade)], -1).flatten())
    vo = new_obj("VineRows", me2, room)
    vm = bpy.data.materials.new("Vine"); vm.use_nodes = True
    nt2 = vm.node_tree
    bs = nt2.nodes["Principled BSDF"]; bs.inputs["Roughness"].default_value = 0.7; bs.inputs["Specular IOR Level"].default_value = 0.1
    tc2 = nt2.nodes.new("ShaderNodeTexCoord")
    nz = nt2.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 7.0; nz.inputs["Detail"].default_value = 6
    cr = nt2.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = (0.025, 0.06, 0.01, 1); cr.color_ramp.elements[1].color = (0.08, 0.15, 0.02, 1)
    nt2.links.new(tc2.outputs["Object"], nz.inputs["Vector"]); nt2.links.new(nz.outputs["Fac"], cr.inputs[0])
    sh = nt2.nodes.new("ShaderNodeAttribute"); sh.attribute_name = "Shade"
    mxs = nt2.nodes.new("ShaderNodeMix"); mxs.data_type, mxs.blend_type = "RGBA", "MULTIPLY"; mxs.inputs[0].default_value = 1.0
    nt2.links.new(cr.outputs["Color"], mxs.inputs[6]); nt2.links.new(sh.outputs["Color"], mxs.inputs[7])
    nt2.links.new(mxs.outputs[2], bs.inputs["Base Color"])
    vm.diffuse_color = (0.1, 0.25, 0.04, 1)
    vo.data.materials.append(vm)
    hazify(vm, 4000.0)
    return o


# ---- Cedar of Lebanon: short thick trunk, a few huge ascending limbs, each carrying flat layered plates of needle cards
def _tube(path, r0, r1, seg=8):
    """Tapered tube along a polyline (n,3) -> (verts, quads)."""
    path = np.asarray(path, float); n = len(path)
    tan = np.gradient(path, axis=0); tan /= np.linalg.norm(tan, axis=1, keepdims=True)
    ref = np.where(np.abs(tan[:, 2:3]) < 0.9, np.array([[0, 0, 1.0]]), np.array([[1.0, 0, 0]]))
    s = np.cross(tan, ref); s /= np.linalg.norm(s, axis=1, keepdims=True)
    t = np.cross(tan, s)
    ang = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    rad = np.linspace(r0, r1, n)[:, None, None]
    ring = path[:, None, :] + rad * (np.cos(ang)[None, :, None] * s[:, None, :] + np.sin(ang)[None, :, None] * t[:, None, :])
    ii = np.arange(n - 1)[:, None] * seg + np.arange(seg)[None, :]
    jj = np.arange(n - 1)[:, None] * seg + (np.arange(seg)[None, :] + 1) % seg
    q = np.stack([ii, jj, jj + seg, ii + seg], -1).reshape(-1, 4)
    return ring.reshape(-1, 3), q


def cedar(room, u, v, height=26.0):
    """Cedar of Lebanon on the crest: bark (trunk + limbs) and ~40 flat foliage plates of instanced-style needle cards
    (diamond quads, dark blue-green), irregular and layered with gaps between the tiers."""
    rng = np.random.default_rng(11)
    z0 = float(terrain_h(u, v, dip=False)) - 0.3
    x = -RX / 2 - WALL_T - u
    e = new_obj("Cedar", None, room, (x, v, z0))
    H = height
    # trunk: short, very thick, slightly leaning; flared base
    tz = np.linspace(0, 0.30 * H, 14)
    trunk = np.stack([0.5 * np.sin(tz / 5.0), 0.3 * np.cos(tz / 4.0) - 0.3, tz], -1)
    tv, tq = _tube(trunk, 1.5, 0.85, 12)
    BV, BF = [tv], [tq]; nb = len(tv)
    plates = []   # (centre, radius, thickness, tilt_dir)
    nl = 7
    az0 = rng.uniform(0, 2 * np.pi)
    azs = az0 + np.cumsum(rng.uniform(0.6, 1.1, nl))
    for i in range(nl):
        zb = trunk[-1, 2] * rng.uniform(0.55, 1.0) if i else trunk[-1, 2]
        zb = 0.10 * H + i * 0.035 * H + rng.uniform(0, 0.02 * H)
        base = trunk[np.argmin(np.abs(tz - zb))]
        ln = (0.95 - 0.07 * i) * H * rng.uniform(0.85, 1.1)             # lower limbs are longest
        a = azs[i]; d = np.array([np.cos(a), np.sin(a)])
        t = np.linspace(0, 1, 12)
        rise = np.minimum(t * 3.0, 1.0) * 0.18 * ln * (1 - 0.3 * t)      # ascends, then runs nearly horizontal
        pts = np.stack([base[0] + d[0] * t * ln * 0.9 + 0.8 * np.sin(t * 5 + i) * d[1],
                        base[1] + d[1] * t * ln * 0.9 - 0.8 * np.sin(t * 5 + i) * d[0],
                        base[2] + t * 0.25 * H * (0.5 + 0.4 * (i % 3)) * 0.35 + rise], -1)
        lv, lq = _tube(pts, 0.55 - 0.03 * i, 0.07, 6)
        BV.append(lv); BF.append(lq + nb); nb += len(lv)
        for tt in (0.35, 0.55, 0.75, 0.95):                              # plates riding on the limb
            c = pts[int(tt * 11)] + np.array([0, 0, rng.uniform(0.4, 1.2)])
            plates.append((c, (0.34 * H) * (1.15 - 0.55 * tt) * rng.uniform(0.8, 1.15), 0.7 + 0.5 * rng.random(), d))
    # leader with upper, smaller tiers
    lead = np.stack([trunk[-1, 0] + 0.5 * np.sin(np.linspace(0, 3, 10)), trunk[-1, 1] + 0.3 * np.cos(np.linspace(0, 3, 10)),
                     np.linspace(trunk[-1, 2], 0.82 * H, 10)], -1)
    lv, lq = _tube(lead, 0.65, 0.06, 6)
    BV.append(lv); BF.append(lq + nb); nb += len(lv)
    for zf, rf_ in ((0.40, 0.27), (0.50, 0.23), (0.60, 0.18), (0.70, 0.13), (0.79, 0.085), (0.86, 0.05)):
        c = lead[min(9, int((zf - 0.3) / 0.52 * 9))] + np.array([rng.uniform(-1, 1), rng.uniform(-1, 1), 0.0])
        plates.append((np.array([c[0], c[1], zf * H]), rf_ * H, 0.9, np.array([1.0, 0.0])))
    me_b = mesh_from("CedarBark", np.concatenate(BV).tolist(), np.concatenate(BF).tolist(), smooth=True)
    ob = new_obj("CedarBark", me_b, e)
    mt = plain("CedarTrunk", (0.06, 0.045, 0.035), 0.9)
    ob.data.materials.append(mt)
    hazify(mt, 4000.0)
    # needle cards
    V, F, C = [], [], []
    nv = 0
    for (c, R, th_, d) in plates:
        n = int((R ** 2) * (6.0 if A["quality"] == "draft" else 22.0))
        ang = rng.uniform(0, 2 * np.pi, n)
        edge = 0.78 + 0.22 * np.sin(3 * ang + rng.uniform(0, 6)) * np.sin(5 * ang + rng.uniform(0, 6))   # irregular outline
        r = R * edge * np.sqrt(rng.random(n))
        cx = c[0] + r * np.cos(ang) * 1.15; cy = c[1] + r * np.sin(ang)
        rr = r / R
        cz = c[2] + th_ * 0.5 * rng.standard_normal(n) * (1 - 0.4 * rr) + 0.9 * rr ** 2 * (np.cos(ang) * d[0] + np.sin(ang) * d[1])  # dish: edge up
        yaw = ang + rng.normal(0, 0.7, n)
        pit = rng.normal(0.12, 0.3, n)
        L_, Wd = rng.uniform(0.9, 1.5, n), rng.uniform(0.35, 0.6, n)
        ax = np.stack([np.cos(yaw) * np.cos(pit), np.sin(yaw) * np.cos(pit), np.sin(pit)], -1)         # card long axis
        sd = np.stack([-np.sin(yaw), np.cos(yaw), np.zeros(n)], -1)                                     # card short axis
        P = np.stack([cx, cy, cz], -1)
        quad = np.stack([P - ax * L_[:, None] * 0.5, P + sd * Wd[:, None] * 0.5, P + ax * L_[:, None] * 0.5, P - sd * Wd[:, None] * 0.5], 1)   # diamond
        V.append(quad.reshape(-1, 3)); F.append(np.arange(n * 4).reshape(n, 4) + nv); nv += n * 4
        C.append(np.repeat(np.clip((0.75 + 0.5 * rng.random(n)) * (0.8 + 0.4 * (cz - c[2] + 1) / 3), 0.4, 1.4), 4))
        # dark core: a thin irregular lens under the cards, so the plate reads as a solid layer with a ragged edge
        na, nr = 40, 5
        aa = np.linspace(0, 2 * np.pi, na, endpoint=False)
        ed = 0.72 + 0.2 * np.sin(3 * aa + rng.uniform(0, 6)) * np.sin(5 * aa + rng.uniform(0, 6))
        rg = np.linspace(0.0, 1.0, nr)[:, None] * ed[None, :] * R
        cxy = np.stack([c[0] + rg * np.cos(aa) * 1.15, c[1] + rg * np.sin(aa)], -1)
        czz = c[2] + th_ * 0.45 * (1 - (rg / (0.95 * R)) ** 2) - 0.25 + 0.9 * (rg / R) ** 2 * (np.cos(aa) * d[0] + np.sin(aa) * d[1])
        V.append(np.concatenate([cxy, czz[..., None]], -1).reshape(-1, 3))
        ii = np.arange(nr - 1)[:, None] * na + np.arange(na)[None, :]; jj = np.arange(nr - 1)[:, None] * na + (np.arange(na)[None, :] + 1) % na
        F.append(np.stack([ii, jj, jj + na, ii + na], -1).reshape(-1, 4) + nv); nv += nr * na
        C.append(np.full(nr * na, 0.55))
    me_f = mesh_from("CedarFoliage", np.concatenate(V).tolist(), np.concatenate(F).tolist(), smooth=False)
    cs = np.concatenate(C)
    vc = me_f.color_attributes.new("Shade", "FLOAT_COLOR", "POINT")
    vc.data.foreach_set("color", np.stack([cs, cs, cs, np.ones_like(cs)], -1).flatten())
    of = new_obj("CedarFoliage", me_f, e)
    ml = bpy.data.materials.new("CedarFoliage"); ml.use_nodes = True
    nt = ml.node_tree; bsd = nt.nodes["Principled BSDF"]
    bsd.inputs["Roughness"].default_value = 0.9; bsd.inputs["Specular IOR Level"].default_value = 0.02
    at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = "Shade"
    mx = nt.nodes.new("ShaderNodeMix"); mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"; mx.inputs[0].default_value = 1.0
    mx.inputs[6].default_value = (0.010, 0.040, 0.058, 1)       # dark blue-green
    nt.links.new(at.outputs["Color"], mx.inputs[7]); nt.links.new(mx.outputs[2], bsd.inputs["Base Color"])
    bsd.inputs["Subsurface Weight"].default_value = 0.0
    ml.diffuse_color = (0.02, 0.06, 0.06, 1)
    of.data.materials.append(ml)
    hazify(ml, 4000.0)
    print(f"cedar: {nv // 4} needle cards on {len(plates)} plates, crest u={u:.0f} v={v:.1f}")
    return e


def _proto(asset, names, quality="draft"):
    """Append the named objects of a Poly Haven tree blend as hidden prototypes; returns (objs, zmin, height)."""
    blend = fetch.fetch_model(asset, quality)
    with bpy.data.libraries.load(blend) as (src, dst):
        assert all(n in src.objects for n in names), (asset, names)
        dst.objects = list(names)
    objs = dst.objects
    for o in objs:
        bpy.context.scene.collection.objects.link(o)
        if o.modifiers:   # bake (Weighted Normal on the trunks) into the shared mesh: a modifier on every copy defeats instancing
            dg = bpy.context.evaluated_depsgraph_get()
            o.data = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg); o.modifiers.clear()
        o.hide_render = True; o.hide_viewport = True
        o.name = "TreeProto_" + o.name
        for ms in o.material_slots:
            hazify(ms.material, 4000.0)
    bb0, bb1 = world_bbox(objs)
    return objs, bb0.z, bb1.z - bb0.z, (bb1.x - bb0.x + bb1.y - bb0.y) / 2


def scatter_trees(room):
    """Real Poly Haven trees, small and distant: hedgerow lines and copses on the hills and along the vineyard edges."""
    q = "draft"   # 1k textures: the trees are a few pixels across
    protos = {
        "broad": _proto("tree_small_02", ["tree_small_02_LOD1", "tree_small_02_trunk"], q),
        "oak": _proto("jacaranda_tree", ["jacaranda_tree_LOD1", "jacaranda_tree_trunk_LOD1"], q),
        "pine": _proto("pine_tree_01", ["pine_tree_01_a_LOD2"], q),
        "pine2": _proto("pine_tree_01", ["pine_tree_01_b_LOD2"], q),
    }
    rng = np.random.default_rng(21)
    x0 = -RX / 2 - WALL_T
    spots = []   # (u, v, height, kind)
    def line(p0, p1, n, h, kinds, jit=6.0):
        for t in np.linspace(0, 1, n):
            u, v = p0[0] + (p1[0] - p0[0]) * t + rng.uniform(-jit, jit), p0[1] + (p1[1] - p0[1]) * t + rng.uniform(-jit, jit)
            spots.append((u, v, rng.uniform(*h), kinds[rng.integers(len(kinds))]))
    line((230, 60), (330, 250), 9, (8, 13), ["broad", "broad", "oak"])           # hedgerow behind the vineyard, right
    line((240, -40), (300, -230), 7, (8, 13), ["broad", "oak", "broad"])         # and left
    line((420, 120), (520, 330), 8, (10, 15), ["oak", "broad", "pine"], 10.0)
    line((600, 40), (700, -120), 7, (11, 16), ["broad", "oak"], 12.0)
    line((520, 300), (680, 720), 10, (11, 16), ["broad", "oak", "pine"], 14.0)         # skyline hedgerow, right
    for (cu, cv) in ((190, 205), (205, 150), (340, 20), (170, -10)):              # little copses / single trees
        for _ in range(4):
            spots.append((cu + rng.uniform(-14, 14), cv + rng.uniform(-14, 14), rng.uniform(6, 11), ["broad", "oak"][rng.integers(2)]))
    for _ in range(4):                                                            # a few umbrella-ish pines
        spots.append((rng.uniform(250, 480), rng.uniform(-60, 280), rng.uniform(13, 18), ["pine", "pine2"][rng.integers(2)]))
    n = 0
    for (u, v, h, kind) in spots:
        if row_rho(u, v) < 45 or u < 110:       # keep the crest (cedar) and meadow clear
            continue
        objs, zmin, hh, wd = protos[kind]
        s = h / hh
        z = float(terrain_h(u, v))
        e = new_obj(f"Tree_{n}", None, room, (x0 - u, v, z - zmin * s), (0, 0, rng.uniform(0, 6.28)))
        sx = s * rng.uniform(0.85, 1.2)
        e.scale = (sx, sx, s)
        for o in objs:
            c = o.copy(); c.name = f"Tree_{n}_{o.name}"
            c.hide_render = False; c.hide_viewport = False
            bpy.context.scene.collection.objects.link(c)
            c.parent = e
        n += 1
    assert n > 20, n
    print(f"trees: {n} placed")


def _backdrop(name, R, th0, th1, elev_deg, col, haze_frac, el, base=-300.0, strength=0.4, nth=500, snow_from=None, str_ab=None):
    """Distant ridge curtain at distance R (bearing th0..th1 deg from the window normal) whose skyline is elev_deg(th)
    above the horizon. Emission-only so it reads as a hazy backdrop; colour already mixed towards the haze."""
    th = np.radians(np.linspace(th0, th1, nth))
    top = R * np.tan(np.radians(elev_deg(np.degrees(th)))) - 0.0
    x0 = -RX / 2 - WALL_T
    V = [np.stack([x0 - R * np.cos(th), R * np.sin(th), top], -1), np.stack([x0 - R * np.cos(th), R * np.sin(th), np.full(nth, base)], -1)]
    q = np.stack([np.arange(nth - 1), np.arange(1, nth), nth + np.arange(1, nth), nth + np.arange(nth - 1)], -1)
    me = mesh_from(name, np.concatenate(V).tolist(), q.tolist(), smooth=True)
    hz = np.array(haze_color(el))
    e_top = elev_deg(np.degrees(th))
    sn = np.zeros(nth) if snow_from is None else np.clip((e_top - snow_from) / 1.2, 0, 1)
    top_c = np.array(col)[None] * (1 - sn[:, None]) + np.array([0.80, 0.85, 0.95])[None] * sn[:, None]
    cv = np.concatenate([top_c, np.tile(np.array(col)[None], (nth, 1))])
    cv = cv * (1 - haze_frac) + hz[None] * haze_frac
    me.color_attributes.new("Col", "FLOAT_COLOR", "POINT").data.foreach_set("color", np.concatenate([cv, np.ones((len(cv), 1))], -1).flatten())
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt_ = m.node_tree; b = nt_.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0, 0, 0, 1); b.inputs["Roughness"].default_value = 1.0
    at_ = nt_.nodes.new("ShaderNodeAttribute"); at_.attribute_name = "Col"
    nt_.links.new(at_.outputs["Color"], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = strength
    o = new_obj(name, me, room_obj()); o.data.materials.append(m)
    o.visible_shadow = False
    o["haze_frac"] = haze_frac; o["haze_el0"] = el; o["str_ab"] = str_ab or (strength, 0.0)   # gpurender/timeofday.py re-tints and re-lights these per frame
    return o


def room_obj():
    return bpy.data.objects["Room"]


def alps(room, el):
    """Hazy blue range: layered Langhe ridges 2.5-4.6 km out at 1-3 deg elevation (lowest in the notch where the sun
    sets, bearing ~300 deg), and the Alps 45 km away (Monviso left, Monte Rosa right; peaks 3-5 deg) low on the horizon."""
    rng = np.random.default_rng(3)
    notch = lambda t: np.exp(-(((t - (300.0 - WALL_AZ)) / 9.0) ** 2))          # 1 at the sunset bearing
    kk = min(1.0, max(0.0, el / 25.0))
    for i, (R, base_e, amp, ph, col, hz) in enumerate([(4600, 2.1, 0.9, 1.3, (0.20, 0.26, 0.20), 0.45),
                                                     (3600, 1.7, 0.8, 0.2, (0.20, 0.27, 0.15), 0.32),
                                                     (2600, 1.35, 0.7, 2.4, (0.19, 0.26, 0.12), 0.20)]):
        f = lambda t, R=R, base_e=base_e, amp=amp, ph=ph: np.maximum(0.15, base_e + amp * np.sin(t / 5.5 + ph) * np.sin(t / 2.3 + 2 * ph)
                                                              + 0.5 * np.sin(t / 11 + ph) - 1.0 * notch(t) * (base_e - 0.4) / base_e)
        _backdrop(f"Alps_Hills{i}", R, -20, 90, f, col, hz, el, strength=0.35 + 0.35 * kk, str_ab=(0.35, 0.35))
    # Alps: elevation profile from peaks (Gaussians in bearing), kept below 1 deg in the sunset notch
    def alp(t):
        e = 2.7 + 0.4 * np.sin(t / 3.1) * np.sin(t / 1.3 + 1) + 0.22 * np.abs(np.sin(t * 1.7 + 1)) + 0.12 * np.abs(np.sin(t * 4.3)) + 0.06 * np.abs(np.sin(t * 11.3 + 2))
        for (c, h, w) in ((-14, 3.0, 3.5), (6, 1.2, 4.0), (21, 3.0, 3.0), (31, 4.4, 3.4), (40, 5.2, 4.0), (49, 4.4, 3.4), (57, 3.2, 4.0), (70, 2.2, 5.0)):
            e = e + h * np.exp(-(((t - c) / w) ** 2)) ** 0.8
        return np.maximum(e - 1.3 * notch(t) * np.clip(e, 0, 1.6), 0.2)
    R = 45000.0
    _backdrop("Alps_Range", R, -25, 90, alp, (0.10, 0.17, 0.38), 0.12, el, base=-500.0, strength=0.30 + 0.25 * kk, nth=1400, snow_from=5.2, str_ab=(0.30, 0.25))


def build_clouds(preset):
    """5 seeded presets of 2-4 clouds; drift is a formula of time (0.35 deg azimuth per hour)."""
    from lookdev.clouds import add_clouds   # seeded real-scale cumulus + cirrus; the code below is the old presets
    return add_clouds(bpy.context.scene, "draft" if A["quality"] == "draft" else "volume", seed=preset, sun_az=sun_at(A["time"])[1], sun_el=sun_at(A["time"])[0])
    import bmesh
    rnd = random.Random(1000 + preset)
    n = rnd.randint(2, 4)
    t = int(A["time"][:2]) + int(A["time"][3:]) / 60.0
    drift = (t - 13.5) * 0.35
    if A["quality"] == "draft":
        mat = plain("Cloud", (1, 1, 1), 1.0, emit=0.5)
    else:
        mat = bpy.data.materials.new("CloudVol"); mat.use_nodes = True
        nt = mat.node_tree
        for nd in list(nt.nodes):
            if nd.type != "OUTPUT_MATERIAL":
                nt.nodes.remove(nd)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        noise = nt.nodes.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 1.6; noise.inputs["Detail"].default_value = 8; noise.inputs["Roughness"].default_value = 0.65
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
        vl = nt.nodes.new("ShaderNodeVectorMath"); vl.operation = "LENGTH"
        nt.links.new(tc.outputs["Object"], vl.inputs[0])
        fall = nt.nodes.new("ShaderNodeMapRange"); fall.inputs["From Min"].default_value = 0.35; fall.inputs["From Max"].default_value = 1.0
        fall.inputs["To Min"].default_value = 1.0; fall.inputs["To Max"].default_value = 0.0
        nt.links.new(vl.outputs["Value"], fall.inputs[0])
        mu = nt.nodes.new("ShaderNodeMath"); mu.operation = "MULTIPLY"
        nt.links.new(noise.outputs["Fac"], mu.inputs[0]); nt.links.new(fall.outputs[0], mu.inputs[1])
        mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 0.22; mr.inputs["From Max"].default_value = 0.5
        nt.links.new(mu.outputs[0], mr.inputs[0])
        em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (1.0, 0.97, 0.92, 1); em.inputs["Strength"].default_value = 0.9
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mxs = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(mr.outputs[0], mxs.inputs[0]); nt.links.new(tr.outputs[0], mxs.inputs[1]); nt.links.new(em.outputs[0], mxs.inputs[2])
        nt.links.new(mxs.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    for i in range(n):
        az = rnd.uniform(235, 285) + drift
        el = rnd.uniform(9, 20)
        dist = rnd.uniform(3500, 5000)
        size = rnd.uniform(350, 750)
        grp = new_obj(f"Cloud_{i}", None, None, tuple(sun_vec(el, az) * dist))
        if A["quality"] == "draft":
            for k in range(rnd.randint(7, 12)):
                bm = bmesh.new()
                bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
                me = bpy.data.meshes.new("blob"); bm.to_mesh(me); bm.free()
                for p in me.polygons:
                    p.use_smooth = True
                s = size * rnd.uniform(0.18, 0.35)
                o = new_obj("blob", me, grp, (rnd.uniform(-0.5, 0.5) * size, rnd.uniform(-0.3, 0.3) * size, rnd.uniform(-0.04, 0.12) * size))
                o.scale = (s, s * 0.8, s * 0.55)
                o.data.materials.append(mat)
                o.visible_shadow = False
        else:
            # camera-only soft billboard (no volume: scene volumes caused a stray diagonal streak in the window)
            me = mesh_from("cloudcard", [(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [(0, 1, 2, 3)])
            o = new_obj("cloudcard", me, grp)
            o.scale = (size * 1.6, size * 0.9, 1.0)
            o.rotation_euler = (0, 0, 0)
            o.data.materials.append(mat)
            o.visible_diffuse = o.visible_glossy = o.visible_shadow = False
            grp.rotation_euler = (math.radians(90) - math.radians(el), 0, 0) if False else (0, 0, 0)
            # face the origin: look along -dir
            dirv = grp.location.normalized()
            grp.rotation_euler = dirv.to_track_quat("Z", "Y").to_euler()
            continue
        grp.rotation_euler = (0, 0, math.radians(rnd.uniform(0, 360)))


# ----------------------------------------------------------------------------- sky / sun / camera
def build_sky(el, az):
    sc = bpy.context.scene
    w = bpy.data.worlds.new("World"); w.use_nodes = True
    sc.world = w
    nt = w.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_WORLD":
            nt.nodes.remove(n)
    sk = nt.nodes.new("ShaderNodeTexSky")
    sk.sky_type = "MULTIPLE_SCATTERING" if A["quality"] == "final" else "SINGLE_SCATTERING"
    sk.sun_disc = False                       # direct light comes from the Sun lamp
    skyaim.aim(sk, sun_vec(max(el, -3), az))
    sk.air_density, sk.aerosol_density, sk.ozone_density = 3.0, 0.3, 1.5
    bg = nt.nodes.new("ShaderNodeBackground")
    # deepen the blue with elevation (clear Italian summer sky), keep a pale haze at the horizon
    tcw = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mrw = nt.nodes.new("ShaderNodeMapRange"); mrw.inputs["From Min"].default_value = 0.02; mrw.inputs["From Max"].default_value = 0.45
    mrw.inputs["To Min"].default_value = 0.0; mrw.inputs["To Max"].default_value = 0.85
    mxw = nt.nodes.new("ShaderNodeMix"); mxw.data_type = "RGBA"; mxw.blend_type = "MULTIPLY"
    mxw.inputs[7].default_value = (0.06, 0.28, 1.0, 1.0)
    nt.links.new(tcw.outputs["Object"], sep.inputs[0]); nt.links.new(sep.outputs["Z"], mrw.inputs[0])
    nt.links.new(mrw.outputs[0], mxw.inputs[0]); nt.links.new(sk.outputs[0], mxw.inputs[6])
    # the sky is far brighter than the exposed interior and clips to white: tone it down for camera rays only
    lp = nt.nodes.new("ShaderNodeLightPath")
    mxc = nt.nodes.new("ShaderNodeMix"); mxc.data_type, mxc.blend_type = "RGBA", "MULTIPLY"
    mxc.inputs[7].default_value = (0.18, 0.18, 0.18, 1.0)
    mxm = nt.nodes.new("ShaderNodeMath"); mxm.operation = "MAXIMUM"   # rays seen through the window glass count as camera rays
    nt.links.new(lp.outputs["Is Camera Ray"], mxm.inputs[0]); nt.links.new(lp.outputs["Is Transmission Ray"], mxm.inputs[1])
    nt.links.new(mxm.outputs[0], mxc.inputs[0]); nt.links.new(mxw.outputs[2], mxc.inputs[6])
    nt.links.new(mxc.outputs[2], bg.inputs[0])
    nt.links.new(bg.outputs[0], nt.nodes["World Output"].inputs[0])
    ld = bpy.data.lights.new("Sun", "SUN")
    ld.angle = math.radians(0.53)
    ld.energy = 6.0 * max(0.0, math.sin(math.radians(el))) ** 0.6 if el > 0 else 0.0
    k = min(1, max(0, el / 25.0)); k = k * k * (3 - 2 * k)
    ld.color = (1.0, 0.55 + 0.42 * k, 0.30 + 0.58 * k)
    # portal area light filling the window opening: sky light into the room (needs the sky world)
    pl = bpy.data.lights.new("WindowPortal", "AREA")
    pl.shape = "RECTANGLE"; pl.size, pl.size_y = (WIN_Y1 - WIN_Y0 - 0.27, 1.40) if HEADON2 else (WIN_Y1 - WIN_Y0, WIN_TOP - SILL)
    pl.energy = 0.0
    pl.cycles.is_portal = True
    po = new_obj("WindowPortal", pl, bpy.data.objects.get("Room"), (-RX / 2 - WALL_T - 0.02, (WIN_Y0 + WIN_Y1) / 2, (SILL + WIN_TOP) / 2), (0, -math.pi / 2, 0))
    p2 = bpy.data.lights.new("WindowPortal2", "AREA")
    p2.shape = "RECTANGLE"; p2.size, p2.size_y = (WIN2_X1 - WIN2_X0 - 0.14, WIN2_TOP - 0.10 - SILL) if HEADON2 else (WIN2_X1 - WIN2_X0, WIN2_TOP - SILL)
    p2.energy = 0.0
    p2.cycles.is_portal = True
    new_obj("WindowPortal2", p2, bpy.data.objects.get("Room"), ((WIN2_X0 + WIN2_X1) / 2, -RY / 2 - WALL_T - 0.02, (SILL + WIN2_TOP) / 2), (math.pi / 2, 0, 0))
    if el > -1:   # visible solar disc for camera rays only (the Sun lamp itself is not drawn); hides behind the hills
        bpy.ops.mesh.primitive_uv_sphere_add(radius=5000 * math.radians(0.53) / 2 * 1.6, location=tuple(sun_vec(el, az) * 5000), segments=16, ring_count=8)
        dsc = bpy.context.active_object; dsc.name = "SunDisc"
        dm = bpy.data.materials.new("SunDisc"); dm.use_nodes = True
        e = dm.node_tree.nodes["Principled BSDF"]
        for k_, v_ in (("Base Color", (0, 0, 0, 1)), ("Emission Color", (1.0, 0.8, 0.55, 1)), ("Emission Strength", 40.0)):
            e.inputs[k_].default_value = v_
        dsc.data.materials.append(dm)
        dsc.visible_diffuse = dsc.visible_glossy = dsc.visible_shadow = False
        assert dsc.visible_camera
    so = new_obj("Sun", ld)
    sv = sun_vec(el, az)
    so.rotation_euler = sv.to_track_quat("Z", "Y").to_euler()
    bpy.context.view_layer.update()
    assert (so.matrix_world.to_3x3() @ Vector((0, 0, -1)) + sv).length < 1e-4, "sun direction wrong"
    print(f"sun el={el:.1f} az={az:.1f}; light travels / shadows fall towards azimuth {(math.degrees(math.atan2(-sv.x, -sv.y)) + 360) % 360:.0f}")


def vol_mat(name, density, aniso, color):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree
    for n_ in list(nt.nodes):
        if n_.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n_)
    v = nt.nodes.new("ShaderNodeVolumePrincipled")
    v.inputs["Density"].default_value = density; v.inputs["Anisotropy"].default_value = aniso
    v.inputs["Color"].default_value = (*color, 1)
    nt.links.new(v.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    return m


def cube_obj(name, parent, loc, size, mat):
    import bmesh
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = new_obj(name, me, parent, loc); o.scale = size
    o.data.materials.append(mat)
    return o


def build_atmos(room, el):
    """--atmos (final only): room-only volume for sunbeams, dust motes (geometry nodes), exterior distance haze."""
    sc = bpy.context.scene
    hx, hy = RX / 2, RY / 2
    # 1) room volume, slightly inset from the walls (homogeneous: analytic, cheap)
    cube_obj("AtmosRoom", room, (0, 0, H / 2), (RX - 0.04, RY - 0.04, H - 0.04), vol_mat("AtmosRoom", 0.008, 0.65, (1.0, 0.95, 0.85)))
    sc.cycles.volume_bounces = 1
    sc.cycles.volume_max_steps = 256
    # 2) dust motes: Points -> random offsets inside the room -> tiny icospheres with random scale
    me = bpy.data.meshes.new("Motes"); me.from_pydata([(0, 0, 0)], [], [])
    mo = new_obj("Motes", me, room)
    ng = bpy.data.node_groups.new("MoteScatter", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N_ = ng.nodes.new
    gi, go = N_("NodeGroupInput"), N_("NodeGroupOutput")
    pts = N_("GeometryNodePoints"); pts.inputs["Count"].default_value = 450
    rv = N_("FunctionNodeRandomValue"); rv.data_type = "FLOAT_VECTOR"
    rv.inputs[0].default_value = (-hx + 0.15, -hy + 0.15, 0.15); rv.inputs[1].default_value = (hx - 0.15, hy - 0.15, H - 0.15)
    rv.inputs["Seed"].default_value = 17
    sp = N_("GeometryNodeSetPosition")
    ico = N_("GeometryNodeMeshIcoSphere"); ico.inputs["Radius"].default_value = 0.0025; ico.inputs["Subdivisions"].default_value = 1
    rs = N_("FunctionNodeRandomValue"); rs.data_type = "FLOAT"
    rs.inputs[0].default_value = 0.5; rs.inputs[1].default_value = 1.7; rs.inputs["Seed"].default_value = 5
    ins = N_("GeometryNodeInstanceOnPoints")
    sm = N_("GeometryNodeSetMaterial")
    mm = bpy.data.materials.new("Mote"); mm.use_nodes = True
    mb = mm.node_tree.nodes["Principled BSDF"]
    mb.inputs["Base Color"].default_value = (0.22, 0.2, 0.17, 1); mb.inputs["Roughness"].default_value = 0.8
    mb.inputs["Emission Color"].default_value = (1.0, 0.9, 0.7, 1); mb.inputs["Emission Strength"].default_value = 0.0
    sm.inputs["Material"].default_value = mm
    L = ng.links.new
    L(pts.outputs[0], sp.inputs["Geometry"]); L(next(o_ for o_ in rv.outputs if o_.enabled), sp.inputs["Offset"])
    L(sp.outputs[0], ins.inputs["Points"]); L(ico.outputs[0], ins.inputs["Instance"]); L(next(o_ for o_ in rs.outputs if o_.enabled), ins.inputs["Scale"])
    L(ins.outputs[0], sm.inputs["Geometry"]); L(sm.outputs[0], go.inputs[0])
    mod = mo.modifiers.new("Motes", "NODES"); mod.node_group = ng
    mo.visible_shadow = False
    # 3) exterior distance haze: one big homogeneous volume starting at the outside of the window wall (never in the room)
    x0 = -hx - WALL_T
    L_ = 60000.0
    cube_obj("AtmosHaze", room, (x0 - L_ / 2, 0, 2000.0), (L_, 60000.0, 6000.0 + 600.0), vol_mat("AtmosHaze", A["haze"], 0.35, (0.5, 0.62, 0.85)))


def build_compositor(src=None, grain=True):
    """Subtle window glare (fog glow on the HDR highlights), a gentle vignette and a very light film grain.
    src: optional image socket factory `src(ng) -> socket` replacing the Render Layers input (gpurender/composite.py feeds the
    plate + interior composite through the identical chain)."""
    sc = bpy.context.scene
    ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
    sc.compositing_node_group = ng
    sc.render.compositor_device = "CPU"   # no GPU/EGL context here
    sc.render.use_compositing = True
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    N_ = ng.nodes.new
    rl_img = src(ng) if src else N_("CompositorNodeRLayers").outputs["Image"]
    gl = N_("CompositorNodeGlare")
    gl.inputs["Type"].default_value = "Fog Glow"
    gl.inputs["Threshold"].default_value = 1.6
    gl.inputs["Strength"].default_value = 0.22
    gl.inputs["Size"].default_value = 0.6
    def packed(name, arr):
        im_ = bpy.data.images.new(name, arr.shape[1], arr.shape[0], alpha=False, float_buffer=True)
        im_.colorspace_settings.name = "Non-Color"
        im_.pixels.foreach_set(np.repeat(arr.astype(np.float32)[..., None], 4, -1).flatten())
        im_.pack()
        n_ = N_("CompositorNodeImage"); n_.image = im_
        sl_ = N_("CompositorNodeScale")
        sl_.inputs["Type"].default_value = "Render Size"; sl_.inputs["Frame Type"].default_value = "Stretch"
        ng.links.new(n_.outputs["Image"], sl_.inputs["Image"])
        return sl_.outputs[0]
    w_, h_ = 1280, 800
    yy, xx = np.mgrid[0:h_, 0:w_]
    r2 = ((xx / w_ - 0.5) / 0.5) ** 2 * 0.8 + ((yy / h_ - 0.5) / 0.5) ** 2 * 0.8   # 0 centre .. 1.6 corners
    vig = 1.0 - 0.22 * np.clip((r2 - 0.35) / 1.25, 0, 1) ** 1.5
    grain_img = np.clip(np.random.default_rng(1).normal(0.5, 0.25, (h_, w_)), 0, 1)
    gm = N_("ShaderNodeMath"); gm.operation = "MULTIPLY_ADD"; gm.inputs[1].default_value = 0.05; gm.inputs[2].default_value = 0.975   # x1 +-2.5 %
    L = ng.links.new
    L(packed("FilmGrain", grain_img), gm.inputs[0])
    vg = N_("ShaderNodeMix"); vg.data_type, vg.blend_type = "RGBA", "MULTIPLY"; vg.inputs[0].default_value = 1.0
    gr = N_("ShaderNodeMix"); gr.data_type, gr.blend_type = "RGBA", "MULTIPLY"; gr.inputs[0].default_value = 1.0
    go = N_("NodeGroupOutput")
    L(rl_img, gl.inputs["Image"])
    L(gl.outputs["Image"], vg.inputs[6]); L(packed("Vignette", vig), vg.inputs[7])
    L(vg.outputs[2], gr.inputs[6]); L(gm.outputs[0], gr.inputs[7])
    L(gr.outputs[2] if grain else vg.outputs[2], go.inputs[0])   # grain=False: the movie player adds grain + dither after decode (HEVC would smear a baked grain)


def camera_targets():
    """Room-space corner points that must be fully in frame (clock, window, cork board with sheets) and points that must stay out
    (the south window), all derived from the room constants."""
    hx, hy = RX / 2, RY / 2
    def bx(x0, x1, y0, y1, z0, z1):
        return np.array([(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)])
    clock = bx(-hx + PAN + 0.015, -hx + PAN + 0.015 + 0.28, CLOCK_Y - 0.30, CLOCK_Y + 0.30, 0.0, 2.10)
    dcx = -hx + PAN + 0.02 + 0.70        # desk and board centre along x
    board = bx(dcx - 0.55, dcx + 0.55, hy - PAN - 0.03, hy - PAN, 1.60 - 0.22, 1.60 + 0.22)   # the 2 note sheets (the frame may crop)
    win = bx(-hx - 0.1, -hx, WIN_Y0, WIN_Y1, SILL, WIN_TOP)
    w2 = np.array([(x, -hy, z) for x in np.linspace(WIN2_X0 - 0.1, WIN2_X1 + 0.1, 17) for z in np.linspace(SILL - 0.1, WIN2_TOP + 0.1, 9)])
    sill = np.array([(x, y, SILL - 0.03) for x in np.linspace(WIN2_X0 - 0.2, WIN2_X1 + 0.2, 17) for y in (-hy + 0.01, -hy + 0.23)])   # sill board
    return clock, board, win, np.vstack([w2, sill])


def _cam_basis(yaw, pit):
    y, p = math.radians(yaw), math.radians(pit)
    f = np.array([-math.cos(y) * math.cos(p), math.sin(y) * math.cos(p), -math.sin(p)])   # -X (window wall), turned towards +Y, looking down
    r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r)
    return f, r, np.cross(r, f)


def solve_camera(aspect=ASPECT):
    """Camera function of the room constants: start at the SE-corner standing spot, walk CAM_FWD along the view direction toward the
    clock (shortened in 5 cm steps until it fits), keep the look as close to CAM_YAW0/CAM_PITCH0 as possible, hfov as large as allowed.
    Requires the clock, the 2 note sheets on the cork board and the main window fully in frame (4 % margin) and the south window out of frame."""
    hx, hy = RX / 2, RY / 2
    clock, board, win, w2 = camera_targets()
    def proj(P, v):
        cx, cy, yaw, pit, hf = v
        f, r, u = _cam_basis(yaw, pit)
        d = P - np.array([cx, cy, EYE_Z]); z = d @ f; t = math.tan(math.radians(hf / 2))
        return (d @ r) / z / t, (d @ u) / z / t * aspect, z
    def ok(v):
        for P in (clock, board, win):
            x, y, z = proj(P, v)
            if (z < 0.2).any() or abs(x).max() > 0.97 or abs(y).max() > 0.97:
                return False
        x, y, z = proj(w2, v)
        return not ((z > 0.05) & (abs(x) < 1.02) & (abs(y) < 1.02)).any()
    bx0, by0 = hx - CAM_BASE_INSET, -hy + CAM_BASE_INSET
    if not os.environ.get("CAM_POSE") and not os.environ.get("CAM_MATCH_LIVE") and not os.environ.get("CAM_FORCE_FWD") and not os.environ.get("CAM_SOLVE"):
        # DEFAULT: fixed pose fitted (least squares on the screen boxes) to the loved live framing base.jpg in the real-scale room: the clock is
        # deliberately cropped left/top (dial top-left), window centred, cork board right with all 4 notes in frame, south window out of frame.
        # Set CAM_SOLVE=1 to use the constraint solver below instead; CAM_POSE="x,y,z,yaw,pitch,hfov" overrides.
        return list(CAM_POSE_DEFAULT), 0.0
    if os.environ.get("CAM_POSE"):   # preview: "x,y,z,yaw,pitch,hfov" in room coords, bypasses the solver
        return [float(t) for t in os.environ["CAM_POSE"].split(",")], 0.0
    if os.environ.get("CAM_MATCH_LIVE"):   # preview: live_base.blend framing (2.05 m from the window wall, yaw 26, 3 deg up, hfov 98)
        return [-hx + 2.05, -0.05, 26.0, -3.0, 98.0], 0.0
    if os.environ.get("CAM_FORCE_FWD"):   # preview only: walk exactly this far with the base look, framing not enforced
        fw = float(os.environ["CAM_FORCE_FWD"]); y_ = math.radians(CAM_YAW0)
        return [bx0 - fw * math.cos(y_), by0 + fw * math.sin(y_), CAM_YAW0, CAM_PITCH0, HFOV_MAX], fw
    fwd = CAM_FWD
    while fwd >= 0.0:
        for dy_ in sorted(range(-20, 21), key=abs):          # yaw offsets, smallest first
            for dp in (0, 1, -1, 2, -2):
                yaw, pit = CAM_YAW0 + dy_, CAM_PITCH0 + dp
                f, _, _ = _cam_basis(yaw, pit)
                cx, cy = bx0 + fwd * (-math.cos(math.radians(yaw))), by0 + fwd * math.sin(math.radians(yaw))
                if not (-hx + 0.5 < cx < hx - 0.35 and -hy + 0.35 < cy < hy - 0.5):
                    continue
                for hf in np.arange(HFOV_MAX, HFOV_MIN - 0.01, -1.0):
                    v = [cx, cy, yaw, pit, float(hf)]
                    if 0 <= pit <= PITCH_MAX and ok(v):
                        return v, fwd
        fwd -= 0.05
    raise AssertionError("no camera satisfies the framing constraints")


def build_camera(room):
    v_, fwd_ = solve_camera()
    cx, cy, yaw, pit, hf = v_[:5]; ez = EYE_Z
    if len(v_) == 6:
        cx, cy, ez, yaw, pit, hf = v_
    print(f"CAMERA pos ({cx:.3f}, {cy:.3f}, {ez}) yaw {yaw:.2f} pitch {pit:.2f} hfov {hf:.2f} walked {fwd_:.2f} m")
    assert HFOV_MIN <= hf <= HFOV_MAX or len(v_) == 6 or os.environ.get("CAM_MATCH_LIVE") or os.environ.get("CAM_POSE")
    cd = bpy.data.cameras.new("Cam")
    cd.lens, cd.sensor_width, cd.clip_end = 18.0 / math.tan(math.radians(hf / 2)), 36, 300000
    if cx > RX / 2 - 0.05:   # eye behind the back wall: near plane 10 cm inside the room cuts the wall away from camera rays only
        cd.clip_start = (cx - (RX / 2 - 0.10)) / (math.cos(math.radians(yaw)) - math.tan(math.radians(hf / 2)) * abs(math.sin(math.radians(yaw))))   # whole near plane (both frame edges, yawed) inside the room
        assert 0.1 < cd.clip_start < 5.0, cd.clip_start
        print(f"CAMERA behind back wall: clip_start {cd.clip_start:.2f} m")
    co = new_obj("Camera", cd, room, (cx, cy, ez))
    f, _, _ = _cam_basis(yaw, pit)
    co.rotation_euler = Vector(f).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = co
    return co


def lamp_light(room, el):
    ld = bpy.data.lights.new("DeskLampLight", "POINT")
    ld.energy = 60.0 if el < 8 else 0.0
    ld.color = (1.0, 0.75, 0.45)
    ld.shadow_soft_size = 0.05
    o = new_obj("DeskLampLight", ld, room, (-1.55, 1.75, 1.0))
    if "DeskLamp_Root" in bpy.data.objects:   # --int furniture lamp: the light sits at its bulb, inside the shade
        bpy.context.view_layer.update()
        bl = bpy.data.objects["DeskLampBulb"]
        o.location = room.matrix_world.inverted() @ (bl.matrix_world @ (sum((Vector(c) for c in bl.bound_box), Vector()) / 8))


# ----------------------------------------------------------------------------- surface imperfection
SKIP_MATS = ("Glass", "Cloud", "Sun", "Alps", "Terrain", "Vine", "Tree", "Cedar", "GroundNE", "Atmos", "Mote", "Bulb", "Lbl", "lbl", "Haze")
EXTERIOR_OBJS = ("Terrain", "VineRows", "Trees", "Alps", "GroundNE", "Cloud", "Cedar", "Tree", "Sky", "Sun", "Mote", "Atmos", "Haze", "Hills", "Meadow")   # Hills/Meadow*: grunge gave the ground a noisy specular, "snow" in the window at --quality final


def grunge(m, dirt=0.0, dust=0.0, rough_amp=1.0):
    """Add to an interior material: roughness/specular noise (reflections break up), dirt smudges (heavier low down and in
    corners, room-local coords) and a pale dust layer on upward-facing surfaces (normal Z x noise)."""
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    assert b is not None, m.name
    N_ = nt.nodes.new
    def math_(op, a=None, bb=None, c=None, clamp=False):
        n_ = N_("ShaderNodeMath"); n_.operation = op; n_.use_clamp = clamp
        for i, val in enumerate((a, bb, c)):
            if isinstance(val, (int, float)):
                n_.inputs[i].default_value = val
            elif val is not None:
                nt.links.new(val, n_.inputs[i])
        return n_.outputs[0]
    def rng_(v, a, bb, c, d):
        n_ = N_("ShaderNodeMapRange"); n_.clamp = True
        for i, val in zip((1, 2, 3, 4), (a, bb, c, d)):
            n_.inputs[i].default_value = val
        nt.links.new(v, n_.inputs[0])
        return n_.outputs[0]
    def noise(vec, scale, detail=5):
        n_ = N_("ShaderNodeTexNoise"); n_.inputs["Scale"].default_value = scale; n_.inputs["Detail"].default_value = detail
        nt.links.new(vec, n_.inputs["Vector"])
        return n_.outputs["Fac"]
    def source(sock, default):
        if sock.links:
            return sock.links[0].from_socket
        n_ = N_("ShaderNodeValue"); n_.outputs[0].default_value = default
        return n_.outputs[0]
    geo = N_("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    n_macro, n_fine = noise(pos, 3.0, 6), noise(pos, 38.0, 4)
    r0 = source(b.inputs["Roughness"], b.inputs["Roughness"].default_value)
    var = math_("MULTIPLY", math_("SUBTRACT", math_("ADD", math_("MULTIPLY", n_macro, 0.45), math_("MULTIPLY", n_fine, 0.35)), 0.4), rough_amp)
    rough = math_("ADD", r0, var, clamp=True)
    sp = math_("ADD", 0.4, math_("MULTIPLY", math_("SUBTRACT", n_fine, 0.5), 0.45 * rough_amp), clamp=True)
    nt.links.new(sp, b.inputs["Specular IOR Level"])
    if b.inputs["Base Color"].links:
        col = b.inputs["Base Color"].links[0].from_socket
    else:
        n_ = N_("ShaderNodeRGB"); n_.outputs[0].default_value = tuple(b.inputs["Base Color"].default_value); col = n_.outputs[0]
    if dirt > 0:
        mp = N_("ShaderNodeMapping"); mp.vector_type = "POINT"; mp.inputs["Rotation"].default_value = (0, 0, -math.radians(ROOM_ROT))
        nt.links.new(pos, mp.inputs["Vector"])
        sx = N_("ShaderNodeSeparateXYZ"); nt.links.new(mp.outputs[0], sx.inputs[0])
        low = rng_(sx.outputs["Z"], 0.0, 1.5, 1.0, 0.0)
        dxw = math_("SUBTRACT", RX / 2, math_("ABSOLUTE", sx.outputs["X"]))
        dyw = math_("SUBTRACT", RY / 2, math_("ABSOLUTE", sx.outputs["Y"]))
        corner = rng_(math_("MAXIMUM", dxw, dyw), 0.0, 0.8, 1.0, 0.0)
        top = rng_(sx.outputs["Z"], 2.4, 3.0, 0.0, 0.6)
        base = math_("ADD", math_("ADD", math_("MULTIPLY", low, 0.7), math_("MULTIPLY", corner, 0.8)), top)
        sm1 = rng_(noise(pos, 5.0, 5), 0.42, 0.72, 0.0, 1.0)
        sm2 = rng_(n_fine, 0.4, 0.7, 0.0, 1.0)
        d = math_("ADD", math_("MULTIPLY", base, math_("ADD", 0.25, math_("MULTIPLY", sm1, 0.75))), math_("MULTIPLY", sm2, 0.10), clamp=True)
        mx = N_("ShaderNodeMix"); mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"
        nt.links.new(math_("MULTIPLY", d, dirt), mx.inputs[0]); nt.links.new(col, mx.inputs[6])
        mx.inputs[7].default_value = (0.42, 0.36, 0.30, 1)
        col = mx.outputs[2]
    if dust > 0:
        nrm = N_("ShaderNodeSeparateXYZ"); nt.links.new(geo.outputs["Normal"], nrm.inputs[0])
        up = rng_(nrm.outputs["Z"], 0.80, 0.98, 0.0, 1.0)
        dn = rng_(noise(pos, 11.0, 5), 0.30, 0.65, 0.35, 1.0)
        mask = math_("MULTIPLY", math_("MULTIPLY", up, dn), dust)
        mx2 = N_("ShaderNodeMix"); mx2.data_type = "RGBA"
        nt.links.new(mask, mx2.inputs[0]); nt.links.new(col, mx2.inputs[6])
        mx2.inputs[7].default_value = (0.52, 0.44, 0.33, 1)
        col = mx2.outputs[2]
        rough = math_("ADD", math_("MULTIPLY", rough, math_("SUBTRACT", 1.0, mask)), math_("MULTIPLY", 0.9, mask), clamp=True)
    nt.links.new(rough, b.inputs["Roughness"])
    nt.links.new(col, b.inputs["Base Color"])


GRUNGE = {   # material-name prefix -> (dirt, dust, rough_amp)
    "Plaster": (0.8, 0.0, 0.8), "Ceiling": (0.7, 0.0, 0.8), "Panel": (0.7, 0.0, 1.0), "Rail": (0.55, 0.45, 1.0), "RailVX": (0.55, 0.25, 1.0), "RailVY": (0.55, 0.25, 1.0),
    "Floor": (0.6, 0.15, 1.0), "Desk": (0.35, 0.16, 1.0), "Frame": (0.3, 0.6, 1.0), "FrameDark": (0.2, 0.5, 1.0),
    "Book": (0.0, 0.6, 0.8), "Paper": (0.0, 0.3, 0.5), "Cork": (0.2, 0.15, 0.8),
}


def finish_materials(room):
    """Run grunge() over every interior material (anything on a non-exterior object)."""
    used = {}
    for o in bpy.data.objects:
        if o.type != "MESH" or o.name.startswith(EXTERIOR_OBJS) or o.hide_render:
            continue
        for sl in o.material_slots:
            if sl.material and sl.material.use_nodes:
                used[sl.material.name] = sl.material
    done = set()
    for name, m in used.items():
        if name.startswith(SKIP_MATS) or name.startswith(("NoteInk", "Rug", "lbl", "SunDisc")):
            continue
        if not m.node_tree.nodes.get("Principled BSDF"):
            continue
        dirt, dust, amp = GRUNGE.get(name.split(".")[0], (0.0, 0.35, 0.8))
        grunge(m, dirt, dust, amp)
        done.add(name)
    print(f"grunge on {len(done)} materials")
    # no grunged material on a mesh wholly outside the room shell (room box + 0.65 m wall): a new exterior module must join EXTERIOR_OBJS
    rot, out = Matrix.Rotation(-math.radians(ROOM_ROT), 4, "Z"), []
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render or not {sl.material.name for sl in o.material_slots if sl.material} & done:
            continue
        c = [rot @ o.matrix_world @ Vector(b) for b in o.bound_box]
        if all(abs(p.x) > RX / 2 + 0.65 for p in c) or all(abs(p.y) > RY / 2 + 0.65 for p in c) or all(p.z > H + 0.65 for p in c):
            out.append(o.name)
    assert not out, f"grunge reached {len(out)} meshes outside the room (add their prefix to EXTERIOR_OBJS): {out[:12]}"


# ----------------------------------------------------------------------------- plan view
def plan_view(room, el, az, cam):
    import bmesh
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        if o.name in ("Ceiling", "Terrain", "VineRows") or o.name.startswith(("Cloud", "Cedar", "Beam")):
            o.hide_render = True
    # (Workbench needs a GPU/EGL context, so the plan is a Cycles render with a flat bright world)
    sc.world.use_nodes = False
    sc.world.color = (1.0, 1.0, 1.0)
    sc.cycles.samples = 16
    sc.cycles.use_denoising = False
    sc.objects["Sun"].data.energy = 1.0

    def arrow(name, start, direction, length, color):
        d = Vector(direction).normalized()
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.05, radius2=0.05, depth=length - 0.5)
        bmesh.ops.translate(bm, vec=(0, 0, (length - 0.5) / 2), verts=bm.verts)
        c = bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.2, radius2=0.0, depth=0.5)
        bmesh.ops.translate(bm, vec=(0, 0, length - 0.25), verts=c["verts"])
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        o = new_obj(name, me, None, (start[0], start[1], 4.0))
        o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        o.data.materials.append(plain(name, color, 1.0))

    def label(txt, loc, size, color):
        cu = bpy.data.curves.new(txt, "FONT"); cu.body = txt; cu.size = size; cu.align_x = "CENTER"
        o = new_obj("lbl_" + txt, cu, None, (loc[0], loc[1], 4.5))
        o.data.materials.append(plain("lbl", color, 1.0))

    sv = sun_vec(el, az)
    sh_ = Vector((sv.x, sv.y, 0)).normalized()
    arrow("SunArrow", tuple(sh_ * 8.0), -sh_, 4.5, (1.0, 0.8, 0.0))
    label(f"SUN {A['time']} el {el:.0f} az {az:.0f}", tuple(sh_ * 9.0), 0.4, (0.8, 0.5, 0))
    wn = Vector((math.sin(math.radians(WALL_AZ)), math.cos(math.radians(WALL_AZ)), 0))
    wc = room.matrix_world @ Vector((-RX / 2 - 0.3, (WIN_Y0 + WIN_Y1) / 2, 0))
    arrow("WindowArrow", (wc.x, wc.y), wn, 3.0, (0.1, 0.3, 1.0))
    label("window faces az 250", tuple(wc + wn * 3.8), 0.35, (0.1, 0.3, 1))
    label("N", (0, 7.0), 0.7, (0, 0, 0))
    label("E", (7.0, 0), 0.6, (0, 0, 0))
    cw = cam.matrix_world
    arrow("CamArrow", (cw.translation.x, cw.translation.y), cw.to_3x3() @ Vector((0, 0, -1)) * Vector((1, 1, 0)), 1.8, (1, 0, 0))
    pc = bpy.data.cameras.new("Plan"); pc.type = "ORTHO"; pc.ortho_scale = 17
    po = new_obj("PlanCam", pc, None, (-1.0, 0.0, 20))
    sc.camera = po
    sc.render.resolution_x = sc.render.resolution_y = 900


# ----------------------------------------------------------------------------- main
def repair_images():
    """Appended asset blends point at textures by a fixed resolution/extension that may not be cached: repoint to what
    exists (other resolution or png/jpg); drop images that cannot be found (unused book covers)."""
    import re
    for im in list(bpy.data.images):
        if not im.filepath or im.source != "FILE":
            continue
        p = bpy.path.abspath(im.filepath)
        if os.path.exists(p):
            continue
        base = re.sub(r"_(1k|2k|4k)\.(png|jpg)$", "", p)
        cands = [f"{base}_{r}.{e}" for r in ("4k", "2k", "1k") for e in ("png", "jpg")] + [base + ".png", base + ".jpg"]
        hit = next((c for c in cands if os.path.exists(c)), None)
        if hit:
            im.filepath = hit
        else:
            bpy.data.images.remove(im)
    for im in bpy.data.images:
        if im.source == "FILE" and im.filepath:
            assert os.path.exists(bpy.path.abspath(im.filepath)), f"missing image {im.filepath}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--time", default="15:00")
    ap.add_argument("--facing", type=float, default=None, help="main window azimuth in deg (default 285); side window is on the right wall, facing +90")
    ap.add_argument("--quality", default="draft", choices=["draft", "final"])
    ap.add_argument("--clouds", type=int, default=0)
    ap.add_argument("--out", default=os.path.join(HERE, "out", "x.png"))
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--samples", type=int, default=0)
    ap.add_argument("--ev", type=float, default=None)
    ap.add_argument("--atmos", action="store_true", help="final only: room sunbeam volume, dust motes, distance haze")
    ap.add_argument("--haze", type=float, default=0.000008)
    ap.add_argument("--grime", type=float, nargs="?", const=1.0, default=0.0, help="opt-in dust/grime/smudges (lookdev/grime.py); optional strength, default 1.0")
    ap.add_argument("--materials", action="store_true", help="opt-in photographic material pass (lookdev/materials.py), runs before --grime")
    ap.add_argument("--parts", default="room,furniture,exterior,clouds")
    ap.add_argument("--ext", default="", help="comma list of scene/exterior/<name>.py modules, applied after the built-in exterior")
    ap.add_argument("--int", default="", help="comma list of scene/interior/<name>.py modules, applied after the built-in furniture (e.g. furniture,details)")
    ap.add_argument("--approved", action="store_true", help="the user-approved full stack (materials, grime, every --ext/--int module in order); the GPU pipeline uses only this")
    ap.add_argument("--terrain", action="store_true", help="real Langhe DEM out to Monviso (lookdev/terrain.py) instead of procedural hills")
    a = ap.parse_args()
    if a.approved:   # one source of truth for "the scene the user signed off"
        assert not a.ext and not a.int, "--approved sets --ext/--int itself"
        a.materials, a.grime = True, (a.grime or 1.0)
        a.ext, a.int = APPROVED_EXT, APPROVED_INT
    A.update(vars(a))
    global WALL_AZ, ROOM_ROT
    if a.facing is not None:
        WALL_AZ = a.facing
    ROOM_ROT = 270.0 - WALL_AZ
    if a.terrain:
        sys.path.insert(0, os.path.join(HERE, "lookdev")); import terrain; terrain.apply(sys.modules[__name__])
    t0 = _time.time()
    A['clock'] = fetch.prepare_clock(a.quality)   # opens/saves blends, so before the scene is built
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    parts = a.parts.split(",")
    el, az = sun_at(a.time)
    room = new_obj("Room", None, None, (0, 0, 0), (0, 0, math.radians(ROOM_ROT)))
    mats = {
        "floor": pbr("Floor", "wood_floor", 0.5, (0.85, 0.75, 0.65), color=(0.4, 0.28, 0.18)),
        "plaster": pbr("Plaster", "plastered_wall_03", 0.4, (1.0, 0.95, 0.85), color=(0.85, 0.8, 0.7), world=True),
        "plasterup": pbr("PlasterUp", "plastered_wall_03", 0.4, (1.9, 1.65, 1.2), color=(1.0, 0.93, 0.76), world=True),   # warm lime plaster, off-white/ochre
        "ceiling": pbr("Ceiling", "white_stucco", 0.4, (0.37, 0.31, 0.23), color=(0.85, 0.8, 0.7)),
        "panel": pbr("Panel", "dark_wood", 0.6, (2.0, 3.6, 4.0), color=(0.25, 0.15, 0.09), vary=True),
        "rail": pbr("Rail", "dark_wood", 0.6, (2.6, 4.6, 5.2), color=(0.3, 0.18, 0.1), vary=True),
        "rail_vx": pbr("RailVX", "dark_wood", 0.6, (2.6, 4.6, 5.2), color=(0.3, 0.18, 0.1), vary=True, rot=(math.radians(90), 0, 0)),
        "rail_vy": pbr("RailVY", "dark_wood", 0.6, (2.6, 4.6, 5.2), color=(0.3, 0.18, 0.1), vary=True, rot=(0, math.radians(90), 0)),
        "frame": plain("Frame", (0.88, 0.86, 0.8), 0.5),
        "stone": plain("Stone", (0.5, 0.37, 0.24), 0.85),
        "frame_dark": plain("FrameDark", (0.2, 0.12, 0.07), 0.5),
        "desk": pbr("Desk", "wood_table_worn", 0.6, (0.7, 0.62, 0.55), color=(0.4, 0.3, 0.2)),
        "cork": cork_mat(),
        "rug": rug_mat(),
    }
    if "room" in parts:
        build_room(room, mats)
        import hifi; hifi.apply(room, a.quality)
        if HEADON2: farm.reveal_chips(sys.modules[__name__])   # silhouette micro-geometry on the reveal arris + stone sills
        if HEADON2 and WAINSCOT == "b": farm.paint_wainscot(sys.modules[__name__])
        if HEADON2: farm.age_pass()   # wear x curvature + 1 cm / 8 cm accessibility dirt on walls and joinery
    if "furniture" in parts:
        build_furniture(room, mats)
        # Interior swarm: each --int name is scene/interior/<name>.py with apply(B, room, el, az); B is this module.
        for nm_ in [n for n in a.int.split(",") if n]:
            sys.path.insert(0, os.path.join(HERE, "interior")); __import__(nm_).apply(sys.modules[__name__], room, el, az)
            print("int", nm_, flush=True)
        if HEADON2 and "details" in a.int.split(","): farm.flat_decals()   # wall/floor decals camera-only (they grey the plaster behind them)
    if "exterior" in parts:
        _before = {o.name for o in bpy.data.objects}
        A["sun_dir"] = sun_vec(max(el, -3), az)
        build_terrain(room)
        gx0, gx1, gy = -RX / 2 - 0.1, 400.0, 400.0   # ground north/east of the house (seen only by light through the north window)
        gv = [(gx0, -gy, HOUSE_Z - 0.2), (gx1, -gy, HOUSE_Z - 0.2), (gx1, gy, HOUSE_Z - 0.2), (gx0, gy, HOUSE_Z - 0.2)]
        gp = new_obj("GroundNE", mesh_from("GroundNE", gv, [(0, 1, 2, 3)]), room)
        gp.data.materials.append(plain("GroundNE", (0.12, 0.16, 0.04), 0.95))
        cedar(room, u=CRATE_U, v=CRATE_V, height=26.0)
        scatter_trees(room)
        alps(room, el)
        # Exterior swarm: each --ext name is scene/exterior/<name>.py with apply(B, room, el, az); B is this module.
        for nm_ in [n for n in a.ext.split(",") if n]:
            if os.environ.get("FINAL_ONLY"):   # piecemeal test: final quality for these modules only (comma list), preview for the rest
                assert EXT_QUALITY == "preview", "FINAL_ONLY is a test of single modules: leave EXT_QUALITY unset"
                os.environ["EXT_QUALITY"] = "final" if nm_ in os.environ["FINAL_ONLY"].split(",") else "preview"
            sys.path.insert(0, os.path.join(HERE, "exterior")); __import__(nm_).apply(sys.modules[__name__], room, el, az)
            print("ext", nm_, "quality", getattr(sys.modules[nm_], "QUALITY", "-"), flush=True)
        if HEADON2 and "meadow" in a.ext.split(","): farm.luserna_sill()   # post-pass: outer sill in worn Luserna grey
        tag_exterior(_before)
    if "clouds" in parts and os.environ.get("CLOUDS_3D", "0") == "1":  # mesh clouds off: haze + shader sky only
        _before = {o.name for o in bpy.data.objects}
        build_clouds(a.clouds)
        tag_exterior(_before)
    _before = {o.name for o in bpy.data.objects}
    build_sky(el, az)
    tag_exterior({n for n in _before} | {"Sun", "WindowPortal", "WindowPortal2"})   # only the visible sun disc is exterior; lamps stay lights
    cam = build_camera(room)
    if "exterior" in parts and EXT_QUALITY == "final" and os.environ.get("MEMCUT", "1") != "0":   # render memory: thin/cull what the window cone cannot see (scene/memcut.py); MEMCUT=0 = A/B reference
        import memcut; memcut.apply(bpy.context.scene)
    if a.atmos:
        assert a.quality == "final", "--atmos is final only"
        _before = {o.name for o in bpy.data.objects}
        build_atmos(room, el)
        tag_exterior(_before | {"AtmosRoom", "Motes"})   # distance haze is exterior; the room volume and dust are interior
    lamp_light(room, el)
    if HEADON2 and "furniture" in parts: farm.bounce_fills(room, 0.13, 0.13)   # dial 0.13 W (was 0.04: hands under 0.15 contrast, test_measure); window bounce onto the clock dial and into the bookcase (scene/check_regions.py)
    q = a.quality
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device = "CPU"
    cy.samples = a.samples or (12 if q == "draft" else 512)
    cy.use_denoising = True
    cy.max_bounces = max(4 if q == "draft" else 12, A.get("min_bounces", 0))   # interior modules (glass: MNEE caustics) may raise it
    cy.use_adaptive_sampling = True
    sc.render.resolution_x, sc.render.resolution_y = (int(os.environ.get("RES_W", 960)), int(os.environ.get("RES_H") or _res_h(int(os.environ.get("RES_W", 960))))) if q == "draft" else (2880, _res_h(2880))
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "AgX"
    sys.path.insert(0, os.path.join(HERE, "exterior")); import nightsky
    sc.view_settings.exposure = a.ev if a.ev is not None else nightsky.exposure(el)   # one curve with gpurender/timeofday (continuous; was 1.0 / 0.8 / 1.8 steps)
    if a.plan:
        plan_view(room, el, az, cam)
        sc.view_settings.view_transform = "Standard"
        sc.view_settings.exposure = 0
    if "furniture" in parts and "room" in parts:
        assert_dimensions(room)
    if a.materials:
        sys.path.insert(0, os.path.join(HERE, "lookdev")); import materials; materials.apply(sc)   # before finish_materials/grime: both build on its sockets
    if q == "final":
        finish_materials(room)
        build_compositor()
    if a.grime:
        sys.path.insert(0, os.path.join(HERE, "lookdev")); import grime; grime.apply(sc, a.grime)
    repair_images()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.splitext(os.path.abspath(a.out))[0] + ".blend")
    print(f"build {_time.time() - t0:.0f}s")
    if HEADON2 and "room" in parts:   # interpenetration check (scene/check_clip.py), after the save so a failing build leaves the .blend to inspect
        import check_clip; bad = check_clip.run(); assert not bad, f"{len(bad)} interpenetrations > 1 mm (see list above)"
    if os.environ.get("INT_QUALITY") == "final":   # no preview proxies left in a final interior
        px = [o.name for o in bpy.data.objects if o.get("proxy")]; assert not px, f"INT_QUALITY=final but proxies remain: {px[:10]}"
    if os.environ.get("CAM_CUTAWAY"):   # eye-matched A/B: camera stands behind the back wall; hide from camera rays only what lies wholly behind x = CAM_CUTAWAY (still casts light and reflects)
        xc = float(os.environ["CAM_CUTAWAY"]); hid = 0
        for o in sc.objects:
            if o.type == "MESH" and min((o.matrix_world @ Vector(c)).x for c in o.bound_box) > xc:
                o.visible_camera = False; hid += 1
        assert hid > 0, "CAM_CUTAWAY hid nothing"
        print(f"CAM_CUTAWAY x>{xc}: {hid} objects hidden from camera")
    if not a.no_render:
        sc.render.filepath = os.path.abspath(a.out)
        sc.render.image_settings.file_format = "PNG"
        t1 = _time.time()
        bpy.ops.render.render(write_still=True)
        print(f"render {_time.time() - t1:.0f}s -> {a.out}")
        if "hills" in a.ext.split(",") and HEADON2 and not os.environ.get("CAM_POSE") and os.environ.get("LADDER_CHECK", "1") == "1":   # main-camera ridge ladder: asserts on the finished render
            sys.path.insert(0, os.path.join(HERE, "exterior")); import ladder_check; a.time == "20:30" and ladder_check.check(a.out); "vineyard" in a.ext.split(",") and ladder_check.vine_check(a.out, bpy, time=a.time)


if __name__ == "__main__":
    main()
