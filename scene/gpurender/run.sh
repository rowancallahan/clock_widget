#!/bin/bash
# usage (on the GPU machine, from ~/clock_widget):
#   bash scene/gpurender/run.sh preflight   # checks + 1 test render + time estimate. Do this first.
#   bash scene/gpurender/run.sh keys        # 8 key times of day: exterior plate + interior + matte -> composite PNG, relight EXR passes
#   bash scene/gpurender/run.sh sprites     # live clock layers (base + 184 hand/pendulum crops) at 15:00
#   bash scene/gpurender/run.sh all         # keys + sprites + verify + tarball
#   bash scene/gpurender/run.sh day         # every 10 min while the sun is up (102 frames; hours)
#   bash scene/gpurender/run.sh verify      # assert every expected output exists with the right size
#   bash scene/gpurender/run.sh upload      # S3_URI=s3://bucket/key.tgz -> aws s3 cp; otherwise prints the scp command
# Env: NP/NI/MS/SS plate/interior/matte spp and plate supersampling (default: scene/out/budget.json written by preflight), EXT=a,b,c exterior modules, N=sprites spp base, W=2880 H=1864, GPU=1 (0 = CPU), LAYOUT=headon2, CAM_POSE (default = approved pose in build.py),
#      KEYS_LIMIT=8 (render only the first k key times), O=scene/out/gpu, S3_URI.
# Resumable: finished frames and sprite crops are skipped; progress is appended to $O/progress.log.
# CPU dry run: W=288 H=186 GPU=0 N=4 KEYS_LIMIT=1 bash scene/gpurender/run.sh all
set -euo pipefail
cd "$(dirname "$0")/../.."
PY=${PY:-$HOME/bpyenv/bin/python}; N=${N:-${2:-1024}}; W=${W:-2880}; H=${H:-1864}; O=${O:-scene/out/gpu}
# spp split from preflight (95 % of the GPU time on the plate); NP/NI/MS/SS env override it
BJ=${BUDGET_JSON:-scene/out/budget.json}
if [ -z "${NP:-}" ] && [ -f "$BJ" ]; then eval "$($PY -c "import json;d=json.load(open('$BJ'));print(' '.join(f'{k}={v}' for k,v in d.items()))")"; fi
export GPU=${GPU:-1} LAYOUT=${LAYOUT:-headon2} N W H O
assert() { [ "$1" = "$2" ] || { echo "ASSERT: $3 (got '$1', want '$2')"; exit 1; }; }
assert "$LAYOUT" headon2 "LAYOUT must be headon2 (approved)"
[ "$1" = preflight ] || [ "$1" = verify ] || [ "$1" = upload ] || [ "$1" = sprites ] || { [ -n "${NP:-}" ] && [ -n "${NI:-}" ]; } || { echo "ASSERT: no NP/NI (run preflight first, or set NP, NI)"; exit 1; }
SS=${SS:-2}; MS=${MS:-64}
mkdir -p $O/frames; LOG=$O/progress.log; T0=$(date +%s)
log() { echo "$(date +%T) $*" | tee -a $LOG; }
# $1=done $2=total $3=label: ETA from the average of frames rendered in this invocation
eta() { local e=$(( $(date +%s) - T0 )) d=$1 t=$2
  log "[$d/$t] $3 | elapsed $((e/60))m | ETA $(( d > 0 ? e*(t-d)/d/60 : 0 ))m"; }
KEYS=(09:00 11:00 13:00 15:00 17:00 19:00 20:30 21:00); KEYS=("${KEYS[@]:0:${KEYS_LIMIT:-8}}")
frame() {  # $1 = HH:MM. Split render: exterior plate (95 % of the GPU time) + interior + matte -> composite
  local K=${1/:/} F=$O/frames/${1/:/}; local P=$O/parts/$K
  [ -f "$F.png" ] && [ -f "$F.exr" ] && { log "skip $1 (done)"; return; }
  mkdir -p $O/parts
  [ -f "$F.part.blend" ] || EXT_QUALITY=final $PY scene/build.py --time "$1" --quality final --clouds 1 --atmos --ext "${EXT:-}" --no-render --out "$F.part.png"
  local t0=$(date +%s)
  [ -f $P.plate.exr ] || { $PY scene/gpurender/split.py plate "$F.part.blend" $P.plate.part.exr $NP $W $H $SS && mv $P.plate.part.exr $P.plate.exr; }
  local t1=$(date +%s)
  [ -f $P.matte.exr ] || { $PY scene/gpurender/split.py matte "$F.part.blend" $P.matte.part.exr $MS $W $H && mv $P.matte.part.exr $P.matte.exr; }
  [ -f $P.interior.exr ] || { $PY scene/gpurender/split.py interior "$F.part.blend" $P.interior.part.exr $NI $W $H \
      && mv $P.interior.part_beauty.exr $P.interior_beauty.exr && mv $P.interior.part.exr $P.interior.exr; }
  local t2=$(date +%s)
  log "$1 plate $((t1-t0))s interior+matte $((t2-t1))s (plate share $(( 100*(t1-t0)/(t2-t0) ))%)"
  $PY scene/gpurender/composite.py "$F.part.blend" $P.plate.exr $P.interior_beauty.exr $P.matte.exr "$F.part.png" "$P.beauty.exr"
  cp $P.interior.exr "$F.part.exr"; mv "$F.part.exr" "$F.exr"; mv "$F.part.png" "$F.png"; rm "$F.part.blend"   # png last: its presence means the frame is complete
}
frames() { local i=0 T; for T in "$@"; do frame $T; i=$((i+1)); eta $i $# "frame $T"; done; }
case $1 in
  preflight) $PY scene/gpurender/preflight.py ;;
  keys) frames "${KEYS[@]}" ;;
  day) frames $(awk -F, 'NR>1 && $2>-8 {print $1}' docs/sun_langhe_2026-07-15.csv) ;;
  sprites)
    if [ ! -f $O/sprites.blend ]; then
      $PY scene/build.py --time 15:00 --quality final --clouds 1 --no-render --out $O/sprites.part.png
      $PY scene/gpurender/setres.py $O/sprites.part.blend $W $H; mv $O/sprites.part.blend $O/sprites.blend   # blend appears only when complete
    fi
    mkdir -p $O/sprites; $PY scene/live/sprites.py $O/sprites.blend $O/sprites $((N / 4 > 0 ? N / 4 : 1)) ${QUICK:+quick}
    $PY scene/live/post.py $O/sprites && $PY scene/live/pack.py $O/sprites $O/web ;;
  verify) $PY scene/gpurender/verify.py ;;
  all) bash "$0" keys; bash "$0" sprites; bash "$0" verify
       tar czf ~/study_render.tgz -C $O frames web; ls -lh ~/study_render.tgz; log "all done" ;;
  upload)
    [ -f ~/study_render.tgz ] || { echo "no ~/study_render.tgz; run 'all' first"; exit 1; }
    if [ -n "${S3_URI:-}" ]; then aws s3 cp ~/study_render.tgz "$S3_URI"   # uses the instance role / your configured AWS CLI; no keys handled here
    else echo "run on your laptop:  scp ubuntu@<ip>:study_render.tgz ."; fi ;;
  *) echo "unknown: $1"; exit 1 ;;
esac
