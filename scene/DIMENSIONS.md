# Study: exact real-world dimensions (metres). build.py must assert these (±2 %).

Human reference: the camera eye is at 1.62 m (a standing adult). The horizontal view is 65-80° (wider looks stretched and shrinks everything); the camera is computed from the room constants (solve_camera in build.py) so the clock, window and cork board with both sheets are in frame and the south window is not.

| Item | W | D | H | Placement | Blender objects |
|---|---|---|---|---|---|
| Room (interior) | 3.60 | 4.20 | 2.70 ceiling | corner room; window wall in front, south window on the left [layout:default,headon] | Floor,Ceiling |
| Room, LAYOUT=headon2 | 3.80 | 3.40 | 3.10 ceiling | converted-cascina height; WAINSCOT=b (default, user's pick): panelling to 1.10 in faded chalky salvia distemper, worn at arrises, the chair rail and near the floor; panels split at the window jambs, stop 0.05 under the stone sills; WAINSCOT=a: limewash to the floor with a painted dado band; no cornice; window wall 3.80 long [layout:headon2] | Floor,Ceiling |
| Ceiling beams (travi), LAYOUT=headon2 | 3.38 | 0.21 | 0.245 | bbox incl. bow and adze relief; nominal section 0.18 W x 0.22 D; 4 hewn chestnut beams along the room depth at y = -1.38, -0.46, 0.46, 1.38; ends bedded in plaster pockets 15 mm in front of each wall plane (RX - 2 x 0.015 = 3.37, farm.BEAM_END); underside at 2.85 (bow/adze/checks from lookdev/hifi.py) [layout:headon2] | Beam_0 |
| Ceiling planks (assi), LAYOUT=headon2 | — | 0.17–0.29 | 0.03 | across the beams (along y), 3–9 mm gaps, butt joints over beams, 2 nail heads per plank per beam (CeilNails) [layout:headon2] |  |
| Cotto floor, LAYOUT=headon2 | 0.30 | 0.15 | 0.02 | running bond, 6 mm lime joints (Floor plane = mortar at z 0); tile tops +1.6–3.6 mm, ±3 mm outline jitter; ~5 % chipped, ~3.5 % repaired; waxed wear path door→chair→desk (lookdev/farm.py) [layout:headon2] |  |
| Window joinery, LAYOUT=headon2 | — | 0.07 frame / 0.045 sash | — | fixed frame 0.06 face x 0.07 deep in the stone reveal; two casement leaves, inner face 0.015 behind the frame face; stiles/top rail 0.055, bottom rail 0.075, 2 glazing bars per leaf (0.03 nose); rebate 0.010, glass inner face 0.010 behind the sash face, 2 mm gap; 45° putty bead 9 mm; 2 iron hinges per leaf, lever handle on the meeting stile (lookdev/farm.py sash) [layout:headon2] |  |
| Window glass, LAYOUT=headon2 | — | 0.004 | — | cylinder glass IOR 1.52, one pane per light (2 leaves x 3), waviness 0.5–1.5 mm at 5–15 cm per pane, flat in the last 3 cm; rain spots outside, paint slop past the bead inside [layout:headon2] |  |
| Wall panelling | — | 0.02 | dado rail at 0.90, skirting 0.15 | stiles 0.10, panels 0.45–0.60 wide |  |
| Main window (opening) | 1.50 | 0.30 reveal | 1.50 | sill top at 0.85, head at 2.35; mullions 0.05 |  |
| Window sill board | 1.60 | 0.22 | 0.03 | [layout:default,headon] | Win_Sill |
| Window sill, LAYOUT=headon2 (pietra di Langa stone) | 1.50 | 0.48 | 0.05 | top at 0.75, slopes 6 mm toward the room; sits in the jambs; front flush with the plaster face [layout:headon2] | Win_Sill |
| Window wall, LAYOUT=headon2 | — | 0.60 | — | stone wall (WALL_T 0.60, docs/interior-style.md s4); splayed opening: outer face 1.15 x 1.40, inner face 1.42 x 1.50; south window 0.71 x 1.50 outer, 0.85 x 1.60 inner; frame set 0.15 m in from the outer face (0.45 inner reveal), mullions 0.045, 6 panes (3 x 2); plaster returns with 25 mm rounded arris; 2 scuri leaves of 0.35 per side folded in the reveal; hewn-chestnut timber lintel 0.14 high set flush (5 mm behind the plaster face), plaster lapping its sides and top by 12 mm (Lintel_*) [layout:headon2] | |
| Grandfather clock | 0.60 | 0.28 | 2.10 | back 0.015 from the wall; dial Ø 0.30 centred at 1.70 | Clock_Body |
| Desk | 1.40 | 0.70 | 0.75 | against the right wall, 0.02 gap | Desk_* |
| Desk lamp | 0.18 base | — | 0.50 | | DeskLamp* |
| Pen / pencil | 0.008 Ø | — | 0.14 / 0.19 long | lying on the desk | Pen |
| Notebook (A5) | 0.148 | 0.21 | 0.015 | | Notebook* |
| Paper on desk (Letter) | 0.216 | 0.279 | — | | Paper_0 |
| Vase | 0.10 | — | 0.25 | | Vase* |
| Plant pot + plant | 0.375 | 0.35 | 0.45 | | DeskPlant* |
| Cork board + frame | 1.20 | 0.03 | 0.90 | centre 1.60 above floor on the right wall, ≥0.12 above the desk | CorkBoard,BoardFrame_* |
| Note sheets (US Letter) | 0.216 | — | 0.279 | 2 sheets, portrait, pinned at the top | Note_0 |
| Low book shelf (under window) | 1.20 | 0.30 | 0.55 | books 0.20–0.28 tall, 0.02–0.05 thick [layout:default] | LowShelf |
| Main window, LAYOUT=headon (opening) | 1.30 | 0.30 reveal | 1.40 | sill top 0.85, head 2.25; clock gap 0.20 [layout:headon] |  |
| Library bookcase under window | 1.42 | 0.30 | 0.69 | 2 shelves, board pitch 0.33, boards/sides 0.03, books 0.15–0.28 tall, 0.02–0.05 thick [layout:headon,headon2] | BkUnder_* |
| Library bookcase right of window | 0.75 | 0.30 | 2.01 | 6 shelves, board pitch 0.33, 0.20 right of the window opening, flush to the panelling [layout:headon] | BkTall_* |
| Main window, LAYOUT=headon2 (opening) | 1.42 | 0.30 reveal | 1.50 | y -1.04..0.38 on the window wall, sill top 0.75, head 2.25; clock gap 0.18 [layout:headon2] |  |
| South window, LAYOUT=headon2 | 0.85 | 0.30 reveal | 1.60 | left wall x -0.42..0.43, only its window-wall jamb peeks in at the left frame edge (camera 1.62,-0.5,1.40 yaw 6 hfov 82), sill 0.75, head 2.35 [layout:headon2] |  |
| Desk, LAYOUT=headon2 | 1.40 | 0.70 | 0.75 | on the window wall right of the window, y 0.43..1.83, board above [layout:headon2] | Desk_* |
| Cork board + frame, LAYOUT=headon2 | 1.20 | 0.03 | 0.90 | window wall above the desk, centre 1.60 high, bottom 0.40 above the desk top, faces the camera [layout:headon2] | CorkBoard,BoardFrame_* |
| Wooden desk chair, LAYOUT=headon2 | 0.44 | 0.42 | 0.95 (seat 0.45) | pulled out 0.2 from the desk, turned 15 deg [layout:headon2] |  |
| Armchair (later) | 0.80 | 0.85 | 1.00 (seat 0.45) | |  |
| Rug (muted Persian: red field, indigo medallion, ochre) | 2.00 | 3.00 | 0.021 | knotted pile body (8 mm pile, up to 8 mm waves, one corner curled up 18 mm) incl. 0.028 kilim ends; twisted fringe (RugFringe, not measured) adds 0.075 beyond each short end [--int rug] | Rug |
| Glass tumbler of water, LAYOUT=headon2 | 0.071 | 0.071 | 0.094 | desk, window end, in the localised 20:30 shaft; wall 2.8 mm, water to 71 mm [layout:headon2] | GlassTumbler |
| Glass carafe of water, LAYOUT=headon2 | 0.097 | 0.097 | 0.248 | desk, window end, 0.18 from the tumbler; wall 3 mm [layout:headon2] | GlassCarafe |
| Glass inkwell with ink, LAYOUT=headon2 | 0.07 | 0.07 | 0.06 | desk, far end, dip pen (0.15 long) beside it [layout:headon2] | Inkwell |

Notes (build.py): the clock asset is 0.626 wide x 2.19 tall, so at H 2.10 uniform in the dial plane W is 0.60 (squeezing W to 0.50 would make the dial oval and shear the hands); depth is squeezed to 0.28. The plant's leaves spread to 0.375 (0.20 is the pot). Floor and Ceiling are zero-thickness planes so floor..ceiling measures exactly 2.70. "Pen" stands in a cup (0.008 across, 0.14 tall); pencils and the black pen lie on the desk.
