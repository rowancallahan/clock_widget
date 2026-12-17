"""Close-up renders of the hero furniture from a built .blend.
usage: python interior/furniture_previews.py scene.blend OUTDIR [spp] [res_w] [shot,shot...] [prefix]
Shots are (name, object glob, direction in room-local axes, distance factor); the camera tracks the group's bbox centre (+ optional offset)."""
import bpy, sys, os, fnmatch, math
from mathutils import Vector

SHOTS = {  # name: (glob, dir (room-local), dist (m), centre offset (room-local), lens)
    "desk": ("Desk_*", (1.0, -0.55, 0.45), 2.0, (0, 0, 0.0), 50),
    "chair": ("Chair_*", (0.9, -0.9, 0.35), 1.7, (0, 0, 0.0), 50),
    "bookcase": ("BkUnder_*", (1.0, -0.15, 0.55), 1.7, (0, 0, 0.0), 50),
    "clock": ("Clock_Body", (1.0, 0.15, 0.05), 2.9, (0, 0, 0.0), 28),
    "clock_hood": ("Clock_Body", (1.0, 0.3, 0.1), 1.0, (0, 0, 0.7), 50),
    "clock_base": ("Clock_Body", (1.0, 0.3, 0.1), 1.0, (0, 0, -0.75), 50),
    "lamp": ("DeskLamp*", (1.0, -0.6, 0.15), 0.9, (0, 0, 0.0), 50),
    "frame": ("BoardFrame_*", (1.0, 0.35, 0.1), 1.2, (0, -0.5, 0.38), 50),
    "desk_detail": ("Desk_*", (1.0, 0.1, 0.35), 1.1, (0, -0.3, -0.1), 50),
    "desk_edge": ("Desk_Top0", (1.0, 0.45, 0.45), 0.22, (0.11, 0.25, -0.012), 50),
    # v2 close-ups
    "chair2": ("Chair_*", (0.95, -0.75, 0.5), 1.7, (0, 0, 0.0), 50),
    "chair_seat": ("Chair_Rush", (0.12, -0.08, 1.0), 0.62, (0, 0, 0.0), 50),
    "desk_grazing": ("Desk_Top*", (0.30, 1.0, 0.11), 0.30, (0.12, 0.36, 0.012), 50),
    "desk_above": ("Desk_Top*", (0.05, 0.02, 1.0), 0.6, (0.11, 0.37, 0.012), 50),
    "cork": ("BoardFrame_*", (1.0, 0.3, 0.06), 0.95, (0, 0.1, 0.0), 50),
    "cork_macro": ("BoardFrame_*", (1.0, 0.35, 0.12), 0.24, (0, 0.38, 0.27), 50),
    "lamp2": ("DeskLamp*", (1.0, -0.5, 0.2), 0.75, (0, 0, 0.02), 50),
    "lamp_top": ("DeskLamp_Shade", (1.0, -0.4, 0.75), 0.5, (0, 0, 0.0), 50),
    "pencils": ("Pencil_*", (0.3, 0.2, 1.0), 0.24, (0, 0, 0.0), 50),
    "pencil_gilt": ("Pencil_1_gilt", (0.4, 0.3, 0.8), 0.06, (0, 0, 0.0), 50),
    "pencil_tips": ("Pencil_2_tip", (0.6, 0.4, 0.5), 0.07, (0, 0, 0.0), 50),
    "lamp_low": ("DeskLamp_Shade", (1.0, -0.4, -0.18), 0.45, (0, 0, -0.01), 50),
}

def main():
    blend, out = sys.argv[1], sys.argv[2]
    spp = int(sys.argv[3]) if len(sys.argv) > 3 else 64
    rw = int(sys.argv[4]) if len(sys.argv) > 4 else 960
    which = sys.argv[5].split(",") if len(sys.argv) > 5 else list(SHOTS)
    prefix = sys.argv[6] if len(sys.argv) > 6 else "furniture"
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene
    room = bpy.data.objects["Room"]
    sc.cycles.samples = spp; sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = rw, int(rw * 0.75)
    sc.view_settings.exposure = float(os.environ.get("PREV_EV", 2.2))   # close-ups: brighter than the room render
    cam = bpy.data.objects.new("PrevCam", bpy.data.cameras.new("PrevCam")); cam.data.clip_start = 0.003; sc.collection.objects.link(cam); sc.camera = cam
    tgt = bpy.data.objects.new("PrevTgt", None); sc.collection.objects.link(tgt)
    c = cam.constraints.new("TRACK_TO"); c.target = tgt; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
    inv = room.matrix_world.inverted()
    for nm in which:
        pat, d, dist, off, lens = SHOTS[nm]
        obs = [o for o in sc.objects if o.type == "MESH" and not o.hide_render and fnmatch.fnmatch(o.name, pat)]
        assert obs, pat
        pts = [inv @ (o.matrix_world @ Vector(v)) for o in obs for v in o.bound_box]
        ctr = Vector([(min(p[i] for p in pts) + max(p[i] for p in pts)) / 2 for i in range(3)]) + Vector(off)
        cam.data.lens = lens
        tgt.location = room.matrix_world @ ctr
        cam.location = room.matrix_world @ (ctr + Vector(d).normalized() * dist)
        sc.render.filepath = os.path.join(out, f"{prefix}_{nm}.png")
        bpy.context.view_layer.update()
        bpy.ops.render.render(write_still=True)
        print("shot", nm, flush=True)

main()
