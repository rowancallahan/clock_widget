#!/bin/bash
# The live-app suite in one command: build the sprite set (run.sh sprites), then the browser test and the measurements.
# usage: PY=<python with bpy> bash scene/live/suite.sh [--contrast-only] OUTDIR W H [KEYS]     e.g.  bash scene/live/suite.sh scene/out/d2 1440 932 "12:00 20:30 23:30"
#   --contrast-only (the dial iteration loop, ~30-40 min at 1440 on 4 cores): only the hour/minute/second sprite angles shown at CONTRAST_TIMES
#   (default 08:50 03:00), at 15:00 and each KEY; dial relight at DIAL_N=128; then only the hand-contrast shots and check.
#   SPRITE_EXTRA (with --contrast-only): more SPRITE_ONLY entries, e.g. all 16 pendulum angles for TEST_ONLY=composite shots.
#   KEYS: light keys for the dial relight AND the clock sprites (besides the 15:00 build), also the times of the hand-contrast check
#   and of the per-key notes ink test (notes_keys.py renders the board at each key, +2 renders per key).
#   W >= 1440 for the accuracy checks (hands, pendulum, sectors, notes, contrast); the 288 build checks only the movie and .ics paths.
#   N (default 32) sets the spp (sprites N/4, dial layers DIAL_N, default 256). CPU ~ 2-3 h at 1440 with 3 keys; reruns resume.
set -euo pipefail
cd "$(dirname "$0")/../.."
QUICK_C=0; [ "${1:-}" = --contrast-only ] && { QUICK_C=1; shift; }
O=$1; W=$2; H=$3; KEYS=${4:-}; CT=${CONTRAST_TIMES:-08:50 03:00}
if [ $QUICK_C = 1 ]; then   # sprite angle indices the app picks at those times (nearest sprite: hour 7.5 deg, minute 6 deg, second 6 deg steps)
  export SPRITE_ONLY=$(python3 -c "
import sys; t = [tuple(map(int, x.split(':'))) for x in sys.argv[1:]]
h = sorted({round(((a % 12) + b / 60) * 30 / 7.5) % 48 for a, b in t}); m = sorted({round(b * 6 / 6) % 60 for a, b in t})
print(f\"hour={','.join(map(str, h))} minute={','.join(map(str, m))} second=0\")" $CT)
  [ -z "${SPRITE_EXTRA:-}" ] || SPRITE_ONLY="$SPRITE_ONLY $SPRITE_EXTRA"   # e.g. SPRITE_EXTRA="pendulum=0,1,...,15" for the app composite shots (test_app.js TEST_ONLY=composite)
  DIAL_N=${DIAL_N:-128}; echo "contrast-only: SPRITE_ONLY=$SPRITE_ONLY DIAL_N=$DIAL_N at $CT"
fi
for i in 1 2 3 4 5 6; do   # sprites.py can be OOM-killed at 1440 on 16 GB; every stage resumes
  O=$O W=$W H=$H GPU=${GPU:-0} N=${N:-32} DIAL_N=${DIAL_N:-256} KEYS_LIMIT=1 DIAL_KEYS="15:00 $KEYS" SPRITE_KEYS="$KEYS" \
    bash scene/gpurender/run.sh sprites && break
  [ $i -lt 6 ] || { echo "ASSERT: run.sh sprites failed 6 times"; exit 1; }
done
if [ $QUICK_C = 1 ]; then
  rm -rf $O/shots_contrast; CONTRAST_TIMES="$CT" TEST_ONLY=contrast node scene/live/test_app.js $O/web $O/shots_contrast
  ONLY=contrast python3 scene/live/test_measure.py $O/web $O/shots_contrast | tee $O/test_contrast.txt
else
  CONTRAST_TIMES="$CT" node scene/live/test_app.js $O/web $O/shots cpu
  python3 scene/live/test_measure.py $O/web $O/shots | tee $O/test_measure.txt
  if [ -n "$KEYS" ]; then   # notes ink per light key: the board rendered at each key -> a test movie -> per-frame ink (notes_ref) -> app vs render
    NK=$O/sprites/notes_k; SPP=$(( ${N:-32} / 4 > 0 ? ${N:-32} / 4 : 1 ))
    $PY scene/live/notes_keys.py $O/sprites.blend $O/sprites $SPP $NK 15:00 $KEYS
    $PY scene/live/notes_night.py $O/sprites $NK $O/movie_night
    $PY scene/live/notes_ref.py $O/sprites.blend $O/sprites $SPP $O/movie_night && python3 scene/live/pack.py $O/sprites $O/web_night $O/movie_night
    rm -rf $O/shots_night; NOTES_TIMES="15:00 $KEYS" TEST_ONLY=notesnight node scene/live/test_app.js $O/web_night $O/shots_night
    python3 scene/live/test_notes_night.py $O/web_night $O/shots_night $O/sprites $NK $O/movie_night | tee $O/test_notes_night.txt
  fi
fi
