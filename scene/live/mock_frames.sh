#!/bin/sh
# Mock time-indexed background movie for the player: a few tiny CPU renders (LAYOUT=headon2, 720 px wide) + frames.json
# (time -> file, sun az/el, beam polygon, overlay masks). The real set (one frame per minute while the sun is low) comes from scene-gpu-plate2.
# Hands and pendulum are hidden (they are the live sprite layers).
# usage: sh mock_frames.sh workdir outdir [HH:MM ...]      needs bpy; the overlay masks are those of the 1440 px relight crops (relight/<region>_mask.png), shared by all frames here
# env: FW=frame width (720; height keeps 1440:932), EXT=exterior modules for build.py --ext (e.g. meadow,vineyard),
#      LOOPS=1 -> also bake web/loops.js masks (scene/loops_bake.py): s_HHMM.png per frame, loops_mask.png/.json from the first frame
set -e; D=$(cd "$(dirname "$0")" && pwd); W=$1; O=$2; shift 2; TIMES=${*:-"17:30 19:00 20:00 20:30"}; mkdir -p "$W" "$O"
FW=${FW:-720}; FH=$((FW * 932 / 1440)); [ $((FW * 932 % 1440)) -eq 0 ] || { echo "FW must keep 1440:932 exactly"; exit 1; }
for T in $TIMES; do N=$(echo $T | tr -d :)
  [ -f "$W/f_$N.blend" ] || LAYOUT=headon2 RES_W=$FW python "$D/../build.py" --time $T --samples 8 --no-render ${EXT:+--ext $EXT} --out "$W/f_$N.png"
  [ -f "$W/b_$N.blend" ] || python "$D/../relight/blend_tools.py" blank "$W/f_$N.blend" "$W/b_$N.blend"   # blank notes and dial: the player writes those
  [ -f "$W/f_$N.png" ] || HIDE_MOVING=1 python "$D/../render_blend.py" "$W/b_$N.blend" "$W/f_$N.png" 8 $FW $FH
  if [ "$LOOPS" = 1 ]; then
    [ -f "$W/l_${N}_sun.png" ] || LAYOUT=headon2 python "$D/../loops_bake.py" "$W/f_$N.blend" "$W/l_${N}_loops.png"
    cp "$W/l_${N}_sun.png" "$O/s_$N.png"
    [ -f "$O/loops_mask.png" ] || { cp "$W/l_${N}_loops.png" "$O/loops_mask.png"; cp "$W/l_${N}_loops.json" "$O/loops_mask.json"; }
  fi
  python "$D/frame_meta.py" "$W/f_$N.blend" "$W/f_$N.json"
  python -c "from PIL import Image; Image.open('$W/f_$N.png').convert('RGB').save('$O/f_$N.jpg', quality=88)"
done
python "$D/manifest.py" "$W" "$O" $TIMES
