#!/bin/bash
# usage (on the GPU machine, from ~/clock_widget):
#   bash scene/gpurender/run.sh preflight          # 2-5 min: checks + time estimate. Do this first.
#   bash scene/gpurender/run.sh keys [SAMPLES]     # 8 key times of day, 2880x1864, beauty PNG + relight EXR passes
#   bash scene/gpurender/run.sh sprites [SAMPLES]  # live clock layers (base + 184 hand/pendulum crops) at 15:00
#   bash scene/gpurender/run.sh all [SAMPLES]      # keys + sprites, then a tarball to download
#   bash scene/gpurender/run.sh day [SAMPLES]      # every 10 min while the sun is up (102 frames; hours)
# Env passes through to build.py: LAYOUT=headon, CAM_POSE=...
set -euo pipefail
cd "$(dirname "$0")/../.."
PY=${PY:-$HOME/bpyenv/bin/python}; N=${2:-1024}; W=${W:-2880}; H=${H:-1864}; O=${O:-scene/out/gpu}
export GPU=${GPU:-1}; mkdir -p $O
frame() {  # $1 = HH:MM
  local F=$O/frames/${1/:/}; mkdir -p $O/frames; [ -f "$F.png" ] && return
  $PY scene/build.py --time "$1" --quality final --clouds 1 --atmos --no-render --out "$F.png"
  PASSES=1 $PY scene/render_blend.py "$F.blend" "$F.png" "$N" $W $H; rm "$F.blend"; echo "frame $1 done"
}
case $1 in
  preflight) $PY scene/gpurender/preflight.py ;;
  keys) for T in 09:00 11:00 13:00 15:00 17:00 19:00 20:30 21:00; do frame $T; done ;;
  day) awk -F, 'NR>1 && $2>-8 {print $1}' docs/sun_langhe_2026-07-15.csv | while read -r T; do frame "$T"; done ;;
  sprites)
    $PY scene/build.py --time 15:00 --quality final --clouds 1 --no-render --out $O/sprites.png
    $PY - "$O/sprites.blend" "$W" "$H" <<'P'
import bpy, sys; bpy.ops.wm.open_mainfile(filepath=sys.argv[1]); S = bpy.context.scene
S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = int(sys.argv[2]), int(sys.argv[3]), 100
bpy.ops.wm.save_mainfile()
P
    mkdir -p $O/sprites; $PY scene/live/sprites.py $O/sprites.blend $O/sprites $((N / 4))
    $PY scene/live/post.py $O/sprites && $PY scene/live/pack.py $O/sprites $O/web ;;
  all) bash "$0" keys "$N"; bash "$0" sprites "$N"; tar czf ~/study_render.tgz -C $O frames web; ls -lh ~/study_render.tgz ;;
  *) echo "unknown: $1"; exit 1 ;;
esac
