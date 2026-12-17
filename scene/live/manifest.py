# frames.json from per-frame f_HHMM.json (frame_meta.py) and f_HHMM.jpg.   usage: python manifest.py workdir outdir HH:MM [HH:MM ...]
# {"W","H","frames":[{"t","file","sun":{"az","el"},"beam":[[x,y]..],"overlays":{region: mask png}}]}; beam in screen fractions, [] when no light enters.
# overlays: where the daily relight (notes, dial sectors) may paint on that frame. The mock frames share the masks of the 1440 px crops.
import json, sys
w, o, ts = sys.argv[1], sys.argv[2], sys.argv[3:]; assert ts
fr = []
for t in ts:
    n = t.replace(":", ""); m = json.load(open(f"{w}/f_{n}.json"))
    fr.append({"t": t, "file": f"f_{n}.jpg", **m, "overlays": {r: f"relight/{r}_mask.png" for r in ("dial", "Note_0", "Note_1")}})
json.dump({"W": 1440, "H": 932, "frames": fr}, open(f"{o}/frames.json", "w"), indent=1); print("frames.json", [f["t"] for f in fr])
