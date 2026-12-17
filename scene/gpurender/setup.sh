#!/bin/bash
# One-time setup on a fresh Ubuntu GPU machine with NVIDIA drivers (e.g. AWS "Deep Learning Base OSS Nvidia Driver GPU AMI (Ubuntu 22.04)").
# usage: bash setup.sh   (run from anywhere; clones into ~/clock_widget; BRANCH=name to use a branch other than the default)
# The PyPI bpy==5.3.1 wheel ships Cycles OptiX PTX + CUDA cubins (sm_50..sm_120), so no Blender tarball is needed.
set -euo pipefail
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv   # fails here if there is no GPU driver
sudo apt-get update -qq && sudo apt-get install -y -qq git libxi6 libxxf86vm1 libxfixes3 libxrender1 libgl1 libsm6 libxkbcommon0 libxext6 libice6 >/dev/null
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
[ -d ~/clock_widget ] || git clone -q https://github.com/rowancallahan/clock_widget ~/clock_widget
cd ~/clock_widget && git fetch -q && git checkout -q "${BRANCH:-$(git rev-parse --abbrev-ref HEAD)}" && git pull -q
uv venv -q -p 3.13 ~/bpyenv && uv pip install -q -p ~/bpyenv/bin/python bpy==5.3.1 numpy pillow
PYTHONPATH=scene ~/bpyenv/bin/python -c "import bpy; from gpurender import gpu; gpu.enable(bpy.context.scene)"   # asserts Cycles sees the GPU
df -BG --output=avail ~ | tail -1 | awk '{ gsub("G",""); if ($1 < 30) { print "ASSERT: need >= 30 GB free, have " $1; exit 1 } }'
echo "setup ok. next: bash scene/gpurender/run.sh preflight   (the first build downloads ~1-2 GB of 4k textures)"
