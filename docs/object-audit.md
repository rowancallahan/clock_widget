# Object audit

Scene: `LAYOUT=headon2`, 20:30, built with `--materials --grime` (before) and `--hero --materials --grime` (after). Every mesh object visible to the camera or in reflections, grouped into families.
Close-up crops: `scene/previews/audit_sheet_before_*.png`, `audit_sheet_after_*.png` (`python scene/lookdev/audit.py scene.blend out_prefix`).
Grade: 1 placeholder, 2 plain geometry / flat material, 3 acceptable, 4 detailed, 5 hero. Bevels: `Bevel` = modifier, `geom` = modelled, `no` = hard 90 degree boxes. Layers = base + image maps + bump/normal + coat + palette/ramp + edge-wear AO + grime v2 + mixed paint layers.

| family | objs | polys before | polys after | bevels (b/a) | displacement | tex res | layers (b/a) | grade before | grade after | owner | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| floor boards | 2 | 1 | 21,759 | no / no | no | 2048 | 5 / 7 | 2 | 5 | UNOWNED | was one textured quad; now 82 individual chestnut boards, gaps, chamfers, cupping, height steps, wear path |
| skirting | 13 | 432 | 497 | Bevel / Bevel | no | 2048 | 5 / 6 | 2 | 4 | UNOWNED | was stacked boxes; now profiled, mitred, stained walnut with rubbed arrises (old rails stay hidden behind it) |
| door + casing | 14 | - | 420 | - / no | no | procedural | - / 6 | - | 4 | UNOWNED | did not exist; raised-panel door, architrave, layered paint (sage / ochre / chestnut) chipped at arrises |
| door hardware | 25 | - | 928 | - / geom | no | procedural | - / 5 | - | 4 | UNOWNED | did not exist; brass butt hinges, turned knob, rose, lock plate, key hole, kick plate, screws |
| switch + socket | 18 | - | 732 | - / geom | no | procedural | - / 5 | - | 4 | UNOWNED | did not exist; porcelain plates, brass collar, bakelite lever, double socket |
| pencils | 18 | 132 | 1,446 | geom / geom | no | procedural | 4 / 5 | 2 | 4 | UNOWNED | hex barrels with bevel, sharpened wood cone, graphite point, crimped ferrule, eraser, gold stamp |
| pens + cup | 5 | 80 | 1,058 | geom / geom | no | procedural | 4 / 5 | 2 | 4 | UNOWNED | thrown porcelain cup with pooled cobalt glaze; lathe-turned gold and black pens |
| notebook | 7 | 30 | 178 | no / geom | no | 1024 | 3 / 4 | 3 | 4 | UNOWNED | rounded leather boards, round spine, striped page block, elastic, ribbon |
| lamp cable | 1 | - | 230 | - / geom | no | procedural | - / 4 | - | 3 | UNOWNED | did not exist; woven cloth cable over the desk edge |
| desk plant + pot | 3 | 61,880 | 61,880 | geom / geom | no | 1024 | 4 / 6 | 4 | 4 | UNOWNED | scanned model; per-object palette jitter added |
| vase | 1 | 10,752 | 10,752 | geom / geom | no | 1024 | 4 / 6 | 4 | 4 | UNOWNED | scanned model; per-object palette jitter added |
| window sills | 6 | 12 | 780 | no / geom | no | procedural | 2 / 6 | 2 | 4 | UNOWNED | was a 3 cm box; now bullnose profile with wear dip, drip edge, corbels, layered chipped paint |
| left window jambs | 4 | 12 | 160 | no / geom | no | procedural | 2 / 6 | 2 | 4 | UNOWNED | was a box; now bevelled casing + glazing bead, layered paint |
| window frame (rest) | 10 | 60 | 60 | no / no | no | procedural | 2 / 3 | 2 | 2 | scene-walls |  |
| window glass | 1 | 6 | 6 | no / no | no | procedural | 1 / 2 | 3 | 3 | scene-hero-props |  |
| desk | 4 | 24 | 24 | no / no | no | 1024 | 3 / 5 | 3 | 3 | scene-hero-furniture |  |
| chair | 13 | 78 | 78 | no / no | no | 1024 | 3 / 5 | 2 | 2 | scene-hero-furniture |  |
| bookcase (under window) | 6 | 36 | 36 | no / no | no | 1024 | 3 / 5 | 3 | 3 | scene-hero-furniture |  |
| clock case | 3 | 4,494 | 4,494 | no / no | no | 2048 | 5 / 6 | 5 | 5 | scene-hero-furniture | scanned model |
| clock hands/pendulum/weights | 10 | 1,943 | 1,943 | Bevel / Bevel | no | 2048 | 5 / 6 | 3 | 3 | scene-hero-props |  |
| desk lamp | 11 | 200 | 200 | geom / geom | no | procedural | 4 / 5 | 3 | 3 | scene-hero-furniture |  |
| board frame + cork | 5 | 30 | 30 | no / no | no | 2048 | 4 / 5 | 3 | 3 | scene-hero-furniture |  |
| books | 71 | 2,740 | 2,740 | Bevel / Bevel | yes | 1037 | 4 / 6 | 4 | 4 | scene-hero-props | scanned models; palette.vary adds per-object hue/value jitter |
| rug | 1 | 6 | 6 | no / no | no | procedural | 4 / 5 | 3 | 3 | scene-hero-props |  |
| inkwell | 1 | 18 | 18 | geom / geom | no | procedural | 1 / 1 | 1 | 1 | scene-hero-props | 12-sided cylinder, facets visible |
| notes + pins + papers | 32 | 31,228 | 31,228 | geom / geom | no | 2048 | 4 / 5 | 3 | 3 | scene-hero-props |  |
| beams | 6 | 36 | 36 | no / no | no | 2048 | 5 / 6 | 3 | 3 | scene-walls |  |
| ceiling | 1 | 1 | 1 | no / no | no | 1024 | 3 / 4 | 2 | 2 | scene-walls |  |
| cornice | 12 | 72 | 72 | no / no | no | 2048 | 5 / 6 | 2 | 2 | scene-walls |  |
| wall shell (plaster) | 18 | 108 | 108 | no / no | no | 1024 | 5 / 6 | 3 | 3 | scene-walls |  |
| wainscot panels/stiles/rails | 168 | 9,744 | 9,744 | Bevel / Bevel | no | 2048 | 5 / 6 | 3 | 3 | scene-walls |  |
| exterior (terrain, trees, sky, clouds) | 247 | 51,064,017 | 51,064,017 | no / no | yes | 1024 | 4 / 4 | 3 | 3 | scene-ext-* | seen through the window only |

