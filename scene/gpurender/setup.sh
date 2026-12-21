#!/bin/bash
# One-time setup on a fresh Ubuntu GPU machine with NVIDIA drivers (e.g. AWS "Deep Learning Base OSS Nvidia Driver GPU AMI (Ubuntu 22.04)").
# usage: bash setup.sh   (run from anywhere; clones into ~/clock_widget; BRANCH=name to use a branch other than the default)
# Env: GPU=0 (CPU box: no nvidia-smi, no GPU assert), REPO=dir of an existing checkout (no clone/pull), VENV=venv dir (default ~/bpyenv).
# The PyPI bpy==5.3.1 wheel ships Cycles OptiX PTX + CUDA cubins (sm_50..sm_120), so no Blender tarball is needed.
set -euo pipefail
GPU=${GPU:-1}; VENV=${VENV:-$HOME/bpyenv}
nl() { [ -z "${NETLOG:-}" ] || echo "$(date +%T) setup.sh GET $*" >> "$NETLOG"; }   # shell downloads go into the job's network audit log too
[ "$GPU" = 0 ] || nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv   # fails here if there is no GPU driver
XLIBS=${XLIBS:-$HOME/x11libs}; MM=$HOME/.local/bin/micromamba; mkdir -p "$HOME/.local/bin"
if [ "$(id -u)" = 0 ] || sudo -n true 2>/dev/null; then
  SUDO=$([ "$(id -u)" = 0 ] || echo sudo)
  $SUDO apt-get update -qq && $SUDO apt-get install -y -qq git libxi6 libxxf86vm1 libxfixes3 libxrender1 libgl1 libsm6 libxkbcommon0 libxext6 libice6 curl >/dev/null
fi
[ -x "$MM" ] || { nl https://github.com/mamba-org/micromamba-releases/releases/download/2.10.0-0/micromamba-linux-64; curl -fsSL -o "$MM" https://github.com/mamba-org/micromamba-releases/releases/download/2.10.0-0/micromamba-linux-64 && chmod +x "$MM"; }
if [ "$(id -u)" != 0 ] && ! sudo -n true 2>/dev/null; then   # no root (Fluid jobs): the same X11/GL libraries from conda-forge into $XLIBS, found through LD_LIBRARY_PATH
  [ -d "$XLIBS/lib" ] || nl "conda.anaconda.org/conda-forge (X11/GL packages)"; [ -d "$XLIBS/lib" ] || "$MM" create -y -q -r "$HOME/.mamba" -p "$XLIBS" -c conda-forge xorg-libx11 xorg-libxi xorg-libxxf86vm xorg-libxfixes xorg-libxrender xorg-libsm xorg-libice xorg-libxext libxkbcommon libgl
  export LD_LIBRARY_PATH="$XLIBS/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  for l in libXrender.so.1 libXi.so.6 libXxf86vm.so.1 libXfixes.so.3 libSM.so.6 libICE.so.6 libXext.so.6 libxkbcommon.so.0 libGL.so.1 libX11.so.6; do [ -e "$XLIBS/lib/$l" ] || { echo "ASSERT: $l missing from $XLIBS/lib"; exit 1; }; done
fi
# every machine (root or not): the pinned conda-forge ffmpeg (Ubuntu's apt ffmpeg may lack libsvtav1) and, if the driver
# has none, the OptiX libraries (RunPod and Fluid alike)
mkdir -p "$XLIBS/lib"; export LD_LIBRARY_PATH="$XLIBS/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
# ffmpeg with libx265 + libsvtav1 (encode.py, banding.py): conda-forge's GPL build, version pinned (checked locally 2026-12-20: both encoders present)
FF=$HOME/ffenv; [ -x "$FF/bin/ffmpeg" ] || nl "conda.anaconda.org/conda-forge (ffmpeg 9.1.0 gpl)"; [ -x "$FF/bin/ffmpeg" ] || "$MM" create -y -q -r "$HOME/.mamba" -p "$FF" -c conda-forge "ffmpeg=9.1.0=gpl*" >/dev/null
export PATH="$FF/bin:$PATH"
# OptiX: a compute-only container (Fluid jobs) mounts libcuda but not the driver's OptiX libraries. Take them from NVIDIA's
# driver package of exactly this driver version (user-space .so files only, unpacked without installing anything).
if [ "$GPU" != 0 ] && ! ls /usr/lib/x86_64-linux-gnu/libnvoptix.so.1 /usr/lib64/libnvoptix.so.1 "$XLIBS/lib/libnvoptix.so.1" >/dev/null 2>&1; then
  V=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1); R=NVIDIA-Linux-x86_64-$V.run; T=$(mktemp -d)
  nl "https://us.download.nvidia.com/{tesla,XFree86/Linux-x86_64}/$V/$R"; curl -fsSL -o "$T/$R" "https://us.download.nvidia.com/tesla/$V/$R" || curl -fsSL -o "$T/$R" "https://us.download.nvidia.com/XFree86/Linux-x86_64/$V/$R"
  (cd "$T" && sh "$R" -x --target nvx >/dev/null)   # OptiX + the driver's JIT compiler parts it needs (all of this exact driver version)
  for l in libnvoptix libnvidia-rtcore libnvidia-gpucomp libnvidia-ptxjitcompiler libnvidia-nvvm; do cp "$T/nvx/$l.so.$V" "$XLIBS/lib/"; done
  ln -sf "libnvoptix.so.$V" "$XLIBS/lib/libnvoptix.so.1"; ln -sf "libnvidia-ptxjitcompiler.so.$V" "$XLIBS/lib/libnvidia-ptxjitcompiler.so.1"; ln -sf "libnvidia-nvvm.so.$V" "$XLIBS/lib/libnvidia-nvvm.so.4"
  rm -rf "$T"; [ -e "$XLIBS/lib/libnvoptix.so.1" ] || { echo "ASSERT: no OptiX library for driver $V"; exit 1; }; echo "OptiX libraries for driver $V in $XLIBS/lib"
