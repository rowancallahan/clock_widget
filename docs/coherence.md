# Coherence audit

**Year: 1974.** 15 July 1974 is a Monday (lunedì), and 1 July is a Monday too, so the calendar grid starts in the first column. The reformed (post-1969) saints' calendar applies. Summer time (ora legale) was in force in 1966–1980. The sun table (`sun_langhe_2026-07-15.csv`) is close enough geometrically for that.

**Persona.** The owner is better-off and retired to this cascina. They do not farm: a local vigneron leases and works the vineyard. The study belongs to someone who reads, writes letters and keeps lists. Every verdict below applies these rules:
- Lots of books, maybe a few on wine or local history.
- No farm tools or ledgers; at most one souvenir-like item.
- House upkeep is tidy but casual, with some decline (fading, chips).
- A few potted plants are fine.

**Runtime fixes.** `scene/coherence.py` makes the small fixes at build time. Put it last in both hooks: `--int furniture[,details,books,rug],coherence --ext [...,]coherence`. It only touches objects that exist, so it is safe on any branch. Preview: `scene/previews/coherence_room_2030.png` (headon2, 20:30, 32 samples, `--int furniture,coherence --ext coherence`).

Verdicts: ok, fix, remove, done. **done** means `coherence.py` fixes it at runtime; the owner should still fix the source.

## Interior

