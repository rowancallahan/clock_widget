# Full-quality GPU render

One run makes everything the live wallpaper needs. Later changes don't need another render:
- **Beauty frames:** 2880×1864 (15" MacBook Air), 8 times of day, 1024 samples. Each is a PNG plus a multilayer EXR with relight passes: diffuse/glossy colour, direct and indirect light, normal, depth and Cryptomatte object IDs. Recolouring the dial sectors, notes or book spines later is pixel maths on those passes: `new = beauty + light × (new_albedo − old_albedo)`.
- **Live clock layers:** the base plus 184 pendulum/hour/minute/second crops at the same resolution, packed for the web player.

Defaults are the approved ones: `LAYOUT=headon2` (run.sh refuses anything else) and the fixed camera `CAM_POSE_DEFAULT` in `scene/build.py`. Don't set `CAM_POSE`.

## GPU support (checked)
The PyPI `bpy==5.3.1` wheel (cp313, manylinux_2_28) contains `kernel_optix*.ptx` and CUDA cubins `kernel_sm_50…sm_120` (sm_86 runs on the L4 and RTX 4090, both sm_89), plus OIDN's CUDA denoiser. No Blender tarball is needed. Python must be 3.13 (setup.sh uses uv). `setup.sh` ends by asserting Cycles sees the GPU.

## Final checklist
1. **Quota (AWS only, do this first):** Service Quotas → EC2 → "Running On-Demand G and VT instances" = 4 vCPUs (g6.xlarge has 4; 8 gives headroom). Approval takes hours to a day. RunPod/Vast need none.
2. **Instance:** `g6.xlarge` (L4 24 GB, 4 vCPU, 16 GB RAM), about $0.80/h on-demand. Alternative: `g5.xlarge` (A10G) about $1.0/h, or RunPod/Vast RTX 4090 about $0.40–0.70/h (Ubuntu + CUDA template, ≥ 16 GB RAM).
3. **AMI:** "Deep Learning Base OSS Nvidia Driver GPU AMI (Ubuntu 22.04)". **Disk:** 60 GB gp3 (setup asserts ≥ 30 GB free; frames ≈ 1–3 GB, textures ≈ 2 GB).
4. **Setup:** `ssh ubuntu@<ip>`, then
   ```
   BRANCH=scene-gpuprep bash <(curl -fsSL https://raw.githubusercontent.com/rowancallahan/clock_widget/scene-gpuprep/scene/gpurender/setup.sh)
   cd ~/clock_widget && bash scene/gpurender/run.sh preflight
   ```
   Open `scene/out/preflight/t.png` (scp it) and check the framing. Read the JSON line: `est_final_frame_min` × 8 ≈ keys time.
5. **Render** (tmux survives disconnects; re-running the same command resumes):
   ```
   tmux new -s r 'bash ~/clock_widget/scene/gpurender/run.sh all 2>&1 | tee -a ~/run.out'
   tail -f ~/clock_widget/scene/out/gpu/progress.log      # frame k/n, elapsed, ETA
   ```
   Expected cost: preflight ~$0.10, full run ≈ 2–5 h on an L4 ≈ **$2–4** (use the preflight estimate; day mode is many hours more).
6. **Verify:** `all` runs `verify.py` before tarring. Run it alone with `bash scene/gpurender/run.sh verify`. It asserts:
   - `frames/{0900,1100,1300,1500,1700,1900,2030,2100}.png` (2880×1864, ≥ 2 MB) and `.exr` (≥ 5 MB; typically tens of MB): 16 files, no `.part` leftovers.
   - `web/sprites/{base.jpg,meta.json}` and strips `pendulum/hour/minute/second.png` (RGBA, width = box width × 16/48/60/60 crops): 184 crops total, `web/index.html`.
   - `~/study_render.tgz` exists (typically a few hundred MB to ~1 GB).
7. **Get the files, then stop the instance** (billing continues until you stop/terminate):
   ```
   bash scene/gpurender/run.sh upload                       # prints the scp command
   S3_URI=s3://my-bucket/study_render.tgz bash scene/gpurender/run.sh upload   # aws s3 cp; uses the instance role or your own aws configure, never keys in this repo
   ```
   Check the download locally: `tar tzf study_render.tgz | wc -l` (≥ 200 entries) and `ls -l` the size matches the instance.

## Commands
Env: `N` samples (default 1024; a positional arg also works), `W`/`H` size, `GPU=0` for CPU, `KEYS_LIMIT=k`, `O` output dir, `QUICK=1` (sprites: every 4th angle).

| command | what |
|---|---|
| `run.sh preflight` | checks + 1 test render + estimate |
| `run.sh keys` | 8 times of day, beauty + EXR passes |
| `run.sh sprites` | live clock layers at 15:00 (N/4 samples each crop) |
| `run.sh all` | keys + sprites + verify + `~/study_render.tgz` |
| `run.sh day` | every 10 min of daylight (102 frames; many hours) |
| `run.sh verify` / `upload` | see above |

Resumable: finished frames and crops are skipped; partial renders are written as `.part` and renamed when complete.

## CPU dry run (no GPU)
`W=288 H=186 GPU=0 N=4 KEYS_LIMIT=1 PY=<python with bpy> O=/tmp/gpu bash scene/gpurender/run.sh all` takes about 4 min on 4 cores.
