# GPU run: rent, render, download

One-time render of the study (8 key frames, live-clock sprites, the day movie). Every command runs from `~/clock_widget`.
Every step resumes: if anything stops, rerun the same command.

## 1. Rent

| | minimum | recommended |
|---|---|---|
| GPU | NVIDIA with OptiX, **≥ 48 GB VRAM** | RTX A6000 48 GB (cheapest), L40S or RTX 6000 Ada (faster: newer RT cores) |
| RAM | **≥ 50 GB** | 64 GB |
| disk | **≥ 100 GB**, kept across pauses | 150 GB |
| OS | Ubuntu 22.04/24.04 with the NVIDIA driver installed (`nvidia-smi` works) | |

A100 / H100 also work but have no RT cores: Cycles runs slower than on an A6000; preflight measures the real rate.
With < 48 GB VRAM, preflight warns and only passes if the measured peak is under 85 %.

## 2. Install

```bash
git clone https://github.com/rowancallahan/clock_widget ~/clock_widget    # private repo: use a token or deploy key
cd ~/clock_widget && git checkout scene-layout
BRANCH=scene-layout bash scene/gpurender/setup.sh
```
`setup.sh` installs the apt libraries, `uv`, Python 3.13 and `bpy==5.3.1 numpy pillow` into `~/bpyenv` (check the
`uv pip install` line of `setup.sh` for the current list), asserts that Cycles sees the GPU and that ≥ 30 GB disk is free.

## 3. Preflight (≈ 1 h): go / no-go

```bash
BUDGET_H=5 bash scene/gpurender/run.sh preflight 2>&1 | tee preflight.log
```
`BUDGET_H` = GPU-hours for the movie. For a 10 h rental use `BUDGET_H=8` (keys, sprites, verify and slack need the rest).

It builds the final scene (~30 min, downloads ~2 GB of textures the first time), then renders test images. Read these lines:

| printed | meaning | go if |
|---|---|---|
| `osl_parity.py gpu` | the OSL hill shader on OptiX matches the CPU | passes. **Fails** → rerun everything with `POLISH_OSL=0` in front of every command (node version, same look) |
| `texture cache on this device: ... streams .tx tiles` / `loads textures WHOLE` | whether the GPU streams texture tiles | either; if WHOLE, the VRAM line decides |
| `host RAM: peak RSS X GB of Y GB` | peak memory of one render | under 85 % (asserted) |
| `VRAM (...): ... at full size ~X GB = N %` | GPU memory at the final size | under 85 % (asserted); `WARNING` under 48 GB |
| `test renders: plate N % of the wall time` | where the time goes | ~50 % or more is normal |
| `this GPU (...): plate S s/frame ... -> whole plan H GPU-h` | projected movie time | `H` ≤ `BUDGET_H` |
| `preflight ok` | all asserts passed, `scene/out/budget.json` written (samples per frame) | — |

A render that fills VRAM stops with `FATAL: VRAM full`: rent a bigger GPU (or `ALLOW_HOST_MEM=1` to accept a ~10x slower run).

## 4. Render (in order)

```bash
bash scene/gpurender/run.sh keys      # 8 key times of day        ~2-3 h (one final build per key, ~30 min each, + renders)
bash scene/gpurender/run.sh sprites   # live clock hands/pendulum ~1 h
bash scene/gpurender/run.sh movie     # the day movie             BUDGET_H + ~1 h (build, frames.json, compose, encode)
bash scene/gpurender/run.sh verify    # every expected output exists with the right size   ~1 min
bash scene/gpurender/run.sh all       # (re)packs frames + web into ~/study_render.tgz (keys/sprites are skipped when done)
```
Use `tmux` (or `nohup ... &`) so a dropped SSH session doesn't stop the run. Progress: `tail -f scene/out/gpu/progress.log`.

## 5. Pause / resume

The disk must persist across a pause (repo, `scene/cache`, `scene/out`). After resuming, rerun the same command:
finished outputs are skipped, half-written `*.part` files are redone. If the provider does **not** keep the disk,
download `scene/out` first (below).

## 6. Download

```bash
# on your laptop; <user>@<host> and <port> from the provider's console
rsync -avP -e "ssh -p <port>" <user>@<host>:clock_widget/scene/out/gpu/ ./gpu_out/        # all outputs ($O), resumable
scp -P <port> <user>@<host>:study_render.tgz .                                            # the packed frames + web
```
Or on the box: `S3_URI=s3://<bucket>/study_render.tgz bash scene/gpurender/run.sh upload`.

Then, on your Mac (needs only Apple's command line tools: `xcode-select --install`), from a checkout of this repo:
```bash
bash mac/install.sh ~/Downloads/study_render.tgz   # asserts the web build, installs ~/Applications/Clock.app (started) + ~/Library/Screen Savers/Clock.saver
```
It prints the remaining steps: pick "Clock" in System Settings > Screen Saver, put your iCal address in `~/Clock/ical.txt`, optionally Start at login.

## 7. If something fails

Send back:
```bash
tail -n 50 scene/out/gpu/progress.log; nvidia-smi; free -g; df -h ~
```
plus the error lines of the failing command (the last screenful of its output, or of `preflight.log`), and the command you ran.