| Item | Verdict | Why | Owner branch | Concrete fix |
|---|---|---|---|---|
| Pinned notes text | done | Were "call the vet" and "pay rent": English, and a farmer or tenant voice | scene-layout (build.py:709) | Now "notaio / ore 11" and "lettera / a Pina". Owner: change `NOTE_TODO` to match |
| Note paper | done | US Letter size and legal-yellow paper; Italy used A4 / carta da lettere | scene-layout (build.py:772,813) | Paper colour changed to warm white. Owner: resize notes and `Paper_*` to A4, 0.210 × 0.297 |
| Note font (Caveat) | fix | 2010s marker-style script | scene-layout, scene-details | Draw pencil/ink strokes, or use a period copperplate-like hand. Keep it small |
| Notebook elastic band | done (hidden) | Moleskine look (1997+) | scene-layout (build.py:680) | Delete `Notebook_band`; use a cloth- or leather-bound taccuino |
| Pencils: yellow, brass ferrule, pink eraser | done | American school pencil | scene-layout (build.py:646) | Yellow is now dark varnish; ferrule and eraser hidden. Owner: delete them in `pencil()` |
| Push pins: pink, orange | done | Read 1990s+ | scene-layout (build.py:814) | Recoloured red and white. Owner: prefer brass drawing pins (puntine) |
| Fountain pen, inkwell, pen cup | ok | Right for a letter-writer | – | – |
| Desk lamp (base build): orange Anglepoise-type | ok | 1930s+ design, plausible in 1974 | – | Replaced by `--int furniture` |
| Desk lamp (hero): brass, green glass dome | ok | Electrified 19th-c. lamp, inherited | scene-layout (furniture.py) | Optional: an opal-white or amber dome reads more Italian than "banker's green" |
| `DeskLampLight` position | fix | Light still sits at the old-layout spot (-1.55, 1.75, 1.0), so the glow appears in the right corner, not at the lamp | scene-layout (build.py:1827-1832) | Place the point light at `DeskLampBulb`'s world location. Cannot be done from a hook: `lamp_light` runs after `--int`/`--ext` |
| Ceiling light | fix | Light with no fixture | scene-layout (build.py:931) | Add a simple glass or brass pendant, or drop the light |
| Clock dial event slices | ok | A widget feature, not period; intentional | – | – |
| Longcase clock | ok | Inherited; a French/Comtoise-style case would be more local | scene-layout (furniture.py) | Optional |
| Rug (Persian, knotted) | ok | Inherited oriental rug in a better-off house | scene-hero-props (rug.py) | Fringe colour: dark brown → ivory cotton (0.75,0.70,0.58) so it cannot read as hair |
| Shelf books (scene-layout) | ok | Blank spines; colours plausible | – | – |
| Book titles | fix | All English ("THE HISTORY OF ENGLAND", "MOBY-DICK", "JANE EYRE" …) | scene-hero-props (books.py:19-21) | Italian titles and forms: "I PROMESSI SPOSI", "CANTI" (Leopardi), "OPERE" (Alfieri), "LA LUNA E I FALÒ" (Pavese), "IL PARTIGIANO JOHNNY", "CUORE", "DIVINA COMMEDIA", "ORLANDO FURIOSO", "GERUSALEMME LIBERATA", "DEI SEPOLCRI", "VIRGILIO", "PLUTARCO", "AMLETO", "L'ILIADE"; one or two on Piedmontese wine and local history. Generic publisher marks only (no real logos) |
| Book font (Liberation Serif) | ok | Times-metric serif; fine for 1970s spines | – | Optional: Didone or Bodoni-like for the gilt sets |
| `Book_spine`/`Book_cover` material names | fix | Non-unique names (.001 …) break name-keyed passes | scene-hero-props | Name them `Book_spine_{k}` |
| books.py vs furniture.py | fix | books.py needs `BkUnder_back`, which furniture.py replaces with `BkUnder_back0..13`; `--int furniture,books` raises a KeyError | scene-hero-props | Look up `BkUnder_back*`; use furniture's board heights |
| Desk books (Poly Haven decorative set) | ok | Plain covers at this size | – | – |
| Desk plant (pothos in terracotta) | ok | Pothos was a common 1970s houseplant | – | Optional: geranium or basil |
| Brass vase | ok | – | – | – |
| Panelling, dark walnut (scene-layout) | fix | Reads English or Northern | scene-walls2 | Use walls2 WAINSCOT=b: grey-green painted boiserie, chipped (inherited, better-off) |
| Coffered beam grid (scene-layout) | fix | Decorative coffer, not a Piedmont ceiling | scene-walls2 | walls2 hewn chestnut beams and planks |
| Floor: oak planks (scene-layout) | fix | Cotto is the Langhe norm | scene-walls2 | walls2 `CottoFloor` |
| walls2 stone sills "pietra di Langa" | fix | RGB (0.5,0.37,0.24) is orange-brown; the real stone is grey-beige | scene-walls2 | About (0.42,0.40,0.35) |
| walls2 scuri (inside shutters), casements, cylinder glass | ok | Correct | – | – |
| walls2 smoke-blackened beams | ok | Slightly rustic for a villa, fits the relaxed upkeep | – | Optional: less soot |
| Cork pinboard 1.2 × 0.9 | ok | Plausible for a list-keeper | – | – |
| 32 mm shelf-pin holes | ok | Too small to read | – | – |
| Calendar (scene-details) | done | Was "LUGLIO 1962" with post-1969 saints (mismatch); header was a farm-supply shop; pencil note "rame + zolfo" (vine spraying) | scene-details (details_tex.py:139) | `coherence.py` swaps in July 1974 (Mon start, 15th circled), header "CARTOLERIA · LIBRERIA · ARTICOLI DA REGALO · ALBA", no farm note. Owner: port this to `details_tex.calendar()` |
| Thermometer "RAVERA", DejaVu Sans | done | Shop or brand line tied to the farm supplier; 2000s font | scene-details (details_tex.py:249) | Swapped for a plain face in Liberation Sans (Helvetica-metric). Owner: port |
| Santino "MADONNA DEL CARMINE" | ok | Feast is 16 July; very local | – | – |
| Postcard "Langhe — Panorama" | ok | The one souvenir | – | Brass drawing pin, not green plastic |
| Matches "FIAMMIFERI DI SICUREZZA · Monopolio di Stato · L. 20" | fix | No brand, correct; but L. 20 is a 1960s price | scene-details (details_tex.py:236) | "L. 50" for 1974 (UNVERIFIED exact price; L. 50 is a plausible order) |
| Dip pen, glasses, wine ring, clock crank, paper ball, cloth flex on porcelain knobs | ok | Period and persona | – | – |
| `details.apply(B, room, el, az)` hook | fix | scene-layout's `--int` passes 2 arguments, so it raises a TypeError | scene-details | Use `apply(B, room)`; get `el` from `B.sun_at(B.A["time"])` |
| details wiring height z 2.80 | fix | Collides with walls2 beam undersides (2.85) | scene-details | Cast up to the beam or plank and offset |
| Fruit | ok | None in the scene | – | If added: bought table grapes (Italia or Regina) or early apricots/peaches; no vineyard grapes |

## Exterior

