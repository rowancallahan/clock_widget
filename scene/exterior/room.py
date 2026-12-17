"""Dev: re-render the room view (default camera) of a built blend. python exterior/room.py in.blend out.png [w] [spp]"""
import sys, bpy
bpy.ops.wm.open_mainfile(filepath=sys.argv[1]); sc = bpy.context.scene
sc.render.resolution_x = int(sys.argv[3]) if len(sys.argv) > 3 else 960; sc.render.resolution_y = round(sc.render.resolution_x * 1864 / 2880)
sc.cycles.samples = int(sys.argv[4]) if len(sys.argv) > 4 else 24; sc.render.filepath = sys.argv[2]; bpy.ops.render.render(write_still=True)
