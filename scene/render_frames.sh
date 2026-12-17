#!/bin/bash
# Render keyframes FIRST..LAST (1-based) of the 102 frames with sun elevation > -8 deg.
# usage: scene/render_frames.sh FIRST LAST [SAMPLES] [WIDTH] [HEIGHT]
# Env: PY = python with bpy (default python3). Output: scene/out/frames/HHMM.png
set -euo pipefail
cd "$(dirname "$0")/.."
FIRST=$1; LAST=$2; N=${3:-128}; W=${4:-2560}; H=${5:-1600}
PY=${PY:-python3}
mkdir -p scene/out/frames
awk -F, 'NR>1 && $2>-8 {print $1}' docs/sun_langhe_2026-07-15.csv | sed -n "${FIRST},${LAST}p" | while read -r T; do
  F=scene/out/frames/${T/:/}
  [ -f "$F.png" ] && continue
  $PY scene/build.py --time "$T" --quality final --clouds 1 --no-render --out "$F.png"
  $PY scene/render_blend.py "$F.blend" "$F.png" "$N" "$W" "$H"
  rm "$F.blend"
  echo "done $T"
done
