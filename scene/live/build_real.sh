#!/bin/sh
# Real-scene pack for the web app (needs bpy==5.3.1, OpenEXR, numpy, pillow; ~15 min on 4 cores at these settings).
# usage: sh build_real.sh outdir      -> outdir/pack (static folder: python3 -m http.server -d outdir/pack)
set -e; S=$(cd "$(dirname "$0")/.." && pwd); O=${1:?outdir}; mkdir -p "$O/rl" "$O/sp"; cd "$S"
LAYOUT=headon2 RES_W=1440 RES_H=932 python3 build.py --time 20:30 --quality draft --no-render --out "$O/real.png"
python3 relight/blend_tools.py blank "$O/real.blend" "$O/blank.blend"          # base layer = no glaze, blank notes
python3 - "$O" <<'PY'
import bpy, sys; o = sys.argv[1]; bpy.ops.wm.open_mainfile(filepath=f"{o}/blank.blend")
for n in ["Clock_Pendulum", "Clock_HourHand", "Clock_MinuteHand", "Clock_SecondHand"]: bpy.data.objects[n].hide_render = True
bpy.ops.wm.save_as_mainfile(filepath=f"{o}/blank_nomov.blend")
PY
python3 relight/geo.py "$O/blank.blend" 1440 932 "$O/rl/geo.json"
python3 relight/crops.py tone "$O/blank.blend" "$O/rl/tone.json"
PASSES=1 python3 render_blend.py "$O/blank_nomov.blend" "$O/rl/base.png" 48 1440 932
python3 relight/crops.py export "$O/rl/geo.json" "$O/rl/tone.json" "$O/sp/relight" 20:30 "20:30=$O/rl/base.exr"
python3 live/sprites.py "$O/blank.blend" "$O/sp" 16 quick     # drop "quick" for all 184 angles
python3 live/post.py "$O/sp"; python3 live/pack.py "$O/sp" "$O/pack"