| Item | Verdict | Why | Owner branch | Concrete fix |
|---|---|---|---|---|
| Vines: Guyot, chestnut posts, galvanised wire | ok | Right for 1974 | – | Optional: 10–20% precast concrete posts |
| Grape colour | fix | 12% purple bunches; Nebbiolo/Barbera véraison is August | scene-ext-vineyard (vineyard.py:717) | 0% purple, berry radius 4–6 mm, bunches 8–14 cm |
| Grass cover-crop alleys | fix | Fully tilled alleys were more usual in 1974 | scene-ext-vineyard | Tilled soil in about half the parcels |
| Umbrella pines (scatter_trees) | done (hidden) | Coastal tree, not Langhe | scene-layout (build.py:1407,1426) | Hidden at runtime. Owner: drop the `pine` entries |
| `jacaranda_tree` as "oak/walnut" | fix | Subtropical, purple-flowered | scene-layout (build.py:1406), scene-ext-settlements (settlements.py:676) | Use another broadleaf (tree_small_02 variant, or an oak/chestnut asset) |
| Cedar on the crest | ok | Like the La Morra / Brunate cedars | – | – |
| Satellite dish (12% of houses) | remove | 1990s+ | scene-ext-settlements (settlements.py:194) | Delete the block. It is baked into a merged vertex-coloured mesh, so it cannot be removed from a hook |
| Tractor with closed cab | fix | 1970s Fiat/Landini were open | scene-ext-settlements (settlements.py:220) | Seat plus rollbar, colour (0.55,0.12,0.03) |
| Cars (silver, 4.2 m) | fix | Silver and 4.2 m read later | scene-ext-settlements (settlements.py:209) | Cream, pale blue, bottle green; 3.3–3.8 m |
| TV aerials, wood power poles, no road markings | ok | Period | – | Optional: more aerials, about 40% |
| Brick campanili, coppi, plaster palette, scuri, cascine, piloni | ok | Correct | – | Check `roof_tiles` reads as coppi |
| Hazelnut groves | fix | Missing; a key Alta Langa cue | scene-ext-hills | Add a `c_hazel` land-cover class, 5–10% on upper slopes |
| Wheat stubble | fix | Mid-July harvest is missing | scene-ext-hills | Add gold stubble parcels |
| Sentinel-2 2024 drape | fix | Can show 2020s roofs, PV fields and hazel blocks | scene-ext-hills (hills.py:43) | Lower S2 weight within 5 km; mask grey/blue pixels back to procedural |
| Alps snowline 3050 m | ok | Right for July | – | – |
| Alps S2 albedo (2019–25) | fix | Shows today's shrunken glaciers | scene-ext-alps (alps.py:147) | Raise `sn_amt` to about 0.6 above 3000 m |
| Meadow poppies (600) | fix | Mostly over by mid-July | scene-ext-meadow (meadow.py:799) | 100–150, mostly capsules |
| Chicory, Queen Anne's lace, dry grass, geranium pot, wooden fence, wheelbarrow | ok | July, period | – | – |
| Sky, clouds | ok | No contrails | – | Keep contrails out |

## Hand-offs by branch

- **scene-layout (build owner):**
  - `DeskLampLight` position.
  - Ceiling fixture.
  - Port the note, pencil, pin and notebook fixes into build.py.
  - Pines and jacaranda in `scatter_trees`.
  - One shared `--int` hook signature.
- **scene-hero-props:**
  - Italian book titles.
  - Unique material names.
  - `BkUnder_back*` lookup.
  - Ivory rug fringe.
- **scene-details:**
  - Port the 1974 calendar and the thermometer change.
  - Matches at L. 50.
  - Hook signature.
  - Wiring height under the walls2 beams.
  - Brass drawing pin on the postcard.
- **scene-walls2:** sill colour. Its cotto, beams and grey-green wainscot fix the scene-layout panelling, ceiling and floor once merged.
- **scene-ext-vineyard:** grape colour and size; tilled alleys.
- **scene-ext-settlements:** satellite dish, tractor cab, car colours and length, jacaranda.
- **scene-ext-hills:** hazelnut groves, wheat stubble, Sentinel-2 masking.
- **scene-ext-alps:** firn and glacier extent.
- **scene-ext-meadow:** fewer poppies.
- **scene-hero-furniture2 / scene-hero-props2:** not on the remote; audited `scene-hero-furniture` (merged into scene-layout) and `scene-hero-props` instead.
