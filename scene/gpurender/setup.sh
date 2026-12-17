#!/bin/bash
# One-time setup on a fresh Ubuntu GPU machine with NVIDIA drivers (e.g. AWS "Deep Learning Base OSS Nvidia Driver GPU AMI (Ubuntu 22.04)").
# usage: bash setup.sh   (run from anywhere; clones into ~/clock_widget)
set -euo pipefail
nvidia-smi >/dev/null   # fails here if there is no GPU driver
sudo apt-get update -qq && sudo apt-get install -y -qq git libxi6 libxxf86vm1 libxfixes3 libxrender1 libgl1 libsm6 libxkbcommon0 >/dev/null
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
[ -d ~/clock_widget ] || git clone -q https://github.com/rowancallahan/clock_widget ~/clock_widget
cd ~/clock_widget && git pull -q
uv venv -q -p 3.13 ~/bpyenv && uv pip install -q -p ~/bpyenv/bin/python bpy==5.3.1 numpy pillow
~/bpyenv/bin/python scene/fetch.py
echo "setup ok. next: bash scene/gpurender/run.sh preflight"
