# Candidate props (Poly Haven, all CC0)

ambientCG was unreachable (proxy 403), so everything is Poly Haven. Re-fetch: `python scene/fetch_models.py` (files go to `scene/cache/`, git-ignored). Measure: `python scene/measure_models.py` (bpy). Sheet: `python scene/render_models_sheet.py` -> `previews/models_sheet.png` (Cycles CPU, ~7 s, 1 m red bar at left). Dims are bounding boxes in metres as imported, no scaling. Textures are 1k (potted_plant_02: 2k).

| prop | asset id | license | measured dims W x D x H (m) | polys (tris) | note |
|---|---|---|---|---|---|
| desk lamp | `desk_lamp_arm_01` | CC0 | 0.62 x 0.41 x 0.88 (Poly Haven's figure) | 25 710 | **Size mismatch** (DIMENSIONS: 0.18 base, 0.50 high). Clamp-on architect lamp, not banker's; rigged, so my own bbox (1.06 x 1.09 x 1.05) is inflated by rig helper shapes. Needs ~0.57x uniform scale. |
| desk lamp (alt) | `vintage_oil_lamp` | CC0 | 0.22 x 0.22 x 0.80 | 7 208 | Oil lamp, too tall (0.50 target) |
| pen + pencils | `stationery_supplies` | CC0 | 0.30 x 0.08 x 0.16 (whole group) | 4 412 | Pens, pencils, eraser, cup in one file; individual lengths not checked against 0.14/0.19. Not a fountain pen. |
| books | `book_encyclopedia_set_01` | CC0 | 0.55 x 0.16 x 0.24 (20 books) | 67 306 | OK vs shelf (0.20-0.28 tall, 0.02-0.04 thick). File has a 2 m "Sphere_stash" helper that must be deleted. |
| books (alt) | `decorative_book_set_01` | CC0 | 2.51 x 0.32 x 0.29 | 397 856 | 87 objects, far too heavy |
| notebook | `binder_notebook` | CC0 | closed 0.171 x 0.20 x 0.025; open 0.365 x 0.20 x 0.018 | 18 077 | Closed is slightly thicker than A5 (0.148 x 0.21 x 0.015); leather cover |
| notebook (alt) | `office_notepads` | CC0 | 1.10 x 0.66 x 0.02 (10 pads) | 666 | Per-pad size not checked |
| potted plant | `potted_plant_02` | CC0 | 0.70 x 0.66 x 0.84 | 69 806 | **Size mismatch** (0.375 x 0.35 x 0.45): scale ~0.54. Syngonium-type, 2k textures |
| potted plant (alt) | `potted_plant_01` | CC0 | 0.59 x 0.63 x 1.35 | 176 226 | Too big and too heavy |
| fern | `fern_02` | CC0 | 1.97 x 1.72 x 0.43 | 6 232 | Ground-cover fern, no pot; scale-down needed |
| vase | `ceramic_vase_01` | CC0 | 0.20 x 0.20 x 0.40 | 10 296 | **Size mismatch** (0.10 x 0.25): scale ~0.5 wide, 0.63 tall (non-uniform) |
| vase (alt) | `antique_ceramic_vase_01` | CC0 | 0.26 x 0.26 x 0.44 | 9 408 | Also too large |
| terracotta pot | `planter_pot_clay` | CC0 | 0.27 x 0.26 x 0.22 | 3 080 | Plausible; mossy/dirty look |
| wooden chair | `painted_wooden_chair_01` | CC0 | 0.43 x 0.54 x 0.96 | 724 | Plausible size; painted white |
| wooden chair (alt) | `WoodenChair_01` | CC0 | 0.69 x 0.66 x 2.27 | 19 992 | **Wrong scale in the asset** (2.27 m tall), needs ~0.4x |
| mug / cup | `tea_set_01` | CC0 | cup 0.107 x 0.133 x 0.067; set 0.92 x 0.48 x 0.17 | 40 296 | Porcelain tea cups, no mug |
| walnut | `black_walnut_veneer_01` (alt `walnut_veneer_02`) | CC0 | texture | - | 1k diffuse/rough/nor_gl |
| plaster | `white_plaster_02` (alt `plastered_wall_04`) | CC0 | texture | - | 1k diffuse/rough/nor_gl |

## No good free model found
- Persian rug (no rug model; closest textures are `floral_jacquard`, `quatrefoil_jacquard_fabric` on a plane)
- Leather desk blotter (no model; `brown_leather` texture on a box would do)
- Fountain pen (only the generic pens inside `stationery_supplies`)
- Push pins (nothing)
- Inkwell (nothing)
- Cork and brass materials (no Poly Haven texture; ambientCG blocked)
- Banker's lamp (none)

Not checked: the other Poly Haven assets were not exhaustively reviewed beyond a keyword search of names and tags.

## Hero furniture (`--int furniture`, scene/interior/furniture.py + wood.py; LAYOUT=headon2 only)
Replaces the box-built desk, chair, bookcase carcass, cork-board frame, desk lamp and clock case. The clock's dial plate, moon arch, dial glass, hands, pendulum, weights and glass are kept exactly (`Clock_Dial` is the original mesh cut down to the dial). Books, rug, glass, inkwell untouched.
Poly Haven was searched first (522 models): nothing fits a 19th/early-20th c. walnut/chestnut Piedmont study at these sizes (rejected: `painted_wooden_chair_01/02` painted white and ~700-1200 tris; `WoodenChair_01` 2.27 m tall, wrong proportions; `wooden_bookshelf_worn`, `vintage_cabinet_01`, `drawer_cabinet`, `WoodenTable_*` are free-standing or industrial, not a 1.42 m built-in under a window or a writing desk; `desk_lamp_arm_01` is a clamp-on architect's lamp; `vintage_grandfather_clock_01` is the original, kept only for the dial). ambientCG was unreachable (proxy 403); BlenderKit and Sketchfab need accounts, not tried. So the pieces are modelled in code.

| piece | how | licence |
|---|---|---|
| wood (all pieces) | `black_walnut_veneer_01` (Poly Haven, diffuse/roughness/normal, tinted to walnut/chestnut, grain along U per part, ring-pattern end grain, varnish coat that wears off at arrises and in worn patches) | CC0 |
| dial plate, moon arch, dial glass (`Clock_Dial`) | cut out of the existing `assets/clock.blend`, from Poly Haven `vintage_grandfather_clock_01` | CC0 |
| desk, chair, bookcase, board frame, lamp, clock case | own code (no third-party geometry) | project |

Construction: desk = 3-plank top with thumbnail edge and 0.3-0.5 mm dents, 4 turned legs on square pommels, tenoned aprons with draw-bore pegs, drawer with turned knobs and brass escutcheon, H stretcher. Chair = 3-plank dished and worn seat, turned front legs, raked square rear posts, tenoned rails with pegs, turned stretchers and spindles, arched crest. Bookcase = frame-and-panel sides, shiplap back, face frame, cove-moulded top rail, shelf-pin holes at 32 mm and brass pins, middle shelf sagging 3 mm (books on it are lowered to follow). Frame = mitred swept ogee moulding. Lamp = turned brass student lamp, green translucent shade, emissive bulb (on when the sun is low, as before). Clock case = foot/cap/crown mouldings swept round the plan, frame-and-panel base, door round the waist glass, arched dial frame, turned columns, finials. Every edge is bevelled; parts carry 0.03-0.1 deg / 0.2-0.3 mm of out-of-square (except the clock case, which is plumb).

### v2 (`scene/interior/chair.py`, `cork.py`, `wood.py`, `furniture.py`; `INT_QUALITY=preview|final`, default preview)
- **Chair:** Piedmont country *sedia impagliata*. No Piedmont measured drawing was found; proportions follow typical Italian rush/straw chairs (seat 45-46 cm high, ~47 cm wide, 1stdibs listings): seat 44.2 cm at the front edge / 45.4 cm at the centre, 44 cm wide at the front legs, 36 cm at the back, 39 cm deep, 92.5 cm overall. Turned front legs with a knob above the seat, steam-bent rear posts (3 deg rake below the seat, 11 deg above, swept along the bend), round seat rails, double front and side rungs plus one back rung, three curved back slats (top one arched). Rush seat at final: 165 twisted two-ply cords (88k faces) in the four-triangle weave: each cord wraps over its rail and runs perpendicular to it to the corner-to-centre seam, domed 12 mm. Preview: domed proxy surface. Grime (darker, oily) on the post tops, top slat, front rungs and front rush edge.
- **Wood (all pieces):** matte wax, no varnish coat. Per object (Object Info Random): UV offset, grain scale, 4D streak noise, hue/value; texlab `TL_WoodPores` darkens pores; AO darkens corners; arrises rub lighter; roughness clamped to 0.42-0.72. Desk top (`WalnutTop`): 1.8 mm 3-segment bevels, faint coat only in the forearm wear zone, glass water rings (whitish haze, +0.3 roughness) and two `TL_MicroScratches` layers (+0.25 roughness).
- **Cork board:** final: 1 mm micro-mesh (954k verts) displaced into 2-5 mm granules (domed, tilted, crevices, 4 % pitted) with real pin holes (under every tack + 45 empty ones); preview: flat box + Voronoi shader. Frame: four mitred moulding sticks with 0.4 mm open mitres (end grain shows), one stick 0.3 mm proud, worn bottom rail. Push pins are now 10.5 mm domed brass tacks at the same positions. Notes: mesh untouched (overlay vertices), paper fibre (`TL_PaperFibre`), slight subsurface, 0.15 mm solidify; final adds subdivision (corners preserved).
- **Lamp:** cased shade as one closed 2.4 mm shell: outer faces green glass (transmission), inner faces and the cut rim white opal (diffuse + translucent + faint warm emission when lit). Brass (`BrassAged`, used by all brass in the room): tarnish mottling heavier in crevices, brushed roughness, `TL_Fingerprint` oil prints.
- `finish_materials` (quality=final grunge) skips these materials so their roughness stays in range.
