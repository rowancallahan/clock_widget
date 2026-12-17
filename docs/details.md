# Photographic micro-details: Langhe study (LAYOUT=headon2, 15 July 20:30)

Default camera: x 1.62, y -0.5, z 1.4, yaw 6, hfov 82, 2880×1864. At the window wall (about 3.3 m away) **1 px ≈ 2.1 mm**, and on the desk top (about 2.8 m) 1 px ≈ 1.8 mm.
So anything under about 3 mm only shows as a change in shading. Anything over about 1 cm shows its shape. Visible floor is only the strip x −1.7…−0.9 by the window wall; the rest is below the frame.

How to read the tables:
- **Payoff** is for the default camera: **H** changes how the whole frame reads, **M** is noticed when someone looks at that area, **L** shows only in close-ups or the GPU 2880 frame.
- **Cost** is S (< 30 lines), M (30–100 lines), L (new system).
- **Owner**: **D** = `scene/interior/details.py` (this branch, implemented). **→X** = hand off to agent X (see the handoff list at the end).
- Build methods: *decal* = alpha-textured quad 0.4–0.8 mm off the surface, with the texture in `scene/interior/details_tex/`. *geo* = modelled. *shader* = node edit on the owner's material. *texlab* = a node group from `scene-texlab/scene/texlab/nodes.py` (`scratches`, `dust`, `fingerprint`, `wood`, `leather`, `plaster`, `paper`, `stone`) hooked with `nodes.hook()`.

## Ranked shortlist (payoff ÷ cost)

| # | Detail | Payoff | Cost | Owner | Status |
|---|---|---|---|---|---|
| 1 | Surface wiring: twisted cloth flex on porcelain knobs high on the window wall (above the lintel; run height = highest with ≥3 mm clearance from everything, ray-cast checked), round junction box, drop beside the cork board to a rotary switch | H (a 3.6 m line across the top of the frame) | M | D | done |
| 2 | Wall calendar: July 1974 stationer's calendar (scene-coherence: Monday 15 July 1974) on the old picture nail, today circled in red pencil | H | M | D | done |
| 3 | Ghost of a removed frame (cleaner, less yellowed rectangle with a dust line on top) behind the calendar | M | S | D | done |
| 4 | Enamel tin thermometer between the clock and the window (unbranded face) | M | S | D | done |
| 5 | Window espagnolette (cremonese): painted rod along the meeting stile with keepers, aged brass rosette and lever | M | S | D | done |
| 6 | Sepia postcard on a pin, santino tucked behind the cork-board frame | M | S | D | done |
| 7 | Hairline plaster cracks from the window-head (lintel) corners and from the cornice down the W/N corner | M | S | D | done |
| 8 | Nail holes and lighter filler patches on the plaster | L–M | S | D | done |
| 9 | Fruit on the bookcase top: terracotta bowl (honey glaze, roughness 0.3, pooled glaze, rim chip); a compact conical bunch of white table grapes lying on its side (tapered rachis + shoulder laterals, 4–8 mm pedicels, berries packed best-of-K so neighbours touch, stalk built to follow the bowl, slump + pedicel swing; asserted: no interpenetration, ≥70 % of berries within 1 mm of a neighbour, ≥8 resting on bowl/apple, envelope ≤1.6× the berry box, peduncle ≤25 mm resting on the rim); bowl apple; cut apple + 1/8 wedge lying on its skin (core, ring, locule walls, pips, oxidation, wet faces, matte lenticels) | M–H | M | D (fruit.py) | done |
| 10 | Dip pen (lacquered holder, cork grip, steel nib) on the papers, with an ink blot | L–M | S | D | done |
| 11 | Matchbox, tray half open, generic "Fiammiferi di sicurezza · Monopolio di Stato" label (no price: a 1974 price is unverified), two spent matches | L–M | S | D | done |
| 12 | Reading glasses, lenses down on the notebook, temples folded | L–M | S | D | done |
| 13 | Clock winding crank on the bookcase top, with a faint glass ring beside it | L | S | D | done |
| 14 | Wine-glass ring on the desk top | L | S | D | done |
| 15 | Old cobwebs (no spider) in both upper window-wall corners and a dusty strand hanging from a beam (kept subtle); two backlit threads across the top-left corner of the window opening, the one place a web reads | L–M | M | D | done |
| 16 | Dulled floor strip in front of clock and bookcase: scratches, grit along the skirting, black scuffs | L (mostly hidden by the rug) | S | D | done |
| 17 | Debossed gilt Italian lettering on spines, sun fade on the window side | H | M | →props | handoff |
| 18 | Drawer pulls and keyhole escutcheons with patina; worn finish around them | M | M | →furniture | handoff |
| 19 | Dust on up-facing tops (bookcase, clock hood, dado/skirting caps, cornice, beams, frames) with clean footprints under the crank key and where a glass stood | M | S | D (grime2) | done |
| 20 | Rug: traffic wear, lifted corner, uneven fringe | M | M | →props | handoff |

