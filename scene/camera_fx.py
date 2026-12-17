"""Camera module: lens presets (pose, FOV, shift, hidden back wall, aperture/DOF) and the camera post chain.

Single owner of everything lens-like (merged with scene-shading's CA/grain/vignette; build.py no longer has its own compositor):
  apply(sc, preset)            camera pose + focal length + shift + DOF + back-wall camera visibility. Works on a built or opened .blend.
  build_compositor(sc, preset) final-quality post in scene-linear, before the view transform:
        veiling glare (multi-scale PSF) -> lateral CA -> vignette (cos^4 share + aperture-dependent) -> luminance-dependent grain (ISO).
        Reads the render resolution, so call it after the resolution is final.
build.py: --lens <preset>.   CLI: python camera_fx.py --list | --check <preset> (needs a built scene/out/base.blend).
Distortion is deliberately absent (rectilinear architectural lens): barrel in the compositor needs overscan, 1 % is not worth it.
"""
import math, re, sys
import numpy as np
import bpy
from mathutils import Vector

SENSOR = 36.0            # mm, 35 mm-equivalent full-frame width; lens = 18 / tan(hfov / 2)
BLUR_SIGMA = 1 / 3       # compositor Blur node: Gaussian sigma = Size * 1/3 (measured with an impulse)
DISP_PER_UNIT = 0.37     # Lens Distortion node: R-to-B separation at the corner, as a share of the half-diagonal, per unit Dispersion (measured)
BACK_RE = re.compile(r"^(Shell_E|(Cornice|PanBead|PanRaised|PanSlab|PlasterUp|Rail|Stile)_E[0-9_]|Rail_E_)")   # back (+x) wall and its trim

BASE = dict(x=1.62, y=-0.5, z=1.40, yaw=6.0, pitch=0.0, hfov=82.0, shift_x=0.0, shift_y=0.0, hide_back=False,
            fstop=5.6, blades=7, blade_rot=18.0, focus_x=-1.50,   # focus plane x (room): between the clock face (-1.37) and the board (-1.65)
            iso=800, ca_px=1.3, glare=0.025, fov_check=True)
# Same footprint of the window wall as the 82 deg view (clock-left .. north corner spans the same share of the frame); only the distance changes.
PRESETS = {
    "wide82": dict(),                                                                                 # current setup, in the room
    "tele60": dict(x=3.3559, y=-0.3667, yaw=3.202, hfov=60.0, hide_back=True),                       # camera 1.6 m behind the (hidden) back wall
    "tele50": dict(x=4.5533, y=0.5252, yaw=-4.82, hfov=50.0, hide_back=True),                        # 2.85 m behind it
    "shift50": dict(x=4.5869, y=0.3839, z=1.10, yaw=0.0, hfov=50.0, hide_back=True, shift_x=-0.0739, shift_y=0.0514),   # sensor parallel to the wall, framing by shift instead of yaw/pitch
}
for k_, v_ in PRESETS.items():
    PRESETS[k_] = {**BASE, **v_}


def basis(yaw, pit):
    """Room-local camera frame (forward, right, up); yaw from -X towards +Y, pitch down. Same as build.py."""
    y, p = math.radians(yaw), math.radians(pit)
    f = np.array([-math.cos(y) * math.cos(p), math.sin(y) * math.cos(p), -math.sin(p)])
    r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r)
    return f, r, np.cross(r, f)


def project(P, pr, aspect):
    """NDC (-1..1) of room-local points P (n,3), including lens shift (shift units = sensor widths); also returns depth."""
    f, r, u = basis(pr["yaw"], pr["pitch"])
    d = np.asarray(P) - np.array([pr["x"], pr["y"], pr["z"]]); z = d @ f; t = math.tan(math.radians(pr["hfov"] / 2))
    return (d @ r) / z / t - 2 * pr["shift_x"], ((d @ u) / z / (2 * t) - pr["shift_y"]) * 2 * aspect, z


def _room(sc):
    room = bpy.data.objects["Room"]; assert tuple(room.scale) == (1.0, 1.0, 1.0)
    return room, room.matrix_world.inverted()


def bbox(o, inv):
    bb = np.array([inv @ (o.matrix_world @ Vector(c)) for c in o.bound_box])
    return bb.min(0), bb.max(0)


