# Study: exact real-world dimensions (metres). build.py must assert these (±2 %).

Human reference: the camera eye is at 1.62 m (a standing adult). The horizontal view is 65-80° (wider looks stretched and shrinks everything); the camera is computed from the room constants (solve_camera in build.py) so the clock, window and cork board with all 4 sheets are in frame and the south window is not.

| Item | W | D | H | Placement | Blender objects |
|---|---|---|---|---|---|
| Room (interior) | 3.60 | 4.20 | 2.70 ceiling | corner room; window wall in front, south window on the left [layout:default,headon] | Floor,Ceiling |
| Room, LAYOUT=headon2 | 3.80 | 3.40 | 3.10 ceiling | converted-cascina height; walnut wainscot to 1.10 (dado rail), warm lime plaster above, beams kept; window wall 3.80 long [layout:headon2] | Floor,Ceiling |
| Wall panelling | — | 0.02 | dado rail at 0.90, skirting 0.15 | stiles 0.10, panels 0.45–0.60 wide |  |
| Main window (opening) | 1.50 | 0.30 reveal | 1.50 | sill top at 0.85, head at 2.35; mullions 0.05 |  |
| Window sill board | 1.60 | 0.22 | 0.03 | | Win_Sill |
| Grandfather clock | 0.60 | 0.28 | 2.10 | back 0.015 from the wall; dial Ø 0.30 centred at 1.70 | Clock_Body |
| Desk | 1.40 | 0.70 | 0.75 | against the right wall, 0.02 gap | Desk_* |
| Desk lamp | 0.18 base | — | 0.50 | procedural banker's-style lamp [props:off] | DeskLamp* |
| Desk lamp, --props | 0.32 | 0.17 | 0.42 | Poly Haven `desk_lamp_arm_01` clamp-on architect lamp scaled to 0.42 high (0.36-0.45), footprint follows from the asset [props:on] | DeskLamp* |
| Pen / pencil | 0.008 Ø | — | 0.14 / 0.19 long | lying on the desk | Pen |
| Notebook (A5) | 0.148 | 0.21 | 0.015 | | Notebook* |
| Paper on desk (Letter) | 0.216 | 0.279 | — | | Paper_0 |
| Vase | 0.10 | — | 0.25 | | Vase* |
| Plant pot + plant | 0.375 | 0.35 | 0.45 | | DeskPlant* |
| Cork board + frame | 1.20 | 0.03 | 0.90 | centre 1.60 above floor on the right wall, ≥0.12 above the desk | CorkBoard,BoardFrame_* |
| Note sheets (US Letter) | 0.216 | — | 0.279 | 4 sheets, portrait, pinned at the top | Note_0 |
| Low book shelf (under window) | 1.20 | 0.30 | 0.55 | books 0.20–0.28 tall, 0.02–0.05 thick [layout:default] | LowShelf |
| Main window, LAYOUT=headon (opening) | 1.30 | 0.30 reveal | 1.40 | sill top 0.85, head 2.25; clock gap 0.20 [layout:headon] |  |
| Library bookcase under window | 1.30 | 0.30 | 0.69 | 2 shelves, board pitch 0.33, boards/sides 0.03, books 0.15–0.28 tall, 0.02–0.05 thick [layout:headon,headon2] | BkUnder_* |
| Library bookcase right of window | 0.75 | 0.30 | 2.01 | 6 shelves, board pitch 0.33, 0.20 right of the window opening, flush to the panelling [layout:headon] | BkTall_* |
| Main window, LAYOUT=headon2 (opening) | 1.30 | 0.30 reveal | 1.40 | y -1.02..0.28 on the window wall, sill top 0.85, head 2.25; clock gap 0.20 [layout:headon2] |  |
| South window, LAYOUT=headon2 | 0.85 | 0.30 reveal | 1.50 | left wall x -1.30..-0.45 (between clock and camera), sill 0.85, head 2.35 [layout:headon2] |  |
| Desk, LAYOUT=headon2 | 1.40 | 0.70 | 0.75 | on the window wall right of the window, y 0.43..1.83, board above [layout:headon2] | Desk_* |
| Cork board + frame, LAYOUT=headon2 | 1.20 | 0.03 | 0.90 | window wall above the desk, centre 1.60 high, bottom 0.40 above the desk top, faces the camera [layout:headon2] | CorkBoard,BoardFrame_* |
| Wooden desk chair, LAYOUT=headon2 | 0.44 | 0.42 | 0.95 (seat 0.45) | pulled out 0.2 from the desk, turned 15 deg [layout:headon2] |  |
| Armchair (later) | 0.80 | 0.85 | 1.00 (seat 0.45) | |  |
| Rug (muted Persian: red field, indigo medallion, ochre) | 2.00 | 3.00 | 0.01 | | Rug |

Notes (build.py): the clock asset is 0.626 wide x 2.19 tall, so at H 2.10 uniform in the dial plane W is 0.60 (squeezing W to 0.50 would make the dial oval and shear the hands); depth is squeezed to 0.28. The plant's leaves spread to 0.375 (0.20 is the pot). Floor and Ceiling are zero-thickness planes so floor..ceiling measures exactly 2.70. "Pen" stands in a cup (0.008 across, 0.14 tall); pencils and the black pen lie on the desk.
