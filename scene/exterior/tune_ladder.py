"""Fast ridge-ladder tuning loop (no rebuild): open a saved .blend built with the full stack at the main camera, set the aerial per-band
distance gains (AerialT group Math nodes) and the hills BandAlb<k> Value nodes, border-render only the window middle pane (rows 400-500 of 932)
and fit band luminances to the contrast targets of ladder_check.py. ~40 s per render. Paths below are the session scratch files; edit BL/OUT.
STATUS: bands 3, 5-7 respond to their gain, band 4 does not (see README); not converged."""
import bpy, sys, os, math, re, json
import numpy as np
sys.path.insert(0, "/home/user/clock_widget/scene/exterior")
import ladder_check as L
BL = "/tmp/claude-0/s/649215127316/scratchpad/ladder.blend"
OUT = "/tmp/claude-0/s/649215127316/scratchpad/tune.png"
bpy.ops.wm.open_mainfile(filepath=BL)
sc = bpy.context.scene
H = sc.render.resolution_y
sc.render.use_border = True; sc.render.use_crop_to_border = False
sc.render.border_min_x, sc.render.border_max_x = 0.0, 1.0
sc.render.border_min_y, sc.render.border_max_y = 1 - 500 / 932, 1 - 400 / 932
sc.cycles.samples = 16; sc.render.use_persistent_data = True
sc.render.filepath = OUT
mat = bpy.data.materials["Hills"]
knobs = {k: mat.node_tree.nodes[f"BandAlb{k}"] for k in range(1, 6)}
g = {k: knobs[k].outputs[0].default_value for k in knobs}
BASE = {1: 9000 * 1.12, 2: 14000 * 1.24, 3: 21000 * 1.36, 4: 30000 * 1.48, 5: 40000 * 1.6}   # crest k distance x (1 + STEP k), STEP 0.12
ana = {}
for ng in bpy.data.node_groups:
    if ng.name.startswith("AerialT") and "Explicit" not in ng.name:
        for n in ng.nodes:
            if n.type == "MATH" and n.operation == "SUBTRACT" and not n.inputs[0].links:
                for k, v in BASE.items():
                    if abs(n.inputs[0].default_value - v) < 1e-3 * v:
                        ana.setdefault(k, []).append(n)
print("aerial band nodes:", {k: len(v) for k, v in ana.items()}, flush=True)
assert set(ana) == set(BASE), ana.keys()
ga = {k: 1.0 for k in BASE}
for k in (1, 2, 3, 4): ga[k] = 0.35
ga[5] = 0.6
for k in (1, 2, 3, 4, 5): g[k] = 1.0
# measured crests inside the pane are crests 3..7 (index k = band number)
def render_measure():
    for k, n in knobs.items():
        n.outputs[0].default_value = g[k]
    for k, ns in ana.items():
        for n in ns:
            n.inputs[0].default_value = BASE[k] * ga[k]
    bpy.ops.render.render(write_still=True)
    rows, band, above = L.measure(OUT)
    return band, above
TARGET_C = [0.18, 0.16, 0.14, 0.12, 0.10]
KS = [1, 2, 3, 4, 5]
def chain(above):
    Lt = [0] * 5
    Lt[4] = (1 - TARGET_C[4]) * above[4]
    for i in (3, 2, 1, 0):
        Lt[i] = (1 - TARGET_C[i]) * Lt[i + 1]
    return Lt
def run(gaa):
    for k in KS: ga[k] = gaa[k]
    band, above = render_measure()
    return band, above
cur = {k: ga[k] for k in KS}
band0, above0 = run(cur)
print("base", {k: round(v, 3) for k, v in cur.items()}, [round(b, 3) for b in band0], flush=True)
pert = {k: cur[k] * 0.6 for k in KS}
band1, above1 = run(pert)
print("pert", [round(b, 3) for b in band1], flush=True)
slope = [(math.log(band1[i]) - math.log(band0[i])) / math.log(0.6) for i in range(5)]
print("slope d lnL / d ln ga:", [round(x, 3) for x in slope], flush=True)
band, above = band0, above0
for it in range(10):
    Lt = chain(above)
    new = {}
    for i, k in enumerate(KS):
        sl = slope[i]
        if abs(sl) < 0.03: sl = 0.03 * (1 if sl >= 0 else -1)
        step = (math.log(Lt[i]) - math.log(band[i])) / sl
        new[k] = float(np.clip(cur[k] * math.exp(np.clip(0.7 * step, -1.0, 1.0)), 0.02, 3.0))
    cur = new
    band, above = run(cur)
    C = [1 - b / a for b, a in zip(band, above)]
    print(it, {k: round(v, 3) for k, v in cur.items()}, "band", [round(b, 3) for b in band], "above", [round(a, 3) for a in above], "C", [round(c, 3) for c in C], flush=True)
    if all(C[i + 1] < C[i] for i in range(4)) and 0.08 <= C[-1] <= 0.18 and min(C) > 0.05:
        print("CONVERGED", json.dumps(cur)); break
else:
    print("NOT CONVERGED")
json.dump({"ga": cur, "g": g}, open("/tmp/claude-0/s/649215127316/scratchpad/band_alb.json", "w"))