def _corners(lo, hi):
    return np.array([(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])


def targets(inv):
    """Corner points of clock, cork board, desk top and the window frame (the things that must stay in frame)."""
    names = ["Clock_Body", "CorkBoard", "Desk_Top", "Win_L", "Win_R", "Win_Top", "Win_Sill"]
    return np.vstack([_corners(*bbox(bpy.data.objects[n], inv)) for n in names])


def apply(sc, name):
    """Pose the scene camera for preset `name`. Idempotent. Returns the preset dict."""
    assert name in PRESETS, f"unknown lens preset {name!r}; choose from {list(PRESETS)}"
    pr = PRESETS[name]
    room, inv = _room(sc)
    cam = sc.camera; cd = cam.data
    assert cam.parent is room
    aspect = sc.render.resolution_x / sc.render.resolution_y
    f, _, _ = basis(pr["yaw"], pr["pitch"])
    cam.location = (pr["x"], pr["y"], pr["z"])
    cam.rotation_euler = Vector(f).to_track_quat("-Z", "Y").to_euler()
    cd.sensor_fit, cd.sensor_width = "HORIZONTAL", SENSOR
    cd.lens = (SENSOR / 2) / math.tan(math.radians(pr["hfov"] / 2))
    cd.shift_x, cd.shift_y = pr["shift_x"], pr["shift_y"]
    cd.clip_end = 300000
    # depth of field: focus plane x = focus_x measured along the optical axis (Blender focus distance = z-depth)
    cd.dof.use_dof = True
    cd.dof.focus_object = None
    cd.dof.focus_distance = (pr["x"] - pr["focus_x"]) / (-f[0])
    cd.dof.aperture_fstop, cd.dof.aperture_blades, cd.dof.aperture_rotation, cd.dof.aperture_ratio = pr["fstop"], pr["blades"], math.radians(pr["blade_rot"]), 1.0
    # back wall: invisible to camera rays only (still bounces light, casts shadows, shows in glossy reflections)
    hx = max(bbox(bpy.data.objects["Floor"], inv)[1][0], 0.0)
    back = [o for o in sc.objects if BACK_RE.match(o.name)]
    assert back, "no back-wall objects found"
    for o in back:
        assert bbox(o, inv)[0][0] >= hx - 0.15, f"{o.name} is not on the back wall"   # cornice profile reaches 0.14 m in
        o.visible_camera = not pr["hide_back"]
    assert pr["hide_back"] or pr["x"] < hx, "camera is outside the room but the back wall is visible"
    ndc_x, ndc_y, z = project(targets(inv), pr, aspect)
    assert (z > 0.2).all()
    assert abs(ndc_x).max() < 0.98 and abs(ndc_y).max() < 0.98, f"clock/window/board/desk leave the frame: {abs(ndc_x).max():.3f} {abs(ndc_y).max():.3f}"
    return pr


def wall_span(pr, aspect, y0=-1.82, y1=1.90, xw=-1.67, z=1.4):
    """NDC x of clock-left and north-corner on the window-wall plane: the footprint all presets share."""
    return project(np.array([[xw, y0, z], [xw, y1, z]]), pr, aspect)[0]


def _coc_px(pr, width_px, dist):
    """Blur-circle diameter in pixels for an object at `dist` m with the focus at the preset's focus distance."""
    fl = (SENSOR / 2) / math.tan(math.radians(pr["hfov"] / 2))
    s = (pr["x"] - pr["focus_x"]) / math.cos(math.radians(pr["yaw"])) * 1000
    d = dist * 1000
    return fl * fl / (pr["fstop"] * (s - fl)) * abs(1 - s / d) / SENSOR * width_px


def vignette_map(w, h, pr):
    """Multiplier image: share of the cos^4 law (retrofocus/modern lenses recover most of it) times mechanical vignetting that vanishes by f/8."""
    fpx = (w / 2) / math.tan(math.radians(pr["hfov"] / 2))
    yy, xx = np.mgrid[0:h, 0:w]
    xs, ys = xx + 0.5 - w / 2 - pr["shift_x"] * w, yy + 0.5 - h / 2 - pr["shift_y"] * w
    r2 = xs ** 2 + ys ** 2
    nat = (fpx ** 2 / (fpx ** 2 + r2)) ** (2 * 0.25)
    rr = np.sqrt(r2 / (w ** 2 / 4 + h ** 2 / 4))
    mech = 1 - 0.20 * np.clip((8 - pr["fstop"]) / (8 - 1.8), 0, 1) * rr ** 2.5
    return nat * mech


def build_compositor(sc, name):
    """Camera post, final quality only. Scene-linear in, scene-linear out (the view transform comes after)."""
    pr = PRESETS[name]
    w, h = sc.render.resolution_x, sc.render.resolution_y
    ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
    sc.compositing_node_group = ng
    sc.render.compositor_device = "CPU"
    sc.render.use_compositing = True
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    N_, L = ng.nodes.new, ng.links.new
    def packed(nm, arr):
        im_ = bpy.data.images.new(nm, arr.shape[1], arr.shape[0], alpha=False, float_buffer=True)
        im_.colorspace_settings.name = "Non-Color"
        im_.pixels.foreach_set(np.repeat(arr.astype(np.float32)[..., None], 4, -1).flatten()); im_.pack()
        n_ = N_("CompositorNodeImage"); n_.image = im_
        sl_ = N_("CompositorNodeScale"); sl_.inputs["Type"].default_value = "Render Size"; sl_.inputs["Frame Type"].default_value = "Stretch"
        L(n_.outputs["Image"], sl_.inputs["Image"]); return sl_.outputs[0]
    def mix(a, b, fac, blend="MIX"):
        n_ = N_("ShaderNodeMix"); n_.data_type, n_.blend_type = "RGBA", blend; n_.inputs[0].default_value = fac
        L(a, n_.inputs[6]); L(b, n_.inputs[7]); return n_.outputs[2]
    def math_(op, a, b=None):
        n_ = N_("ShaderNodeMath"); n_.operation = op
        for k_, v_ in enumerate((a, b)):
            if v_ is None: continue
            if isinstance(v_, (int, float)): n_.inputs[k_].default_value = v_
            else: L(v_, n_.inputs[k_])
        return n_.outputs[0]
    rl = N_("CompositorNodeRLayers")
    # 1. veiling glare / bloom: a normalised multi-scale PSF (sigma as share of the width), mixed in at `glare` of the energy.
    #    Linear in scene radiance with no threshold, so the sun and the window sky halo exactly as much as their radiance says.
    sig, wt = (0.004, 0.015, 0.05, 0.16), (0.35, 0.30, 0.22, 0.13)
    acc, cum = None, 0.0
    for s_, w_ in zip(sig, wt):
        b_ = N_("CompositorNodeBlur"); L(rl.outputs["Image"], b_.inputs["Image"])
        sz = s_ * w / BLUR_SIGMA; b_.inputs["Size"].default_value = (sz, sz)
        cum += w_
        acc = b_.outputs[0] if acc is None else mix(acc, b_.outputs[0], w_ / cum)
    glared = mix(rl.outputs["Image"], acc, pr["glare"])
    # 2. lateral chromatic aberration: R and B magnified in opposite directions, pr["ca_px"] apart at the corner of this render
    ld = N_("CompositorNodeLensdist")
    ld.inputs["Type"].default_value = "Radial"; ld.inputs["Distortion"].default_value = 0.0; ld.inputs["Fit"].default_value = False
    ld.inputs["Dispersion"].default_value = pr["ca_px"] / math.hypot(w / 2, h / 2) / DISP_PER_UNIT
    L(glared, ld.inputs["Image"])
    # 3. vignette
    vg = mix(ld.outputs["Image"], packed("Vignette", vignette_map(1280, int(round(1280 * h / w)), pr)), 1.0, "MULTIPLY")
    # 4. sensor grain: relative sigma = 0.012 * ISO/800 * (L + 0.03)^-0.5, independent per channel (shot-noise-like, from scene-shading)
    sep = N_("CompositorNodeSeparateColor"); sep.mode = "RGB"; L(vg, sep.inputs["Image"])
    R_, G_, B_ = sep.outputs[0], sep.outputs[1], sep.outputs[2]
    lum = math_("ADD", math_("ADD", math_("MULTIPLY", R_, 0.2126), math_("MULTIPLY", G_, 0.7152)), math_("MULTIPLY", B_, 0.0722))
    sigma = math_("MULTIPLY", math_("POWER", math_("ADD", math_("MAXIMUM", lum, 0.0), 0.03), -0.5), 0.012 * pr["iso"] / 800)
    out = N_("CompositorNodeCombineColor"); out.mode = "RGB"; out.inputs["Alpha"].default_value = 1.0
    rng = np.random.default_rng(1)
    for k_, c_ in enumerate((R_, G_, B_)):
        g_ = rng.normal(0.0, 1.0, (h // 2, w // 2))     # half-resolution noise, stretched: grain clumps ~2 px, like a downsampled sensor
        L(math_("MULTIPLY", c_, math_("ADD", 1.0, math_("MULTIPLY", packed(f"Grain{k_}", g_), sigma))), out.inputs[k_])
    go = N_("NodeGroupOutput"); L(out.outputs["Image"], go.inputs[0])


def add_args(ap):
    ap.add_argument("--lens", default="", choices=[""] + list(PRESETS), help="camera_fx preset (pose, FOV, shift, DOF, hidden back wall; final also gets the lens post)")


if __name__ == "__main__":
    if "--list" in sys.argv:
        for k, v in PRESETS.items():
            print(k, {a: v[a] for a in ("x", "y", "z", "yaw", "hfov", "shift_x", "shift_y", "hide_back", "fstop")})