## Per-object inventory

### Room shell: plaster walls (lime, above the 1.10 dado)
| Detail | Build | Payoff | Owner |
|---|---|---|---|
| Hairline cracks from lintel corners (stress cracks run at 30–60° from opening corners) | decal `crack1/2`, light grey core plus lifted-lip highlight | M | D |
| Vertical settlement crack in the W/N corner under the cornice | decal | L–M | D |
| Nail holes (2–3 mm dark, crumbled rim) | decal `hole` | L | D |
| Filled holes: lighter, slightly proud filler blobs, flatter sheen | decal `patch` (+ roughness −0.1 if moved into the plaster shader) | L | D |
| Ghost of a removed picture: cleaner rectangle, grey dust line on its top edge | decal `ghost` | M | D |
| Trowel sweeps 30–60 cm, value ±10 % | texlab `plaster` on PlasterUp | M | →walls |
| Damp tide line / salts low on the outer wall | shader mask by z and distance to the outer wall | L (hidden by the dado) | →walls |
| Soot/heat plume above the desk lamp | decal `soot` | L | D (grime2) |
| Lighter paint outline around switch and junction box (repainted round them) | decal ring | L | D (not done) |
| Hand-grease halo round the switch, darker + glossier | decal `grease` | L | D (grime2) |

### Ceiling, beams, planks, cornice
| Detail | Build | Payoff | Owner |
|---|---|---|---|
| Cobwebs in corners, dust clumps on threads | geo curves r 0.2–0.3 mm (`Det_Web*`) | L–M | D |
| A single dusty strand hanging from a beam, catching backlight | geo curve + dust ball | L | D |
| Adze facets and checking (drying cracks along the grain) on beams | displacement + texlab `wood` | M | →walls |
| Hand-forged nail heads where planks cross joists, rust bleed | geo discs + decal stain | L | →walls |
| Gaps between planks with darker shadow and dust fringe | geo | M | →walls |
| Dust on beam tops and the cornice lip | grime2 | L | D (grime2) |
| Old whitewash splashes on the beam sides near the plaster line | decal | L | →walls |

### Floor (cotto / boards)
| Detail | Build | Payoff | Owner |
|---|---|---|---|
| Dulled foot-traffic strip, scratches, grit along the skirting, black shoe scuffs | decal `floorwear` | L | D |
| Cotto: chipped tile corners, varying grout depth, waxed sheen worn off in the walking path | geo + roughness map | M | →object-audit (floor) |
| Chair-leg drag arcs (would be under the rug here) | decal | L | none |
| Threshold worn hollow at the door (N wall, out of frame) | displacement | L | →object-audit (door) |

### Wainscot, skirting, dado
| Detail | Build | Payoff | Owner |
|---|---|---|---|
| Chair-back dents and rubs on the N dado rail | decal `dents`, alpha as bump depth | L | D (grime2) |
| Paint or wax build-up in moulding quirks | AO-driven shader | M | →walls |
| Dust on the skirting and dado caps | grime2 normal-z dust layer | M | D (grime2) |
| Visible scarf joint or nail heads on the skirting | geo | L | →object-audit |
| Brush marks across panel grain | bump | L | →walls |

