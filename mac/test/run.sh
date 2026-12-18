#!/bin/bash
# Linux check of the Mac install path on a 288-px web build (run.sh sprites, W=288 H=186 GPU=0 N=4, SPRITE_KEYS=DIAL_KEYS=15:00):
# install.sh unpack + verify (SKIP_BUILD=1), then the saver's page setup in headless Chromium (no network, .ics arrives).
set -euo pipefail
cd "$(dirname "$0")"
SKIP_BUILD=1 bash ../install.sh study_render_tiny288.tgz
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
tar xzf study_render_tiny288.tgz -C "$T"
node ../saver/test_saver.js "$T/web"
