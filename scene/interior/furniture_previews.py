"""Close-up renders of the hero furniture from a built .blend.
usage: python interior/furniture_previews.py scene.blend OUTDIR [spp] [res_w] [shot,shot...]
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
}

def main():
    blend, out = sys.argv[1], sys.argv[2]
    spp = int(sys.argv[3]) if len(sys.argv) > 3 else 64
    rw = int(sys.argv[4]) if len(sys.argv) > 4 else 960
    which = sys.argv[5].split(",") if len(sys.argv) > 5 else list(SHOTS)
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene
    room = bpy.data.objects["Room"]
    sc.cycles.samples = spp; sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = rw, int(rw * 0.75)
    sc.view_settings.exposure = 2.2   # close-ups: brighter than the room render
    cam = bpy.data.objects.new("PrevCam", bpy.data.cameras.new("PrevCam")); sc.collection.objects.link(cam); sc.camera = cam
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
        sc.render.filepath = os.path.join(out, f"furniture_{nm}.png")
        bpy.context.view_layer.update()
        bpy.ops.render.render(write_still=True)
        print("shot", nm, flush=True)

main()
