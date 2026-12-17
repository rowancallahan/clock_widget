# Cloud reference: Langhe, WNW view, 15 July, 20:30 (and 15:00)

For the cloud agents (`scene-ext-clouds`, `scene-clouds-vol`). Geometry from the repo: viewer at La Morra (44.64 N, 7.93 E, ~500 m), view axis 285 deg, sky az 245-325. Monviso at az 272.4 deg, apparent elevation ~2.4 deg, 69 km (`docs/terrain-view.md`). Sun (`docs/sun_langhe_2026-07-15.csv`): **20:30 CEST el 5.67 deg, az 294.85**; 21:00 el 1.2, az 300; sunset ~21:03; **15:00 el 60.8, az 224** (behind the viewer's left shoulder, outside the frame).

**Read this first: limits of the evidence.**
- Network: `flickr`/`live.staticflickr.com` are blocked, and Wikimedia API/upload rate-limits (429) heavily. Photos therefore come from Wikimedia Commons only (CC BY / CC BY-SA, no CC0 found in time). Unsplash and Flickr were not reached. 21 photos are saved, not 30.
- **Only 5 of the 21 are summer** (Jun-Sep). The rest are Oct-Mar or spring. Winter/autumn skies have lower sun-azimuth and drier air; use them for cloud *shape and colour physics*, not for July *type frequency*.
- No photo is a true July afternoon cumulus field (15:00). That is a gap; see shot D.
- Climatology: searches found **no published cloud-type frequency table for Cuneo/Langhe**. Numbers marked **UNVERIFIED** are general knowledge, not from a source I read in full. Most sources below were read as search snippets only, not full text.
- Photo measurements assume a **65 deg horizontal FOV** (28 mm equivalent, 19.7 px/deg at 1280 px). Real FOV is unknown (EXIF stripped). Angles are +-30 %. Colour and luminance ratios do not depend on this.

## 1. Climatology

### What the sources say
| Topic | Finding | Source |
|---|---|---|
| Summer convection timing | Over the Alps, convection initiation and lightning peak in the **afternoon**; seasonal peak at the end of July; most initiation over and around the Alps, esp. N/NE Italy | lightning-based CI study found via search (ESSL/NHESS family; snippet only): https://nhess.copernicus.org/articles/26/3395/2026/ |
| Evening maxima on gentle terrain | In Friuli (analogy only, not Piedmont): afternoon maximum on steep prealps, **evening maximum on foothills/plain**, attributed to anabatic-to-katabatic breeze shift | Gladich et al., ESSL 2009: https://www.essl.org/ECSS/2009/preprints/P01-01-gladich.pdf |
| NW Italy storms | ARPA Piemonte radar, Apr-Sep 2005-2010; storms move mostly **NE** with the mid-tropospheric wind; cells under 45 dBZ in first 20 min usually dissolve fast | Davini, Bechini, Cremonini, Cassardo 2012, *Atmosphere* 3(1) 33-58: https://www.mdpi.com/2073-4433/3/1/33/html |
| Operational pattern | ARPA bulletins (relayed by MeteoWeb): clear/slightly cloudy mornings, cumulus over the mountains in the afternoon moving over the plain; storms start at the foot of the Alps; stable ridge days have only isolated heat showers on the Alpine sector | e.g. https://www.meteoweb.eu/2024/07/meteo-piemonte-temporali-pomeridiani-ridosso-vallate-alpine/1001539101/ |
| Long-term cloud cover Italy | Homogenised total cloud cover 1951-2018; July is a strong minimum in the south; **north is more complex, with strong differences low vs high altitude**; solar-driven convection matters most at medium/high elevations in summer | Manara et al. 2023, *Atmos. Res.*: https://air.unimi.it/retrieve/d19fd83f-ee8a-4f53-aa9d-022bdc411a09/12_Manara_et_al_2023_ATMOSRED_acceptedmanuscript.pdf |
| Satellite caveat | Alpine AVHRR cloud climatology over-detects cloud ~10 % (thin cirrus), and over urban/aerosol haze | *Meteorol. Z.* 2004 (DOAJ): https://doaj.org/article/a638b40587264906a72f9672e2118c00 |
| Aerosol | Po Valley AOD(440 nm) daily mean 0.35-0.39 at two valley-end sites, **maximum spring/summer**, minimum winter | 7-year two-site study (title not read): https://iris.cnr.it/handle/20.500.14243/368991 |
| Haze physics | Summer-2012 campaign: high RH on the valley floor builds haze even in summer; hygroscopic growth near ground; **~22 % of days had afternoon-evening uplift of dust layers to ~2000 m**; Saharan dust layers reach the Po mixed layer | Bucci et al. 2018, *ACP* 18, 5371: https://acp.copernicus.org/articles/18/5371/2018/ |
| Month context | July 2025: 13 foehn days (most since 2000), unstable spell 23-25 Jul | ARPA Piemonte monthly: https://www.arpa.piemonte.it/sites/default/files/media/2025-08/Luglio_2025.pdf |

### Synthesis for a 15 July evening (partly UNVERIFIED)
- **Typical fair evening**: sky 10-40 % covered. Afternoon cumulus is anchored on the Cottian/Maritime Alps (W and SW of the view), tops sheared toward the NE by the mid-level wind. After 19:00 the convection decays; cumulus bases rise and turn to **stratocumulus/altocumulus remnants and anvil debris** that are carried towards the plain, usually thin, with ragged edges. Thick towering cumulus at 20:30 exists only on unstable days (storm days like 19-25 Jul 2025), and then it is over the Alps, not over the hills.
- **High cloud**: thin cirrus/cirrostratus streaks and contrails are common in summer ridge conditions (visible in 5 of the 21 photos, e.g. Mongardino, Clavesana, Carmagnola). Frequency numbers: UNVERIFIED.
- **Haze**: the plain between the hills and the Alps is hazy at 60-90 km. The Alps appear as a blue-grey layered silhouette whose contrast drops with distance; the horizon band glows orange-pink near the sun. Monviso is not always visible in July: **UNVERIFIED**, but summer haze often hides it, so treat its visibility as an art-direction choice (the photos show it clearly mainly in autumn/winter).
- **Not found**: ARPA/Aeronautica Militare cloud-type statistics for Levaldigi (LIMZ). Next step: SYNOP/METAR 1991-2020 for LIMZ at 18-19 UTC, July.

## 2. Reference photos

21 photos in `scene/refs/clouds/`, licences and authors in `scene/refs/clouds/CREDITS.md`. All CC BY-SA 2.0-4.0 (Commons). Best matches:

| File | Place / date | Why |
|---|---|---|
| `Sunset_over_Roddino.jpg` | Roddino, Langhe, **18 Jul 2018 19:43** | Closest to the target: Langhe hills, sun ~6 deg up (by my FOV assumption), thin Ac bands, hazy blue hills, orange horizon |
| `Tramonto_Barbaresco.jpg` | Barbaresco, **9 Aug 2019 20:09**, sky is only the top 14 % | Haze colour and soft mauve sky after sunset, no clouds |
| `Primavera_a_La_Morra.jpg` | La Morra, 21 Apr 2018 19:35 | Clear-sky gradient 20 deg up, hazy plain, sun out of frame |
| `Monviso_da_Clavesana.jpg` | Clavesana, Dec 2019 | Alps line at 60 km seen from the Langhe, layered Ac bands, haze layers |
| `Monviso_al_tramonto_dalla_pianura.jpg` | Cuneo plain, Dec 2016 | Lit undersides of a 70 % Ac/As deck, Monviso silhouette |
| `TRAMONTO_SUL_MONVISO_VISTO_DA_PANCALIERI.jpg` | Pancalieri, Oct 2017 | Sun disc in haze, 1-2 deg above horizon |
| `Il_Monviso_si_specchia.jpg` | Casalgrasso, Mar 2017 | Alps ridgeline + sun + streaked Ci/Ac |
| `Tramonto_Carmagnola.jpg` | Carmagnola, Jan 2020 | Large lit Ac/Sc with thick dark underside plus contrails |
| `RAGGI_DI_SOLE.jpg` | Cavour, Jan 2017 | Backlit towering/convective debris, crepuscular rays above the Alps |
| `Cielo_d_estate_2011.jpg`, `Il_cielo_su_Torino_2_.jpg`, `Tramonto_di_Settembre.jpg`, `Sunset_in_Turin_pano.jpg` | Turin, Jun/Sep | Summer fire-sky Ac, extreme chroma (use as upper bound) |
| `Crampiolo_al_Tramonto.jpg` | Alpe Devero, Aug 2020 | Orographic cloud on a peak, shadow/sun patchwork |
| `Monviso_e_Sacra.jpg`, `Monviso_tramonto_Pinerolo.jpg`, `Tramonto_del_Monviso.jpg`, `Tramonto_da_Superga.jpg`, `Mongardino_2525.jpg`, `Turin_Dusk.jpg`, `Sunset_of_fire_and_ice.jpg` | misc. | Alps silhouette, twilight gradients, Monferrato haze |

## 3. Measurements

Script: `scene/refs/clouds/measure.py` (numpy/scipy; run from `scene/refs/clouds/`; writes `measurements.json`). Method: sky = rows above a hand-set horizon; a cloud is a pixel whose log-luminance deviates >0.35 from its row median; "lit" = brightest 10 % of cloud pixels, "dark" = darkest 10 %; the clear reference is the median of pixels within 0.12 of the row median. Linear = sRGB EOTF. **These are rough; they mix cloud sides, and overcast-fill skies have no clear reference.**

### 3a. Cloud brightness and colour relative to the sky beside them
Luminance Y (linear) ratio to the clear sky at the same height; lit and dark are class means.

| Photo | Lit / clear (Y) | Dark core / clear (Y) | Lit sRGB (linear) | Dark sRGB (linear) |
|---|---|---|---|---|
| Roddino (summer, thin Ac) | **1.44** | **0.64** | 226,191,128 (0.77,0.52,0.22) | 138,134,134 (0.26,0.24,0.24) |
| Clavesana (thin Ac bands) | 1.46 | 0.64 | 223,203,165 (0.74,0.60,0.38) | 146,141,131 (0.29,0.27,0.23) |
| Pancalieri (sun in haze) | 3.5 | 0.15 | 250,236,172 (0.96,0.84,0.42) | 61,51,41 (0.05,0.03,0.02) |
| Monviso sunset, plain (70 % deck) | 2.7 | 0.22 | 210,126,120 (0.65,0.21,0.19) | 65,33,47 (0.05,0.02,0.03) |
| Carmagnola (thick Ac) | 2.3 | 0.19 | 190,143,108 (0.52,0.28,0.15) | 46,44,47 (0.03,0.03,0.03) |
| Cavour (backlit debris) | 1.2 | 0.36 | 242,185,149 (0.90,0.49,0.30) | 130,109,109 (0.22,0.16,0.16) |
| Turin fire skies (Cielo_d_estate, Torino_2, Settembre) | 2-6 | 0.01-0.07 | R/B 2.5-3.5 | near black |

Reading:
- **Thin, high Ac (Roddino/Clavesana) is only +45 % / -35 % relative to the sky behind it.** This is the contrast that makes a sky look real at 20:30 on a fair evening. CG clouds that are white against a blue sky (ratio 3+) are wrong for this setting.
- Lit tops and undersides near the horizon are **warm**: R/B 1.35-2.0 (linear R/B about 3.5 at Roddino: 0.77/0.22). They sit between the sky colour and the sun colour, never neutral white.
- Shadowed cores are **not black**: 0.15-0.65 of the clear sky, **and they stay near-neutral grey with a slight blue-violet tint** (R/B 0.96-1.1 at Roddino, Clavesana, Carmagnola). They are lit by sky light, not by the sun. Only thick (deep) clouds in the fire-sky photos reach near-black.
- Dark/lit ratio within one cloud: about 0.2-0.5 for thin Ac, 0.05-0.1 for thick Ac.

### 3b. Angular sizes and heights (65 deg FOV assumed, +-30 %)
Connected cloud features (merged clusters; individual elements are smaller):
- Thin Ac bands: **10-25 deg wide, 1-3 deg tall**, base elevation 2-12 deg (Clavesana: 25 x 2.7 deg at 12 deg; Roddino: 11 x 4.6 deg at 2 deg and 17.7 x 5.2 deg at 5 deg).
- Ac element size (cloudlets inside a deck): visually 0.5-1.5 deg at 10-30 deg elevation (Cavour, Carmagnola); smaller toward the horizon from perspective compression.
- Thick deck/anvil debris (Carmagnola, Cavour, Monviso sunset): 20-40 deg wide, 10-35 deg tall, base 0-8 deg elevation, reaching 40 deg.
- Only the Roddino sun lets me sanity-check the scale: the sun sits ~5.8 deg above the hills, consistent with 19:43 on 18 July (sun about 6-9 deg; hills add 0.5-2 deg).
- Real height conversion (UNVERIFIED, from geometry): an Ac layer at 4 km above the plain, seen at 3 deg elevation, is ~76 km away; at 10 deg it is 23 km. So the lowest Ac bands in frame lie over or beyond the Alps, which is why they are thin, flat and compressed.

### 3c. Silver lining
At 1280 px the rim brightness could not be resolved: the mean brightness profile from a cloud edge inward rises monotonically in all photos (edge 0.4-0.5 log-units over the sky, interior 0.6-2.1), i.e. there is **no measurable bright rim thinner than ~4 px (~0.2 deg)**. Visually, silver lining is a bright fringe of ~0.1-0.3 deg only on thin edges within ~15 deg of the sun (Pancalieri, Roddino), and it is not present on thick cloud edges. Recommendation: model it through single scattering with a strong forward lobe on thin cloud edges, not a hand-painted outline. **Conclusion not measured, only inferred.**

### 3d. Near the sun vs away from it
- Roddino (sun at the left of the frame, 40 % of the width = ~25 deg to the far edge): sky luminance (linear mean) 0.39 within 15 deg of the sun, 0.34 at 15-35 deg, 0.29 beyond 35 deg: a gentle falloff, 1.35x between near and far.
- Pancalieri: 0.38 within 15 deg of the sun, 0.20 at 15-35 deg (1.9x), cloud contrast (log-luminance std) rising from 0.36 near the sun to 1.05 away: **clouds near the sun are low-contrast, washed out by forward scatter and glare; clouds 20-40 deg off the sun have the strongest contrast** (bright rims plus dark cores).
- Il_Monviso_si_specchia: logY std 0.43 near, 0.30 mid, 0.34 far; luminance falls 0.64 to 0.23.
- Opposite the sun (east, not in our view): sky goes to the pink/blue Belt of Venus. Not needed here (sky az 245-325, sun at 295).

### 3e. Sky gradient from horizon to 30 deg, near the sun azimuth
Sun-azimuth column, median colour by elevation band (sRGB), photos with the sun low:
- Roddino (sun 5.8 deg): 0-3 deg 170,124,124 (R/B 1.4); 3-6 deg 226,160,94 (2.4); 6-9 deg 224,185,113 (2.0); 9-12 deg 218,179,130 (1.7). Frame ends at 14.6 deg.
- Pancalieri (sun 1-2 deg): 237,192,123, 250,228,153, 236,190,121, 201,166,114, 175,149,112 up to 15 deg.
- Clear sky ~20 deg away from the sun, La Morra (19:35, April): 0-3 deg 208,209,200 (R/B 1.04, almost white); 7.5 deg 178,208,221; 13.5 deg 139,189,226; 16.5 deg 126,179,224 (R/B 0.56). So the blue arrives by **10-15 deg** away from a hazy horizon.
- Clavesana (low sun at the edge of the frame): 0-3 deg 183,164,131; 7.5 deg 183,187,177; 13.5 deg 160,175,187; 19.5 deg 132,162,194.
- Twilight after sunset (Tramonto_del_Monviso, sun below horizon): 0-3 deg 204,125,50 (R/B 4.1); 4.5 deg 177,144,96; 9 deg 143,142,124; 15 deg 92,107,124; 20 deg 60,72,95.

Design rule: at 20:30 near az 295 the band 0-3 deg is a **desaturated pink-orange (170,124,124 to 226,160,94)**, 3-12 deg warm cream-gold, and the sky turns neutral then pale blue between 10 and 20 deg. At 90 deg from the sun it is blue (La Morra column), brighter than most CG skies at the same height.

### 3f. Haze colour at the horizon
- Roddino (sun-side, 0-1.5 deg band including far hills): 125,132,155 (a cool grey-blue, the distant hills' atmospheric perspective); the sun's glow is higher at 3-6 deg.
- Barbaresco (20:09, 9 Aug 2019): horizon band 202,196,219, a **pale mauve-white** (linear about 0.58,0.55,0.71).
- La Morra (clear, April, sun far to the right): 209,207,195 (near neutral white-warm).
- Pinerolo (Nov, after sunset): 230,153,172, pink.
- The hills in the Langhe photos get progressively paler/bluer with distance (Roddino, Barbaresco: the far ridges at 125-155 B, near ridges dark green).
- Rule: horizon haze is **lighter than the sky 10 deg above it, with less saturation**, and sun-side it carries the orange. Never a flat grey fog.

### 3g. Alps silhouette and clouds
- Alps ridge in the Langhe photos (Clavesana, Mongardino, Roddino, Barbaresco) reads as a **faint blue-grey strip 1-3 deg tall** at 60-90 km; Monviso is the only identifiable peak (apparent elevation 2.4 deg).
- In sunset photos (Monviso sunset, Carmagnola, Cavour, Superga) the mountain line is **near-black** against the bright sky, with a slightly lighter sky glow directly above it.
- Clouds sit **on and above the peaks**, not in front of the plain. Orographic cloud: Crampiolo shows a cloud mass hugging the peaks with a lit edge above a dark base; Cavour shows backlit convective debris 5-15 deg above the Alps.
- Clouds near the horizon get **flattened and compressed in perspective**: the same cloud base appears as a very thin horizontal band at 1-5 deg, and the bottom edge is sharp at the horizon-line (Roddino).
- UNVERIFIED but typical for July: small cap or banner clouds on Monviso/Rocciamelone in the afternoon; by 20:30 they usually dissolve or leave a cloud flag lit pink.

## 4. Shot list

Camera conventions: azimuth 245-325 (view axis 285), sun az 294.85 el 5.67. Monviso is at az 272.4 el 2.4.

### Shot A (20:30): "Fair evening, thin Ac and haze" - **primary**
- Reference: `Sunset_over_Roddino.jpg`, secondary `Monviso_da_Clavesana.jpg`.
- Coverage 10-20 %. Types: two thin altocumulus/stratocumulus bands plus a few cirrus streaks.
- Band 1: az 262-285, el 4-8 deg, 18 deg x 2.5 deg, about 100 % lit on the underside; **lit/clear Y = 1.4-1.5, dark/clear 0.65**.
- Band 2: az 295-325, el 9-14 deg, 15 deg x 2 deg, streaky, partly transparent.
- Cirrus: az 250-320, el 18-35 deg, 3-6 thin streaks 10-20 deg long, contrail-like, Y +10-20 % above sky, warm cream.
- Sun in a clear patch, in haze: orange disc, light cloud in front of it fades its glow.
- Haze: 0-3 deg band pink-orange (170,124,124 to 226,160,94) around the sun; far hills blue-grey (125,132,155); Alps nearly invisible; Monviso a faint blue ridge.

### Shot B (20:30): "Alps convective remnants, rim lit"
- Reference: `RAGGI_DI_SOLE.jpg` (shape), `Crampiolo_al_Tramonto.jpg` (orographic), `Monviso_al_tramonto_dalla_pianura.jpg` (colour).
- Coverage 30-45 %, concentrated over the Alps, az 245-300, el 0-15 deg (towers to 20 deg), thinning to clear sky toward az 325.
- Elements: 2-3 decaying cumulus congestus/anvil remnants, each 6-12 deg wide, 8-15 deg tall, bases at 0-3 deg (behind the mountain line), tops 12-20 deg. The tops are lit warm (R/B 1.7-2.0), the bases dark violet-grey (0.2-0.35 of sky), edges sheared toward the NE (right of frame).
- One cloud flag/cap just over Monviso at az 272, el 2.4-6 deg, lit pink.
- Alps silhouette: near-black (0.02-0.05 linear), with a thin brighter strip of haze above the ridge.
- Higher up, 20-35 deg: scattered anvil-debris Ci/Ac, sparse.

### Shot C (20:30): "Fire sky, Ac deck lit from below" (spectacular, rarest)
- Reference: `Tramonto_Carmagnola.jpg`, `Monviso_al_tramonto_dalla_pianura.jpg`.
- Coverage 50-70 %, deck of altocumulus/altostratus at 5-45 deg elevation with a **clear gap on the horizon so the sun lights the undersides**.
- Elements: cloudlets 1-2 deg wide near 20 deg, tapering to 0.3-0.5 deg near the horizon; cloud sheets 20-40 deg wide.
- Colour (linear): lit undersides 0.5-0.65 R, 0.2-0.28 G, 0.15-0.19 B; dark upper side 0.03-0.05 neutral; lit/clear 2.3-2.7.
- Sun hidden behind the lower deck edge or visible through a break; god rays optional (Cavour).
- This is climatologically less likely for a "typical fair evening" (it needs a mid-level moisture layer), so use only as a "special evening" variant.

### Shot D (15:00): "Fair-weather Cu over the Alps"
- Sun el 60.8, az 224, **behind and to the left of the camera**: front-lit, flat bright tops, little shadow.
- **No matching photo in the set** (gap). Closest: `Monviso_da_Clavesana.jpg` for the layered haze and Alps line; `Mongardino_2525.jpg` for hazy sky gradient.
- Coverage 20-35 %. Cumulus humilis to mediocris (UNVERIFIED base 2.5-3.5 km above the plain). Over the Alps (az 245-300): a row of cumulus mediocris/congestus 3-6 deg wide, bases at 5-8 deg, tops 15-25 deg (65 km range). Over the hills and plain: only few small Cu 1-2 deg wide at 8-20 deg, getting bigger with elevation (perspective).
- Sky: pale blue, brighter and whiter at the horizon (haze, R/B about 1.0), Alps a soft blue-grey ridge, with clouds white 0.8-0.9 linear lit, shadowed bases 0.3-0.4 grey-blue.
- Recommend a photo search (July, 14-16 h, Alps from Cuneo plain, Cu) before building this.

## 5. Common CG cloud mistakes and how to check

| Mistake | How to spot | Check against the data |
|---|---|---|
| **Cotton-ball cumulus** (round, evenly puffy, hard-edged) | Every cloud the same size and rounded | Real evening clouds here are bands/streaks 10-25 x 1-3 deg and sheared debris, not balls |
| **Uniform density** | No transparent edges; no variation between wisps and the core | Thin Ac edges are semi-transparent; the sun glows through them; cores are darker |
| **Too white / too bright** | Cloud brighter than 1.5x sky for thin Ac; neutral colour | Thin clouds: lit 1.45x, dark 0.64x of the sky; **colour tinted by the sun** (R/B 1.35-2.0) |
| **Black or flat shadow cores** | Cores at 0 or equal to lit tops | Shadowed cores 0.15-0.65x sky, bluish-grey, lit by sky |
| **Wrong phase function** | Isotropic scattering: nothing changes toward the sun; no silver lining | Use a double-lobed Henyey-Greenstein (typical values: forward g about 0.8-0.9, back about -0.3 to -0.5; general knowledge, not measured here). Clouds within ~15 deg of the sun are low-contrast and bright; clouds 20-40 deg away have the highest contrast |
| **No multiple scattering** | Dark, sooty cloud cores and sharp black shadows; tops too thin | Even thick cloud cores stay > 0.05 of sky (grey, not black), apart from fire-sky photos. Fake with a high-order ambient or "powder" term or a few bounces |
| **Wrong scale/perspective** | Equal cloud size from horizon to zenith; no flattening near the horizon | Cloudlets shrink ~3-5x from 20 deg to 3 deg; bases converge to a thin line at the horizon |
| **Clouds in front of the Alps / hovering** | Clouds between viewer and the hills; cloud bases lower than ridges | Evening clouds are on and above the Alps (>= 60 km away), not in the near field; use vertical placement only |
| **Sky and cloud lit differently** | Clouds lit from above while the sky glows from the side | Cloud lighting must match the HDRI sun: undersides get the horizon colour; the sky near the sun is lit orange |
| **No haze/aerial perspective** | Sharp dark Alps, clear horizon | Alps pale blue-grey and layered; the 0-3 deg horizon band is brighter and less saturated than the sky above |

Quick self-test for each render: (1) measure median luminance of the 10 % brightest cloud pixels vs the clear sky beside them; thin Ac should read 1.3-1.6 and thick Ac up to 2.5-3; (2) the darkest 10 % should not drop below 0.1x for thin Ac; (3) clouds within 15 deg of the sun should show lower log-luminance std than at 20-40 deg; (4) the cloud edge softness should show at least 3-5 px semi-transparent fringes at 1920 px width.
