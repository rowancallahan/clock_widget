#!/bin/sh
# usage: sh test_app.sh   (needs numpy, pillow, node playwright). Builds a synthetic pack in a temp dir and runs test_app.js.
set -e; D=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d)
python3 "$D/make_fixture.py" "$T/fx" && python3 "$D/pack.py" "$T/fx" "$T/pack" && mkdir -p "$D/../previews"
cd "$D" && node test_app.js "$T/pack" "$D/../previews/"; rm -rf "$T"