fi
command -v uv >/dev/null || nl https://astral.sh/uv/install.sh; command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
if [ -n "${REPO:-}" ]; then cd "$REPO"
else [ -d ~/clock_widget ] || git clone -q https://github.com/rowancallahan/clock_widget ~/clock_widget
     cd ~/clock_widget && git fetch -q && git checkout -q "${BRANCH:-$(git rev-parse --abbrev-ref HEAD)}" && git pull -q; fi
# everything the build, the exterior modules (S2 tiles, DEM) and the live/viewpost post need; pinned to the versions the CPU dry run used
nl "pypi.org + files.pythonhosted.org (uv pip install), python-build-standalone (uv venv 3.13)"; uv venv -q --allow-existing -p 3.13 "$VENV" && uv pip install -q -p "$VENV/bin/python" bpy==5.3.1 numpy==2.5.5 pillow==13.0.0 scipy==1.18.1 pyproj==3.8.0 rasterio==1.5.2 requests==2.34.2
"$VENV/bin/python" -c "import bpy, numpy, PIL, scipy.ndimage, pyproj, rasterio, requests; print('deps ok, Blender', bpy.app.version_string)"
[ "$GPU" = 0 ] || PYTHONPATH=scene "$VENV/bin/python" -c "import bpy; from gpurender import gpu; gpu.enable(bpy.context.scene)"   # asserts Cycles sees the GPU
n=$(ffmpeg -hide_banner -encoders 2>/dev/null | grep -c -E " libx265 | libsvtav1 " || true); [ "$n" = 2 ] || { echo "ASSERT: ffmpeg lacks libx265/libsvtav1 (found $n of 2)"; exit 1; }
T=$(mktemp -d); for c in libx265 libsvtav1; do   # 10-bit encode + decode as encode.py uses them (yuv420p10le)
  ffmpeg -hide_banner -loglevel error -f lavfi -i testsrc2=s=320x200:d=1 -pix_fmt yuv420p10le -c:v $c "$T/$c.mp4" 2>/dev/null && ffmpeg -v error -i "$T/$c.mp4" -f null - || { echo "ASSERT: ffmpeg 10-bit $c round trip failed"; exit 1; }; done; rm -rf "$T"
df -BG --output=avail ~ | tail -1 | awk -v need="${MIN_FREE_GB:-30}" '{ gsub("G",""); if ($1 < need) { print "ASSERT: need >= " need " GB free, have " $1; exit 1 } }'
echo "setup ok ($VENV). next: PY=$VENV/bin/python bash scene/gpurender/run.sh preflight   (the first build downloads ~1-2 GB of 4k textures)"