### Window, reveal, sill, glass, shutters
| Detail | Build | Payoff | Owner |
|---|---|---|---|
| Cremonese rod, keepers, brass handle with hand-worn bright grip | geo `Det_Crem*` | M | D |
| Paint slop on the glass edge, putty bevels | geo / decal | L | →walls |
| Glass: faint dust, rain-dried spots, slight waviness (old cylinder glass) | shader on glass: noise in normal + roughness | M (catches the low sun) | →walls |
| Hinges (bandelle) and scuri hooks | geo | L | →walls |
| Chipped paint on the sill and frame bottom rail, grey wood showing | texlab `scratches` on frame | M | →walls / object-audit (sills) |
| Pot ring or terracotta saucer stain on the stone sill | decal `ring` reuse | L | →object-audit (sills) |

### Clock
| Detail | Build | Payoff | Owner |
|---|---|---|---|
| Winding crank left nearby | geo `Det_CrankKey` | L | D |
| Dial: crazing and age-yellowing, worn paint round the winding holes | texlab crazing | M | →furniture |
| Finger-worn spot on the hood door edge | shader | L | →furniture |
| Hood top dust | grime2 | L | D (grime2) |

### Desk, chair, bookcase
| Detail | Build | Payoff | Owner |
|---|---|---|---|
| Drawer pulls / keyhole escutcheons with patina | geo | M | →furniture |
| Screw heads with randomised slot angles in hardware | geo | L | →furniture |
| Ink stains and burn mark on the desk top | decal | L–M | D (ring done), →furniture |
| Wine-glass rings | decal `ring` | L | D |
| Chair: worn seat front edge, darkened where hands grip | shader | L | →furniture |
| Bookcase: shelf sag under book weight (2–4 mm over 1.4 m) | geo bend | L | →furniture |

### Books
| Detail | Build | Payoff | Owner |
|---|---|---|---|
| **Debossed Italian lettering on spines** (gilt in recess, rubbed off on the high points), titles such as "Il Barolo", "Codice Civile", "Manuale del Viticoltore" | bump from text texture + metallic mask | H | →props |
| Sun fade on the window-side spines, head/tail rubbing, cocked spines | shader | M | →props |
| Paper strips or a postcard used as bookmarks sticking out | geo quads | M | →props |
| Dust on page tops | texlab `dust` | L | →props / grime |

### Cork board, notes, pins
| Detail | Build | Payoff | Owner |
|---|---|---|---|
| Santino: chromolitho print (faded colours, litho grain, misregistration), metallic gilt border, curled card, rubbed corner, tucked behind the frame | curled grid + `santino`/`santino_gilt` | M | D |
| Sepia postcard on a pin | decal `postcard` + pin | M | D |
| Old pin holes in the cork where notes were (dark dots) | exists (`PinHole`) | L | built-in |
| Sun-faded rectangles where notes were removed | shader mask | L | →props |

### Lamp, desk items
| Detail | Build | Payoff | Owner |
|---|---|---|---|
| Dip pen + ink blot | geo + decal | L–M | D |
| Matchbox, spent matches | geo + decal | L–M | D |
| Reading glasses: clear smudged lenses (IOR 1.5, no shadow), 0.7 mm tarnished wire rims | geo | L–M | D |
| Cloth lamp flex twisted, plugged into a period socket | geo | M | →object-audit (lamp cable) |
| Lamp shade inner scorch / dust | shader | L | →furniture |

