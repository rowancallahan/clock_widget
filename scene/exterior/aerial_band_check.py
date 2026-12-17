"""Room-view band check (aerial ON vs AERIAL_OFF=1), from window_pull.py --measure JSONs:
    python scene/exterior/aerial_band_check.py on_measure.json off_measure.json
Band = glass pixels at -4 .. -0.3 deg (village .. Alps base); local contrast = mean 3x3 std of display luminance (no pull)."""
import json, sys

on, off = (json.load(open(p))["raw"] for p in sys.argv[1:3])
r = on["contrast"] / off["contrast"]
print(f"band contrast ON/OFF {r:.2f} (>= 0.35), band mean {on['band_mean']:.2f} vs sky above the Alps {on['sky_ref']:.2f} (<= 1.0x)")
assert r >= 0.35, r
assert on["band_mean"] <= 1.0 * on["sky_ref"], on
