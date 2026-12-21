#!/bin/bash
# Fresh machine: Blender as a Python module plus the few libraries the scene needs. Usage: bash scene/sunlakes/setup_env.sh ; then .venv/bin/python ...
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
command -v uv >/dev/null || pip install -q uv
uv venv -q --allow-existing -p 3.13 .venv
uv pip install -q -p .venv/bin/python bpy==5.3.1 numpy==2.5.5 pillow==13.0.0 scipy==1.18.1 pyproj==3.8.0 tifffile imagecodecs zstandard
mkdir -p scene/sunlakes/out scene/sunlakes/data/cache
.venv/bin/python -c "import bpy; print('bpy', bpy.app.version_string)"