### Rug, plant, pot
| Detail | Build | Payoff | Owner |
|---|---|---|---|
| (paper ball removed at the user's request) | – | – | – |
| Rug traffic wear, curled corner, fringe knots | geo + shader | M | →props |
| Terracotta pot: efflorescence ring, saucer water stain, a fallen leaf | shader + geo | L | →props |
| Plant: one yellowing leaf, dusty upper faces | shader | L | →props |

### Exterior near field (seen through the window)
| Detail | Build | Payoff | Owner |
|---|---|---|---|
| Geranium box on the outer sill: spent flowers, soil splash on the stone | geo | M | →ext-meadow |
| Wire/vine tie on the nearest post, a swallow-free gutter line | geo | L | →ext-vineyard |

## What `details.py` does

- Enable it with `build.py --int details` (headon2 only). The hook signature is `apply(B, room, el=None, az=None)`. Tested on scene-layout fdabfab with `--int furniture,details,coherence`; `assert_dimensions` passes.
- The chair-back dents go on the N dado rail when there is panelling, and on the limewashed dado band at 0.92 m when there isn't (scene-layout `WAINSCOT=a`).
- It adds only `Det_*` objects (about 250).
- Surface heights and wall faces are found by ray casts, and every expected hit asserts (`Paper*`, `Desk*`, `Cork*`). If another agent moves an object, the build fails at that line instead of floating a prop.
- Textures are committed in `scene/interior/details_tex/` and come from `details_tex.py` (PIL, Liberation Serif, Caveat). The build therefore needs no system fonts.
- Close-ups: `python scene/interior/details_previews.py <built.blend> scene/previews [spp]` writes `details_<name>.png` and `details_contact_sheet.png`.

Known limits:
- Cobweb threads are 0.2–0.3 mm. At draft resolution they are almost invisible; at the 2880 GPU final they show as glints in the window backlight.
- The floor-wear strip is mostly under the rug at the default camera.
- Every turned (lathe) part is 0.3–1 % out of round; glossy porcelain, enamel, bakelite, lacquer and glass get roughness-only wear (wipes, polish).
- `--int` hook: `build.py` calls `apply(B, room, el, az)`. `scene-hero-furniture` is merged into this branch, and `furniture.apply` is now `(B_, room, el=None, az=None)`. `--int furniture,details` and `--int details` both build and pass `assert_dimensions`.
- `grime2.py` (called last by `details.apply`) copies a material before dusting it when the material is also used by an object that should stay clean (e.g. Walnut on the desk), and assigns the copy at object level.

## Handoff (for the parent to route; no messages were sent)

- **props (books, rug, plant):**
  - Debossed gilt Italian lettering on book spines, worn on the high points.
  - Sun fade on window-side spines.
  - Bookmarks sticking out.
  - Dust on page tops.
  - Rug traffic wear, curled corner, fringe.
  - Pot efflorescence and saucer stain.
  - One yellowing leaf.
- **furniture (desk, chair, bookcase, clock case, lamp):**
  - Drawer pulls and keyhole escutcheons with patina and worn finish round them.
  - Randomised screw-slot angles.
  - Shelf sag.
  - Chair seat-edge wear.
  - Clock dial crazing and worn winding holes.
  - Lamp shade scorch.
  - Merge note: `--int` hook signature (above).
- **walls (plaster, beams, window, reveal):**
  - Trowel sweeps.
  - Beam adze facets and checking.
  - Plank gaps, forged nail heads.
  - Old glass waviness and dust.
  - Putty and paint slop.
  - Hinges and scuri hooks.
  - Chipped frame paint.
  - Paint build-up in wainscot quirks, chair-back dents on the dado.
  - Note: my cracks start at `WIN_TOP + 0.17`, the end of the scene-walls lintel.
- **object-audit (floor, skirting, door, switch/socket, lamp cable, sills):**
  - Cotto chipped corners and the worn wax path.
  - Threshold hollow.
  - Lamp flex in twisted cloth to match `Det_Flex*`.
  - Sill pot-ring.
  - The `Det_` wiring ends at its own rotary switch on the W wall. Their S-wall switch and socket are untouched.
- **grime:** dust tuned in round 4 (beige film, partial clean footprint under the key, softer glass disc). Taken over in round 2 (`scene/interior/grime2.py`): dust on tops with clean footprints, soot above the lamp, hand grease by the switch, chair-back dents. Still open for the grime owner: soot/grease for the object-audit S-wall switch, dust on book page tops.
