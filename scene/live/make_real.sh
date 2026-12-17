#!/bin/sh
# Real-scene sprite bundle + relight crops for the web player (LAYOUT=headon2, 1440x932, 20:30), CPU, low spp.
# usage: sh make_real.sh workdir packdir [sprite_spp] [exr_spp]      (needs bpy==5.3.1 numpy pillow OpenEXR; network for Poly Haven assets)
set -e; D=$(cd "$(dirname "$0")" && pwd); R="$D/.."; W=$1; P=$2; SPP=${3:-16}; EXR=${4:-64}; mkdir -p "$W/sprites" "$W/relight"
[ -f "$W/scene.blend" ] || LAYOUT=headon2 RES_W=1440 python "$R/build.py" --time 20:30 --samples $SPP --no-render --out "$W/scene.png"
[ -f "$W/blank.blend" ] || python "$R/relight/blend_tools.py" blank "$W/scene.blend" "$W/blank.blend"   # no sample to-dos, no sample dial glaze: the player writes those
[ -f "$W/sprites/meta.json" ] || { python "$D/sprites.py" "$W/blank.blend" "$W/sprites" $SPP && python "$D/post.py" "$W/sprites"; }
[ -f "$W/base.exr" ] || HIDE_MOVING=1 PASSES=1 python "$R/render_blend.py" "$W/blank.blend" "$W/base.png" $EXR 1440 932
[ -f "$W/geo.json" ] || python "$R/relight/geo.py" "$W/blank.blend" 1440 932 "$W/geo.json"
[ -f "$W/tone.json" ] || python "$R/relight/crops.py" tone "$W/blank.blend" "$W/tone.json"
python "$R/relight/crops.py" export "$W/geo.json" "$W/tone.json" "$W/sprites/relight" 20:30 20:30="$W/base.exr"
python "$D/pack.py" "$W/sprites" "$P"
