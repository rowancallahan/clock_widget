#!/bin/bash
# The live-app suite in one command: build the sprite set (run.sh sprites), then the browser test and the measurements.
# usage: PY=<python with bpy> bash scene/live/suite.sh OUTDIR W H [KEYS]     e.g.  bash scene/live/suite.sh scene/out/d2 1440 932 "12:00 20:30 23:30"
#   KEYS: light keys for the dial relight AND the clock sprites (besides the 15:00 build), also the times of the hand-contrast check.
#   W >= 1440 for the accuracy checks (hands, pendulum, sectors, notes, contrast); the 288 build checks only the movie and .ics paths.
#   N (default 32) sets the spp (sprites N/4, dial layers DIAL_N, default 256). CPU ~ 2-3 h at 1440 with 3 keys; reruns resume.
set -euo pipefail
cd "$(dirname "$0")/../.."
O=$1; W=$2; H=$3; KEYS=${4:-}
for i in 1 2 3 4 5 6; do   # sprites.py can be OOM-killed at 1440 on 16 GB; every stage resumes
  O=$O W=$W H=$H GPU=${GPU:-0} N=${N:-32} DIAL_N=${DIAL_N:-256} KEYS_LIMIT=1 DIAL_KEYS="15:00 $KEYS" SPRITE_KEYS="$KEYS" \
    bash scene/gpurender/run.sh sprites && break
  [ $i -lt 6 ] || { echo "ASSERT: run.sh sprites failed 6 times"; exit 1; }
done
CONTRAST_TIMES="${KEYS:-08:50 03:00}" node scene/live/test_app.js $O/web $O/shots cpu
python3 scene/live/test_measure.py $O/web $O/shots | tee $O/test_measure.txt
