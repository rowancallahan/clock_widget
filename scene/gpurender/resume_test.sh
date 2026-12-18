#!/bin/bash
# Pause/resume test (CPU, tiny): run.sh keys for one key from a built blend, (1) clean, (2) killed during the plate render and rerun.
# Asserts: the rerun completes, leaves no *.part* files; non-image outputs are byte-identical to the clean run, images match to within
# what two uninterrupted runs differ by (Cycles on this scene is not bit-deterministic on CPU: 1 half-float ULP in one pixel without
# denoising, which OIDN spreads to mean 6e-5 / max 0.014 linear). Bound: mean |d| < 5e-4, max < 0.05 (exrdiff.py).
# usage: bash scene/gpurender/resume_test.sh built_final.blend [workdir]   (the blend + its .tx cache: txcache.py)
set -euo pipefail
cd "$(dirname "$0")/../.."
B=$(realpath "$1"); D=$(realpath -m "${2:-scene/out/resume_test}"); rm -rf "$D"; mkdir -p "$D"; PY_=${PY:-$HOME/bpyenv/bin/python}
export W=288 H=186 GPU=0 NP=4 NI=4 MS=4 SS=1 KEYS_LIMIT=1 VIEWPOST=1
$PY_ -c "import bpy,sys; bpy.ops.wm.open_mainfile(filepath='$B'); bpy.ops.file.make_paths_absolute(); bpy.ops.wm.save_as_mainfile(filepath='$D/seed.blend')" > /dev/null   # texture paths absolute: the copies live elsewhere
seed() { mkdir -p "$1/frames"; cp "$D/seed.blend" "$1/frames/0900.part.blend"; }
seed "$D/clean"; O=$D/clean bash scene/gpurender/run.sh keys > "$D/clean.log" 2>&1
seed "$D/resumed"
O=$D/resumed setsid bash scene/gpurender/run.sh keys > "$D/killed.log" 2>&1 & PG=$!
for i in $(seq 600); do pgrep -f "split.py plate .*$D/resumed" > /dev/null && break; sleep 1; done
pgrep -f "split.py plate .*$D/resumed" > /dev/null || { echo "ASSERT: the plate render never started"; exit 1; }
sleep 20; kill -TERM -- -$PG; wait $PG 2>/dev/null || true
pgrep -f "$D/resumed" > /dev/null && { echo "ASSERT: processes survived the kill"; exit 1; }
[ -f "$D/resumed/frames/0900.png" ] && { echo "ASSERT: the frame finished before the kill"; exit 1; }
echo "killed during the plate; rerun"
O=$D/resumed bash scene/gpurender/run.sh keys > "$D/resumed.log" 2>&1
# the seeded build is named .part.blend by run.sh (its build step); everything else must be final
left=$(find "$D/resumed" -name "*.part*" ! -name "0900.part.blend"); [ -z "$left" ] || { echo "ASSERT: left over: $left"; exit 1; }
n=0; same=0; for f in $(cd "$D/clean" && find . -type f ! -name "*.log" ! -name "*.rss" ! -name "*.blend" | sort); do
  n=$((n + 1)); cmp -s "$D/clean/$f" "$D/resumed/$f" && { same=$((same + 1)); continue; }
  case "$f" in *.exr|*.png) $PY_ scene/gpurender/exrdiff.py "$D/clean/$f" "$D/resumed/$f";;
  *) echo "ASSERT: $f differs after resume"; exit 1;; esac; done
[ "$n" -gt 2 ] || { echo "ASSERT: only $n outputs compared"; exit 1; }
echo "resume ok: $n outputs ($same byte-identical, the rest within rerun noise), no *.part files"
