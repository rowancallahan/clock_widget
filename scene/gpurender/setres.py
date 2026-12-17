# Set render resolution in a .blend. usage: python setres.py scene.blend W H
import bpy, sys
bpy.ops.wm.open_mainfile(filepath=sys.argv[1]); S = bpy.context.scene
S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = int(sys.argv[2]), int(sys.argv[3]), 100
bpy.ops.wm.save_mainfile()
