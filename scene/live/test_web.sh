#!/bin/sh
# usage: sh test_web.sh packdir   (a pack.py output built with the frames from mock_frames.sh; needs node playwright). Screenshots: scene/previews/webapp_real*.png
set -e; D=$(cd "$(dirname "$0")" && pwd); mkdir -p "$D/../previews"; cd "$D" && node test_web.js "$1" "$D/../previews/"
