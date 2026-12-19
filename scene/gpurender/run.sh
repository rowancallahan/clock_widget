#!/bin/bash
# BOX: >= 50 GB RAM, >= 48 GB VRAM NVIDIA with OptiX, >= 100 GB disk (assets + .tx cache ~30 GB, movie EXRs ~20 GB, blends; estimate). Recommended: L40S, RTX 6000 Ada or A6000 48 GB (RT cores).
#      A100 40/80 GB and H100 work but have no RT cores (OptiX on CUDA cores: slower Cycles; preflight measures the real rate).
#      < 48 GB VRAM: preflight prints a WARNING and asserts the measured peak is under 85 %. OSL (polish_ext) needs OptiX, never CUDA.
# ORDER: setup.sh -> preflight -> keys -> sprites -> movie -> verify -> upload   (each step resumes; preflight writes scene/out/budget.json)
# PAUSE/RESUME: the instance disk must persist (repo, scene/cache, scene/out); otherwise download $O and scene/out first.
#      After resume, rerun the same command: finished outputs are skipped, *.part files are redone.
# usage (on the GPU machine, from ~/clock_widget):
#   bash scene/gpurender/run.sh preflight   # checks + 1 test render + time estimate. Do this first.
#   bash scene/gpurender/run.sh keys        # 8 key times of day: exterior plate + interior + matte -> composite PNG, relight EXR passes
#   bash scene/gpurender/run.sh sprites     # live layers at 15:00: base + 184 hand/pendulum crops, dial relight per key (DIAL_KEYS, DIAL_N spp), notes ref -> $O/web (the app)
#   bash scene/gpurender/run.sh all         # keys + sprites + verify + tarball
#   bash scene/gpurender/run.sh plan        # frame schedule, spp / hours / $ per GPU (L4, 4090, L40S, A100-40/80, H100, B200; BUDGET_H=5), option B vs A, size estimates
#   bash scene/gpurender/run.sh movie [stage]  # the movie: build once, frames.json, matte, interiors, plates (tiles), compose, post, notes (per-frame ink + repack web/), encode. stage = one of those; default all
#   bash scene/gpurender/run.sh day         # (old) every 10 min while the sun is up, one full split render per frame
#   bash scene/gpurender/run.sh verify      # assert every expected output exists with the right size
#   bash scene/gpurender/run.sh upload      # tarball of frames + web (movie and notes ink included), verify, then S3_URI=s3://bucket/key.tgz -> aws s3 cp; otherwise prints the scp command
# Env: BUDGET_H=5 GPU-hours for the one-time render (preflight turns it into spp per frame), SCHED=B|A, TILES=3x2, NP/NI/MS/SS plate/interior/matte spp and plate supersampling (default: scene/out/budget.json written by preflight), EXT=a,b,c exterior modules, N=sprites spp base, W=2880 H=1864, GPU=1 (0 = CPU), LAYOUT=headon2, CAM_POSE (default = approved pose in build.py), TXCACHE=dir of the Cycles .tx texture cache (default scene/cache/tx, filled by txcache.py after each build), MEMCUT=0 skips the render-memory pass (scene/memcut.py; A/B only),
#      KEYS_LIMIT=8 (render only the first k key times), O=scene/out/gpu, S3_URI, VIEWPOST=1 (0: old compositor post for keys/sprites/movie).
# Resumable: finished frames and sprite crops are skipped; progress is appended to $O/progress.log.
# CPU dry run: W=288 H=186 GPU=0 N=4 NP=4 NI=4 MS=4 SS=1 KEYS_LIMIT=1 bash scene/gpurender/run.sh all
set -euo pipefail
cd "$(dirname "$0")/../.."
PY=${PY:-$HOME/bpyenv/bin/python}; N=${N:-${2:-1024}}; W=${W:-2880}; H=${H:-1864}; O=${O:-scene/out/gpu}
# spp split from preflight (95 % of the GPU time on the plate); NP/NI/MS/SS env override it
BJ=${BUDGET_JSON:-scene/out/budget.json}
if [ -z "${NP:-}" ] && [ -f "$BJ" ]; then eval "$($PY -c "import json;d=json.load(open('$BJ'));print(' '.join(f'{k}={v}' for k,v in d.items()))")"; fi
export GPU=${GPU:-1} INT_QUALITY=${INT_QUALITY:-final} LAYOUT=${LAYOUT:-headon2} NOTE_TEXT=${NOTE_TEXT:-0} DIAL_EVENTS=${DIAL_EVENTS:-0} N W H O   # NOTE_TEXT=0: blank notes, the app overlays the live to-dos; DIAL_EVENTS=0: no event wedges on the dial (build.py, scene-app-live), the app draws them
assert() { [ "$1" = "$2" ] || { echo "ASSERT: $3 (got '$1', want '$2')"; exit 1; }; }
assert "$LAYOUT" headon2 "LAYOUT must be headon2 (approved)"
[ "$1" = preflight ] || [ "$1" = plan ] || [ "$1" = verify ] || [ "$1" = movie-verify ] || [ "$1" = upload ] || [ "$1" = sprites ] || { [ -n "${NP:-}" ] && [ -n "${NI:-}" ]; } || { echo "ASSERT: no NP/NI (run preflight first, or set NP, NI)"; exit 1; }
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
  [ -f "$F.part.blend" ] || { EXT_QUALITY=final $PY scene/build.py --time "$1" --quality final --clouds 1 --approved --no-render --out "$F.part.png"; $PY scene/gpurender/txcache.py "$F.part.blend"; }
  local t0=$(date +%s)
  if [ ! -f $P.plate.exr ]; then $PY scene/gpurender/split.py plate "$F.part.blend" $P.plate.part.exr $NP $W $H $SS; mv $P.plate.part.exr $P.plate.exr; fi   # plain statements: set -e ignores failures left of &&
  local t1=$(date +%s)
  if [ ! -f $P.matte.exr ]; then $PY scene/gpurender/split.py matte "$F.part.blend" $P.matte.part.exr $MS $W $H; mv $P.matte.part.exr $P.matte.exr; fi
  if [ ! -f $P.interior.exr ]; then $PY scene/gpurender/split.py interior "$F.part.blend" $P.interior.part.exr $NI $W $H
    mv $P.interior.part_beauty.exr $P.interior_beauty.exr; mv $P.interior.part.exr $P.interior.exr; fi
  local t2=$(date +%s)
  log "$1 plate $((t1-t0))s interior+matte $((t2-t1))s (plate share $(( 100*(t1-t0)/(t2-t0) ))%)"
  $PY scene/gpurender/composite.py "$F.part.blend" $P.plate.exr $P.interior_beauty.exr $P.matte.exr "$F.part.png" "$P.beauty.exr"
  cp $P.interior.exr "$F.part.exr"; mv "$F.part.exr" "$F.exr"; mv "$F.part.png" "$F.png"; rm "$F.part.blend"   # png last: its presence means the frame is complete
}
frames() { local i=0 T; for T in "$@"; do frame $T; i=$((i+1)); eta $i $# "frame $T"; done; }
case $1 in
  preflight) $PY scene/gpurender/preflight.py ;;
  plan) $PY scene/gpurender/schedule.py ${BUDGET_H:-5} ;;
  movie)  # one built scene (time of day changed in place), fixed seeds, every stage resumable (.part files, per-tile checkpoints)
    MV=$O/movie; mkdir -p $MV; export W H SS NP NI MS TILES=${TILES:-3x2} SCHED=${SCHED:-B}
    if [ ! -f $MV/base.blend ]; then
      EXT_QUALITY=final $PY scene/build.py --time 15:00 --quality final --clouds 1 --approved --no-render --out $MV/base.part.png
      $PY scene/check_dims.py $MV/base.part.blend
      $PY scene/gpurender/gate.py $MV/base.part.blend    # quality gate hook: after build + check_dims, before any timing/rendering
      $PY scene/gpurender/txcache.py $MV/base.part.blend
      mv $MV/base.part.blend $MV/base.blend
    fi
    log "movie plan: schedule $SCHED, plate $NP spp (SS=$SS, $TILES tiles), interior $NI spp, matte $MS spp, budget ${BUDGET_H:-5} GPU-h (from preflight; run.sh plan prints the $ for L4 / 4090)"
    ST=${2:-all}; mst() { [ "$ST" = all ] || [ "$ST" = "$1" ]; }
    mst frames && $PY scene/gpurender/framesjson.py $MV/base.blend $MV
    for s in matte interiors plates compose post; do mst $s && { log "movie stage $s"; $PY scene/gpurender/movie.py $s $MV/base.blend $MV 2>&1 | tee -a $LOG; test ${PIPESTATUS[0]} -eq 0; }; done
    if mst notes; then   # notes ink per movie frame (needs the frames' EXRs, so after post): notes_ref resumes its sprite-stage crops (no render), then repack the app
      [ -f $O/sprites.blend ] && [ -f $O/sprites/live_geo.json ] || { echo "ASSERT: run sprites before the movie (notes ink per frame)"; exit 1; }
      log "movie stage notes"; $PY scene/live/notes_ref.py $O/sprites.blend $O/sprites 1 $MV; $PY scene/live/pack.py $O/sprites $O/web $MV
    fi
    mst encode && $PY scene/gpurender/encode.py $MV
    log "movie $ST done" ;;
  movie-verify) MOVIE=1 $PY scene/gpurender/verify.py ;;
  keys) frames "${KEYS[@]}" ;;
  day) frames $(awk -F, 'NR>1 && $2>-8 {print $1}' docs/sun_langhe_2026-07-19.csv) ;;
  sprites)
    if [ ! -f $O/sprites.blend ]; then
      $PY scene/build.py --time 15:00 --quality final --clouds 1 --approved --no-render --out $O/sprites.part.png
      $PY scene/gpurender/setres.py $O/sprites.part.blend $W $H; $PY scene/gpurender/txcache.py $O/sprites.part.blend; mv $O/sprites.part.blend $O/sprites.blend   # blend appears only when complete
    fi
    mkdir -p $O/sprites; $PY scene/live/sprites.py $O/sprites.blend $O/sprites $((N / 4 > 0 ? N / 4 : 1)) ${QUICK:+quick}
    [ "${VIEWPOST:-1}" = 0 ] || $PY scene/live/viewpost_sprites.py $O/sprites.blend $O/sprites   # EXR -> the app's viewing post (asserts crop == full frame)
    $PY scene/live/post.py $O/sprites
    for K in ${SPRITE_KEYS:-${DIAL_KEYS:-${KEYS[@]}}}; do   # the same 184 crops lit at each light key (lamp at dusk/night), blended by the app like the dial
      [ "$K" = 15:00 ] && continue; KD=$O/sprites_k/${K/:/}; mkdir -p $KD
      SPRITE_KEY=$K $PY scene/live/sprites.py $O/sprites.blend $KD $((N / 4 > 0 ? N / 4 : 1)) ${QUICK:+quick}
      $PY scene/live/viewpost_sprites.py $O/sprites.blend $KD; $PY scene/live/post.py $KD
    done
    $PY scene/live/geo_live.py $O/sprites.blend $O/sprites                       # pivots, plane homographies, dial box, note meshes
    $PY scene/live/dial.py $O/sprites.blend $O/sprites ${DIAL_N:-$N} ${DIAL_KEYS:-${KEYS[@]}}   # dial relight layers per key (+ the sample-sector test render)
    $PY scene/live/dial_post.py $O/sprites                                       # -> dial.js (+ LUT), asserts composite vs the real sector render
    $PY scene/live/notes_ref.py $O/sprites.blend $O/sprites $((N / 4 > 0 ? N / 4 : 1))   # NOTE_TEXT=1 board crop (test reference) + ink colours
    $PY scene/live/pack.py $O/sprites $O/web ;;
  verify) $PY scene/gpurender/verify.py ;;
  all) bash "$0" keys; bash "$0" sprites
       tar czf ~/study_render.tgz -C $O frames web; bash "$0" verify; ls -lh ~/study_render.tgz; log "all done" ;;
  upload)
    tar czf ~/study_render.tgz -C $O frames web; bash "$0" verify   # fresh tarball (after the movie: its frames + per-frame notes ink in web/), checked by verify
    if [ -n "${S3_URI:-}" ]; then aws s3 cp ~/study_render.tgz "$S3_URI"   # uses the instance role / your configured AWS CLI; no keys handled here
    else echo "run on your laptop:  scp ubuntu@<ip>:study_render.tgz ."; fi ;;
  *) echo "unknown: $1"; exit 1 ;;
esac
