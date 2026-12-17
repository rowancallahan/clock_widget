#!/bin/bash
# Previews for --ext alps (CPU draft, Langhe foreground from --terrain as a stand-in). Run from scene/: bash exterior/alps_previews.sh
set -e
export LAYOUT=headon2
O=previews
for T in 15:00 20:30; do
  t=${T/:/}
  for Z in 1 2 2.5; do
    ALPS_ZOOM=$Z RES_W=1800 python build.py --terrain --ext alps --time $T --quality draft --samples 32 --out /tmp/ext_alps_full.png
    python - <<P
from PIL import Image
im = Image.open("/tmp/ext_alps_full.png"); w, h = im.size
im.crop((int(.33*w), int(.22*h), int(.62*w), int(.72*h))).save("$O/ext_alps_zoom_${Z}_$t.png")
P
  done
  ALPS_ZOOM=2.5 CAM_POSE="1.62,-0.5,1.40,-12.3,-1.5,20.5" RES_W=1440 python build.py --parts exterior --terrain --ext alps --time $T --quality draft --samples 64 --out $O/ext_alps_monviso4x_$t.png
done
rm -f $O/ext_alps_*.blend $O/ext_alps_full*.blend
