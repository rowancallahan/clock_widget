"""Merge audit JSONs + hand-assigned grades into docs/object-audit.md.  usage: python audit_report.py before.json after.json > docs/object-audit.md
Grades (1-5) are judged by eye from scene/previews/audit_sheet_before_*.png (close-up crop per family, 10 spp draft, 20:30)."""
import json, sys, re
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from audit import FAMILIES
GRADES = {   # family: (before, after, note)   after = this branch (hero.py + palette + grime v2); others' families keep their owner's work, graded 'before' here
    "floor boards": (2, 5, "was one textured quad; now 82 individual chestnut boards, gaps, chamfers, cupping, height steps, wear path"),
    "skirting": (2, 4, "was stacked boxes; now profiled, mitred, stained walnut with rubbed arrises (old rails stay hidden behind it)"),
    "door + casing": (0, 4, "did not exist; raised-panel door, architrave, layered paint (sage / ochre / chestnut) chipped at arrises"),
    "door hardware": (0, 4, "did not exist; brass butt hinges, turned knob, rose, lock plate, key hole, kick plate, screws"),
    "switch + socket": (0, 4, "did not exist; porcelain plates, brass collar, bakelite lever, double socket"),
    "pencils": (2, 4, "hex barrels with bevel, sharpened wood cone, graphite point, crimped ferrule, eraser, gold stamp"),
    "pens + cup": (2, 4, "thrown porcelain cup with pooled cobalt glaze; lathe-turned gold and black pens"),
    "notebook": (3, 4, "rounded leather boards, round spine, striped page block, elastic, ribbon"),
    "lamp cable": (0, 3, "did not exist; woven cloth cable over the desk edge"),
    "desk plant + pot": (4, 4, "scanned model; per-object palette jitter added"),
    "vase": (4, 4, "scanned model; per-object palette jitter added"),
    "window sills": (2, 4, "was a 3 cm box; now bullnose profile with wear dip, drip edge, corbels, layered chipped paint"),
    "left window jambs": (2, 4, "was a box; now bevelled casing + glazing bead, layered paint"),
    "window frame (rest)": (2, 2, ""), "window glass": (3, 3, ""), "desk": (3, 3, ""), "chair": (2, 2, ""), "bookcase (under window)": (3, 3, ""),
    "clock case": (5, 5, "scanned model"), "clock hands/pendulum/weights": (3, 3, ""), "desk lamp": (3, 3, ""), "board frame + cork": (3, 3, ""),
    "books": (4, 4, "scanned models; palette.vary adds per-object hue/value jitter"), "rug": (3, 3, ""), "inkwell": (1, 1, "12-sided cylinder, facets visible"),
    "notes + pins + papers": (3, 3, ""), "beams": (3, 3, ""), "ceiling": (2, 2, ""), "cornice": (2, 2, ""), "wall shell (plaster)": (3, 3, ""),
    "wainscot panels/stiles/rails": (3, 3, ""), "exterior (terrain, trees, sky, clouds)": (3, 3, "seen through the window only"),
}
b, a = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
print("# Object audit\n")
print("Scene: `LAYOUT=headon2`, 20:30, built with `--materials --grime` (before) and `--hero --materials --grime` (after). Every mesh object visible to the camera or in reflections, grouped into families.")
print("Close-up crops: `scene/previews/audit_sheet_before_*.png`, `audit_sheet_after_*.png` (`python scene/lookdev/audit.py scene.blend out_prefix`).")
print("Grade: 1 placeholder, 2 plain geometry / flat material, 3 acceptable, 4 detailed, 5 hero. Bevels: `Bevel` = modifier, `geom` = modelled, `no` = hard 90 degree boxes. Layers = base + image maps + bump/normal + coat + palette/ramp + edge-wear AO + grime v2 + mixed paint layers.\n")
print("| family | objs | polys before | polys after | bevels (b/a) | displacement | tex res | layers (b/a) | grade before | grade after | owner | notes |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|")
own = {f: o for f, _, o, _ in FAMILIES}
for f in [x[0] for x in FAMILIES]:
    if f not in b and f not in a: continue
    x, y = b.get(f), a.get(f)
    gb, ga, note = GRADES[f]
    po = lambda d: "-" if d is None else f"{d['polys']:,}"
    print(f"| {f} | {(y or x)['n']} | {po(x)} | {po(y)} | {x['bevel'] if x else '-'} / {y['bevel'] if y else '-'} | {'yes' if (y or x)['disp'] else 'no'} | {(y or x)['tex'] or 'procedural'} | {x['layers'] if x else '-'} / {y['layers'] if y else '-'} | {gb or '-'} | {ga} | {own[f]} | {note} |")
print("\nUNOWNED rows were brought to hero level in `scene/lookdev/hero.py` (this branch). Other rows are listed for their owners; nothing else was rebuilt. Displacement column = a material Displacement output exists (books, exterior). My objects use modelled deformation (floor cupping and height steps, sill wear dip) plus bump/normal instead.")
print("`Hero_*Skirt*` covers the older `Rail_*_skirt*` boxes (kept, hidden behind it) to avoid touching scene-walls geometry; `Win_Sill/Win2_Sill/Win_L/Win2_L` are hidden from render and replaced by `Hero_Win*_*`.")
