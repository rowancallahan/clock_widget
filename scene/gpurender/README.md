# Full-quality GPU render

One run makes everything the live wallpaper needs. Later changes don't need another render:
- **Beauty frames:** 2880×1864 (15" MacBook Air), 8 times of day, 1024 samples. Each is a PNG plus a multilayer EXR with relight passes: diffuse/glossy colour, direct and indirect light, normal, depth and Cryptomatte object IDs. Recolouring the dial sectors, notes or book spines later is pixel maths on those passes: `new = beauty + light × (new_albedo − old_albedo)`.
- **Live clock layers:** the base plus pendulum and hand sprites at the same resolution, packed for the web player.

## Is it ready?
Not until the layout is approved. Lock it with `LAYOUT=` and `CAM_POSE=`; the values go in the commands below.
`preflight` builds the scene, checks every size against DIMENSIONS.md, checks that the GPU is visible, and makes one test render with a time estimate. Look at that test render before running `all`.

## AWS steps (about 15 min of your time)
1. **GPU quota:** new accounts have 0 GPU quota. In Service Quotas → EC2, request "Running On-Demand G and VT instances" = 8 vCPUs. Approval can take hours to a day.
2. **Launch an instance:**
   - Type: `g6.xlarge` (NVIDIA L4, about $0.80/h) or `g5.xlarge` (A10G, about $1/h).
   - Image: "Deep Learning Base OSS Nvidia Driver GPU AMI (Ubuntu 22.04)".
   - Storage: 60 GB disk.
   - Access: your SSH key pair.
3. **Set up and check:**
   ```
   ssh ubuntu@<ip>
   git clone https://github.com/rowancallahan/clock_widget && bash clock_widget/scene/gpurender/setup.sh
   cd ~/clock_widget
   LAYOUT=headon CAM_POSE="1.2,0.05,1.6,0,6.5,76" bash scene/gpurender/run.sh preflight
   ```
4. **Render.** If the estimate is acceptable, run the job in `tmux` so it survives a disconnect:
   ```
   tmux new -s r 'LAYOUT=headon CAM_POSE="1.2,0.05,1.6,0,6.5,76" bash scene/gpurender/run.sh all'
   ```
5. **Download, then stop the instance.** Billing continues until you stop or terminate it.
   ```
   scp ubuntu@<ip>:study_render.tgz .
   ```

Easier alternatives to AWS: RunPod or Vast.ai. Rent an RTX 4090 for about $0.40–0.70/h, choose an Ubuntu + CUDA template, and run the same three commands.

## Commands
| command | what | rough L4 time |
|---|---|---|
| `run.sh preflight` | checks + 1 test render + estimate | 3–5 min |
| `run.sh keys [N]` | 8 times of day, beauty + EXR passes | ~estimate × 8 |
| `run.sh sprites [N]` | live clock layers at 15:00 (N/4 samples each crop) | 15–40 min |
| `run.sh all [N]` | keys + sprites + `~/study_render.tgz` | sum of the above |
| `run.sh day [N]` | every 10 min of daylight (102 frames) | many hours |