UNOWNED rows were brought to hero level in `scene/lookdev/hero.py` (this branch). Other rows are listed for their owners; nothing else was rebuilt. Displacement column = a material Displacement output exists (books, exterior). My objects use modelled deformation (floor cupping and height steps, sill wear dip) plus bump/normal instead.
`Hero_*Skirt*` covers the older `Rail_*_skirt*` boxes (kept, hidden behind it) to avoid touching scene-walls geometry; `Win_Sill/Win2_Sill/Win_L/Win2_L` are hidden from render and replaced by `Hero_Win*_*`.

## Before / after
- Full room 20:30, 1440 px, 32 spp, CPU: `scene/previews/object_audit_before_2030.png`, `scene/previews/object_audit_after_2030.png`.
- Close-ups, before (left) / after (right), 720x480, 12 spp: `scene/previews/object_audit_closeups_before_after.png` (door + skirting + floor, left window sill + jamb, switch + socket, desk props).
- Build: `LAYOUT=headon2 python scene/build.py --quality draft --time 20:30 --hero --materials --grime` (`--grime 0.35` default; `--grime 0` off; before = same without `--hero`, with v1 grime).
- Not verified here: `--quality final` (GPU, 2880x1864, 4k assets) and the glass branch of grime v2 on the final-only window glass material; both reuse v1 logic.
- Hero cost: floor 21.8k polys, whole hero set about 28k polys.
