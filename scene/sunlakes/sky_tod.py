"""Sky, sun, aerial perspective and time of day for Park Lake, WA (Sun Lakes-Dry Falls), on a July day. Same API shape as the Langhe movie path
(gpurender/sun.py + gpurender/timeofday.py) and driven by the same 354-still Schedule B (gpurender/schedule.py frames("B"), unchanged).

Site and date: 47.595 N, 119.385 W, lake level ~335 m asl, America/Los_Angeles. Friday 19 July 1974, PDT = UTC-7 (asserted; 1974 had all-year
US daylight time, and July is PDT anyway). Same calendar date and weekday as the Langhe scene (Friday 19 July 1974), chosen because it is a
new moon: the Moon is below the horizon the whole night (asserted in moon_down()), so the night sky is moonless. (19 July 2024 is also a
Friday but two days before full moon.) The sun is computed for the real date (gpurender/sun.position, NOAA/Meeus, ~0.01 deg).
19 July 1974: sunrise 05:20, sunset 20:47, solar noon 13:04 at el 63.2 deg, az 180.

Photo sun (SPEC.md 3.5, corrected brief): relative to the optical axis the sun is ~75 deg to the LEFT and slightly in front, elevation ~27-36 deg
(shadows run right from the trunk, camera-facing cliff faces are in shade, foliage back-lit). With the north-shore camera looking SSW
(heading ~192 deg; my own z13-DEM skyline fit agrees: heading 193, hfov 62, rms 0.19 deg) that is a sun at az ~117 deg (ESE): a late-April
morning, ~09:15-09:40 PDT. photo_sun() reads data/camera.json (sun_az_deg / sun_el_deg if camera.py wrote them, else heading - 75 deg and
el 31.5 deg), so nothing is hard-coded; photo_minute() is the 19 July minute whose sun direction is closest (great-circle) to it.
For heading 192 (az 117, el 31.5): 09:44 PDT on 19 July (sun az 105.9, el 42.0; 13.7 deg away: in July the sun stands higher at that azimuth).
Matching the azimuth alone gives 10:29 (el 49.0); matching the elevation alone gives 08:41 (az 93.0).

API (numpy only unless noted; bpy only inside apply / build / calibrate):
    at(t)              t = 'HH:MM' or minute of day -> dict(az, el (apparent), el_true, dec, eot_min, hhmm, minute)
    rise_set()         ('05:20', '20:47')
    frames()           Schedule B minutes (354); coverage() -> text on what the schedule covers at this site
    sun_rgb(el)        sun normal irradiance, linear Rec.709 RGB, scene units (= Blender W/m2 of a Sun lamp), Nishita-consistent
    sky_irr(el)        horizontal sky irradiance RGB (world only, scene units); illum(el) = luminance of sun*sin(el) + sky
    sun_power(el)      Sun lamp strength (luminance of sun_rgb); sun_color(el) its normalised colour
    sky_fade(el)       = nightsky.night_fade(el): the world radiance relative to the -3 deg sky (1 above -3 deg)
    exposure(el)       view exposure (EV) of an eye-like partial adaptation to illum(el) (K_ADAPT by day, K_DARK after sunset)
    blend_weight(...)  = gpurender.timeofday.blend_weight (Schedule B in-between minutes)
    purkinje(rgb, el)  = gpurender.timeofday.purkinje (used by eyepost.py)
    stars_state(minute) Yale BSC5 stars + planets at Park Lake for that minute: alt, az, flux (scene units), amp (visibility 0..1), rgb
    photo_sun()        (az, el) of the photo: camera.json sun_az_deg / sun_el_deg (now 118.0 / 40.8), else heading - 75, el 31.5
    photo_time()       spring clock time for it: 2017-04-27 10:01 PDT (sun 118.02 / 40.83, 0.03 deg away)
    apply(S, minute, season="july")   bpy: (re)builds/retimes world, Sun lamp, aerial perspective group, star dome; sets view exposure.
                       season "photo": the photo sun EXACTLY (photo_sun, SPEC 3.5 one-sun rule) on 27 April; minute ignored.
                       Idempotent, cheap to call again for another minute (persistent data). Inserts the "SL_Aerial" group into every
                       surface material once (skip a material with m["no_aerial"] = 1). Returns a state dict (like timeofday.apply).
    calibrate()        bpy: measures the Nishita sun and sky (camera-ray renders) -> data/sky_tod_cal.json (committed; rerun if AIR/AEROSOL change)

Atmosphere (clear, dry shrub-steppe air): Nishita multiple-scattering sky (Blender 'MULTIPLE_SCATTERING'), air 1.0, aerosol 0.35, ozone 1.0
(Langhe: aerosol 1.0-1.6, milky Po valley). Aerial perspective: Beer-Lambert per RGB channel, Rayleigh (5.8, 13.5, 33.1)e-6 /m at sea level,
H 8 km, plus a desert aerosol 2.2e-5 /m at 550 nm (Angstrom 1.3, H 1.5 km): visibility ~100 km. Optical depth is integrated exactly along
the ray (tau = sigma(z_cam) d (1 - e^-x)/x, x = dz/H, like exterior/aerial.py). At 3 km: T = 0.93 / 0.89 / 0.80 (R/G/B): the dark basalt gets
a clear blue veil and loses contrast, as in the photo; at 300 m: 1 %. In-scatter = AIRLIGHT_K (0.3) x horizon sky radiance in the view azimuth (the
same Nishita sky, 2 deg above the horizon) x (1 - T).

Units: scene-linear Rec.709. The Nishita sky node's own scale (Blender's sky texture is roughly in kW/m2/sr units of the real sky); the Sun lamp
carries the Nishita sun disc's measured irradiance, so sun and sky are consistent by construction (calibrate()).
Night: below -3 deg the sky direction is clamped at -3 deg and the world is dimmed by nightsky.night_fade (as in Langhe), which reaches the
moonless floor (4e-4 cd/m2) by -18 deg; stars fade in with nightsky.visibility (contrast threshold vs the sky behind each star).
"""
import datetime as dt, json, math, os, sys
from zoneinfo import ZoneInfo
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SCENE = os.path.dirname(HERE)
sys.path.insert(0, SCENE); sys.path.insert(0, os.path.join(SCENE, "exterior"))
from gpurender import sun as _sun, schedule  # noqa: E402
import nightsky  # noqa: E402

LAT, LON, ALT_ASL = 47.595, -119.385, 335.0
TZ, DAY = ZoneInfo("America/Los_Angeles"), dt.date(1974, 7, 19)
PHOTO_DAY = dt.date(2017, 4, 27)      # photo season: a spring date (camera.json sun_note: 2017-04-27); the sun is camera.json's, exactly
AIR, AEROSOL, OZONE = 1.0, 0.35, 1.0
SIG_R0, H_R = np.array([5.8e-6, 13.5e-6, 33.1e-6]), 8000.0          # Rayleigh extinction at sea level (1/m), scale height
SIG_A0, H_A = 2.2e-5 * (np.array([0.61, 0.55, 0.465]) / 0.55) ** -1.3, 1500.0   # aerosol at 550 nm, Angstrom 1.3, at the lake level
SUN_ANGLE = math.radians(0.545)
AIRLIGHT_K = 0.3   # airlight source = 0.3 x the sky 2 deg above the horizon: that radiance integrates the whole (bright, multiply scattered) horizon path,
                   # the 1-5 km path to the cliffs runs in the lower, darker part of it. v4 (K = 1) put the shaded cliff at 0.24 x the sunlit lawn vs 0.09 in the photo
K_ADAPT, K_DARK, EV_NIGHT_MAX, EV_BIAS = 0.5, 0.62, 19.0, 2.23   # day / below-horizon share of the illuminance change the eye compensates
CAL = os.path.join(HERE, "data", "sky_tod_cal.json")
CAL_ELS = (-3, -2, -1, 0, 1, 2, 3, 4, 5, 7, 10, 14, 20, 30, 45, 64)
DOME = 50000.0
LUM = np.array([0.2126, 0.7152, 0.0722])


# ----------------------------------------------------------------------------- clock and sun
def local(t):
    """'HH:MM' or minute of day -> aware local datetime on DAY (PDT asserted)."""
    m = t if isinstance(t, (int, np.integer)) else int(t[:2]) * 60 + int(t[3:5])
    d = dt.datetime(DAY.year, DAY.month, DAY.day, m // 60 % 24, m % 60, tzinfo=TZ)
    assert d.utcoffset() == dt.timedelta(hours=-7), f"{d} is not PDT"
    return d


def at(t):
    m = t if isinstance(t, (int, np.integer)) else int(t[:2]) * 60 + int(t[3:5])
    return {**_sun.position(local(m), LAT, LON), "hhmm": schedule.hhmm(m), "minute": int(m)}


def rise_set():
    up = [m for m in range(1440) if at(m)["el_true"] > -0.833]
    return schedule.hhmm(up[0]), schedule.hhmm(up[-1])


def sun_vec(el, az):
    e, a = math.radians(el), math.radians(az)
    return (math.cos(e) * math.sin(a), math.cos(e) * math.cos(a), math.sin(e))


def frames():
    fr = schedule.frames("B"); assert len(fr) == 354, len(fr)
    return fr


def coverage():
    r, s = rise_set(); fr = frames()
    m_r, m_s = (int(x[:2]) * 60 + int(x[3:]) for x in (r, s))
    first_day = min(m for m in fr if m > 0)
    return (f"Park Lake 19 Jul 1974: sunrise {r}, sunset {s}; Schedule B (354) per-minute windows {schedule.hhmm(schedule.LOW_SUN[0][0])}-"
            f"{schedule.hhmm(schedule.LOW_SUN[0][1])} and {schedule.hhmm(schedule.LOW_SUN[1][0])}-{schedule.hhmm(schedule.LOW_SUN[1][1])}. "
            f"Evening: sunset +{schedule.LOW_SUN[1][1] - m_s} min covered (el {at(schedule.LOW_SUN[1][1])['el']:.1f} deg at the last minute). "
            f"Morning: first day frame {schedule.hhmm(first_day)} is {first_day - m_r} min AFTER sunrise (el {at(first_day)['el']:.1f} deg): "
            f"dawn twilight and sunrise are not rendered (crossfade from the 00:00 night frame).")


def photo_sun(cam_json=os.path.join(HERE, "data", "camera.json")):
    """(az, el) of the photo's sun in world degrees: camera.json sun_az_deg / sun_el_deg, else heading - 75 deg, el 31.5 deg (SPEC 3.5)."""
    j = json.load(open(cam_json))
    if "sun_az_deg" in j:
        return float(j["sun_az_deg"]) % 360, float(j["sun_el_deg"])
    return (float(j["heading_deg"]) - 75.0) % 360, 31.5


def photo_time(az=None, el=None, day=PHOTO_DAY):
    """The PDT clock time on `day` (photo season, 27 April) whose sun is closest to the photo sun; camera.json-compatible dict."""
    if az is None:
        az, el = photo_sun()
    t = np.array(sun_vec(el, az)); best = None
    for m in range(4 * 60, 22 * 60):
        d = dt.datetime(day.year, day.month, day.day, m // 60, m % 60, tzinfo=TZ); assert d.utcoffset() == dt.timedelta(hours=-7)
        p = _sun.position(d, LAT, LON); sep = math.degrees(math.acos(min(1.0, float(np.dot(t, sun_vec(p["el"], p["az"]))))))
        if best is None or sep < best["sep_deg"]:
            best = {"date": day.isoformat(), "time_pdt": f"{m // 60:02d}:{m % 60:02d}", "sun_az_deg": round(p["az"], 2), "sun_el_deg": round(p["el"], 2), "sep_deg": round(sep, 2)}
    return best


def photo_minute(az=None, el=None):
    """Minute of 19 July whose sun is closest in direction to the photo's sun. Returns (minute, angular separation deg)."""
    if az is None:
        az, el = photo_sun()
    t = np.array(sun_vec(el, az)); best = (None, 1e9)
    for m in range(1440):
        p = at(m)
        if p["el"] > 0:
            d = math.degrees(math.acos(min(1.0, float(np.dot(t, sun_vec(p["el"], p["az"]))))))
            best = min(best, (m, d), key=lambda b: b[1])
    return best


# ----------------------------------------------------------------------------- calibrated sun / sky
_cal = None


def cal():
    global _cal
    if _cal is None:
        assert os.path.isfile(CAL), f"{CAL} missing: run `python sky_tod.py calibrate`"
        _cal = json.load(open(CAL))
        assert (_cal["air"], _cal["aerosol"], _cal["ozone"]) == (AIR, AEROSOL, OZONE), "calibration is for other densities: rerun calibrate"
    return _cal


def airmass(el):
    h = max(el, -0.9)
    return 1.0 / (math.sin(math.radians(h)) + 0.50572 * (h + 6.07995) ** -1.6364)


def sun_rgb(el):
    """Normal irradiance of the sun RGB: the measured Nishita disc (log-interpolated, el >= 1); below 1 deg Beer-Lambert with the fitted tau, x the disc part above the horizon."""
    c = cal(); tau = np.array(c["sun_tau"]); e = np.array(c["els"], float); k = e >= 1
    lg = np.log(np.maximum(np.array(c["sun_n"])[k], 1e-6))                            # measured Nishita disc (el >= 1), log-interpolated
    if el >= 1:
        return np.exp([np.interp(el, e[k], lg[:, i]) for i in range(3)])
    vis = float(np.clip((el + 0.27) / 0.54, 0, 1)); vis = vis * vis * (3 - 2 * vis)  # below 1 deg: Beer-Lambert from the 1 deg value, disc setting
    return np.exp(lg[0]) * np.exp(-tau * (airmass(el) - airmass(1.0))) * vis


def sun_power(el):
    return float(sun_rgb(el) @ LUM)


def sun_color(el):
    c = sun_rgb(max(el, 0.3)); return tuple((c / max(c.max(), 1e-12)).tolist())


def sky_fade(el):
    return nightsky.night_fade(el)


def sky_irr(el):
    c = cal(); e = np.array(c["els"], float); s = np.array(c["sky_h"])
    return np.array([np.interp(max(el, -3), e, s[:, i]) for i in range(3)]) * sky_fade(el)


def illum(el):
    return float(sun_rgb(el) @ LUM) * max(math.sin(math.radians(el)), 0.0) + float(sky_irr(el) @ LUM)


def exposure(el, k_dark=None):
    """Eye-like partial adaptation: a white Lambert card under the el=45 deg sun+sky maps to 1.0, and the eye compensates part of any
    change of the illuminance ... K_ADAPT = 0.5 of it while the sun is up (0.75 made the low-sun sky milky white under AgX), K_DARK = 0.62 of the further fall after
    sunset (dusk must read darker than sunset, also as a screen in a dark room; 0.8 kept 21:15 as bright as 20:15), capped at EV_NIGHT_MAX.
    EV_BIAS (+2.23) calibrates it on the photo: in the v3 build at the photo sun (el 40.8-46), EV -2.80 puts the sunlit lawn at Y 0.33 and the
    mid sky at Y ~0.81 after eyepost (photo 0.325 / 0.822). The lawn's albedo is ~0.08, so this is ~2.2 stops brighter than "white card = 1":
    the eye (and the photographer's camera) expose for the lawn, not for a white card. Midday comes out at ~-3.1 EV."""
    e45 = illum(45.0); ev0 = -math.log2(e45 / math.pi)
    D, D0 = -math.log2(max(illum(el), 1e-30) / e45), -math.log2(illum(0.0) / e45)
    return ev0 + EV_BIAS + min(EV_NIGHT_MAX, K_ADAPT * min(D, D0) + (K_DARK if k_dark is None else k_dark) * max(D - D0, 0.0))


# July only: the lawn's own horizon (deg above the lawn, from the DEM). In July it has sun from 06:02 to 19:04; after that the west rim (12-18 deg) shades it
HZ_AZ, HZ_EL = (50, 56, 62, 68, 74, 80, 92, 104, 110, 122, 230, 236, 242, 254, 266, 278, 290, 302, 308), (9.7, 7.0, 5.6, 5.8, 5.6, 3.1, 2.3, 1.9, 2.4, 5.5, 1.8, 2.6, 6.5, 9.3, 11.7, 13.2, 16.0, 18.3, 18.1)


def _ss(t):
    t = min(max(t, 0.0), 1.0); return t * t * t * (t * (6 * t - 15) + 10)


def lawn_light(el, az):
    """Illuminance the eye on the lawn adapts to: sky + direct sun, which fades out over ~5 deg around the lawn's horizon (15 % stays: sunlit cliffs and hills in view)."""
    seen = 0.15 + 0.85 * _ss((el - float(np.interp(az, HZ_AZ, HZ_EL)) + 2.5) / 5.0)
    return seen * float(sun_rgb(el) @ LUM) * max(math.sin(math.radians(el)), 0.0) + float(sky_irr(el) @ LUM)


K_DARK_JULY, LOW_EV = 0.74, 0.55   # dusk stays more readable than in exposure(); a little more light while the lawn lies in shade


def exposure_july(el, az):
    """exposure(), but adapted to the light on the lawn: the evening shade opens up instead of being exposed as if the sun still shone on it."""
    return exposure(el, K_DARK_JULY) + K_ADAPT * math.log2(illum(el) / lawn_light(el, az)) + LOW_EV * _ss((12.0 - el) / 10.0)


def blend_weight(*a):
    from gpurender import timeofday
    return timeofday.blend_weight(*a)


def purkinje(rgb, el):
    from gpurender import timeofday
    return timeofday.purkinje(rgb, el)


def transmittance(d, dz=0.0):
    """RGB transmittance along a path of length d (m) from the lake level climbing dz (m)."""
    out = []
    for s0, H in ((SIG_R0 * math.exp(-ALT_ASL / H_R), H_R), (SIG_A0, H_A)):
        x = dz / H; f = (1 - math.exp(-x)) / x if abs(x) > 1e-6 else 1.0
        out.append(s0 * d * f)
    return np.exp(-(out[0] + out[1]))


# ----------------------------------------------------------------------------- stars (exterior/stars.py astronomy at Park Lake)
def _stars_mod():
    import stars
    stars.CACHE = os.path.join(HERE, "data", "cache", "stars")
    p = os.path.join(stars.CACHE, "bsc5.json")
    if not os.path.isfile(p):
        os.makedirs(os.path.dirname(os.path.join(HERE, "out", "netlog.txt")), exist_ok=True)
        open(os.path.join(HERE, "out", "netlog.txt"), "a").write(f"{dt.datetime.now().isoformat()} {stars.BSC_URL} (sky_tod stars)\n")
    assert stars.DATE == DAY, (stars.DATE, DAY)   # EPOCH (proper motion / precession) is for this date
    return stars


def _lst(S, jd):
    return S.lst_of(jd) + (LON - S.LON) * S.RAD


def moon_down():
    """The Moon at Park Lake: (max altitude deg between end of civil dusk and start of civil dawn, illuminated fraction). Asserts it is down."""
    S = _stars_mod(); best, frac = -90.0, None
    for m in list(range(21 * 60 + 30, 24 * 60, 10)) + list(range(0, 4 * 60 + 40, 10)):
        u = local(m).astimezone(dt.timezone.utc) + (dt.timedelta(days=1) if m < 12 * 60 else dt.timedelta(0))
        jd = S.jd_of(u.replace(tzinfo=None)); T = (jd - 2451545.0) / 36525
        lam, bet, dist = S.moon_ecl(jd); ra, dec = S.ecl_to_eq(lam, bet, T)
        alt, _ = S.altaz(ra, dec, _lst(S, jd), lat=LAT * S.RAD)
        best = max(best, math.degrees(float(alt)) - math.degrees(math.asin(6378.14 / dist)))
        if frac is None:
            frac = S.moon_state(jd, _lst(S, jd))[2]
    assert best < -2 and frac < 0.05, ("the Moon is up / lit at night", best, frac)
    return best, frac


_cat = None


def stars_state(minute):
    """Stars and planets for minute of day on DAY (minutes < 12:00 belong to the next morning). Flux: illuminance in scene units."""
    global _cat
    S = _stars_mod()
    if _cat is None:
        _cat = S.load_bsc()
    u = local(minute).astimezone(dt.timezone.utc).replace(tzinfo=None) + (dt.timedelta(days=1) if minute < 12 * 60 else dt.timedelta(0))
    jd = S.jd_of(u); Tp = (S.EPOCH - 2000.0) / 100
    ra0, de0, pma, pmd, V, bv = _cat; dty = S.EPOCH - 2000.0
    dec1 = de0 + pmd * dty * S.RAD / 3600; ra1 = ra0 + pma * dty * S.RAD / 3600 / np.cos(de0)
    ra, dec = S._precess_arr(ra1, dec1, Tp)
    names = []
    for n in ("Venus", "Mars", "Jupiter", "Saturn"):
        pr, pd, pm = S.planet(n, jd); pr, pd = S.precess(pr, pd, Tp)
        ra, dec, V, bv = np.append(ra, pr), np.append(dec, pd), np.append(V, pm), np.append(bv, 0.8); names.append(n)
    alt, az = S.altaz(ra, dec, _lst(S, jd), lat=LAT * S.RAD); alt = S.refract(alt)
    el_sun = at(minute)["el"]; az_sun = math.radians(at(minute)["az"])
    L = nightsky.sky_lum(el_sun, np.degrees(alt), az - az_sun)
    meff = V + 0.20 * S.airmass(alt)                    # dry high-desert air: k = 0.20 mag/airmass (Langhe 0.28)
    r, amp = nightsky.visibility(meff, L)
    lux = 10 ** (-0.4 * (meff + 13.98))                 # m = 0 -> 2.54e-6 lx
    k = cal()["scene_per_lux"]
    up = alt > 0
    return dict(alt=alt[up], az=az[up], flux=(lux * k)[up], amp=amp[up], rgb=S.bv_rgb(bv)[up], V=V[up], n=int(up.sum()), planets=names)


# ----------------------------------------------------------------------------- Blender
def _N(nt):
    import sky
    return sky._N(nt)


def aim(node, el, az):
    """Point a Nishita / multiple-scattering Sky node at the sun. In Blender 5.3 these models read sun_elevation / sun_rotation
    (sun_rotation = azimuth clockwise from +Y north, measured); `sun_direction` is ignored by them."""
    node.sun_elevation, node.sun_rotation = math.radians(max(el, -3.0)), math.radians(az % 360.0)


def _sky_node(N, el, az, disc):
    s = N.node("ShaderNodeTexSky", sky_type="MULTIPLE_SCATTERING", sun_disc=disc, altitude=ALT_ASL,
               air_density=AIR, aerosol_density=AEROSOL, ozone_density=OZONE)
    s.sun_size = SUN_ANGLE; s.sun_intensity = 1.0; aim(s, el, az)
    return s


TW_BLUE = (0.63, 1.02, 1.84)      # clear zenith in civil twilight, chromaticity x 0.25, y 0.26, luminance 1 (Blender's sky goes violet there: R / G 0.9)
TW_ARCH = (((1.0, 0.40, 0.11), 0.07, 2.5), ((1.0, 0.74, 0.44), 0.17, 1.2))   # twilight arch: colour, scale height (sin of elevation), radiance at the horizon below the sun / mean sky


def twilight_state(el):
    """(share of the blue correction, scale of the arch) for the sun elevation: 0 above 3 deg, full below -1; the arch follows the sky's own radiance and sinks away by -12 deg."""
    ss = lambda t: (lambda c: c * c * (3 - 2 * c))(min(max(t, 0.0), 1.0))
    c = cal(); e = np.array(c["els"], float); mean = float(np.array([np.interp(max(el, -3), e, np.array(c["sky_h"])[:, i]) for i in range(3)]) @ LUM) / math.pi
    return ss((3.0 - el) / 4.0), ss((3.0 - el) / 4.0) * mean * ss((el + 12.0) / 9.0)


def twilight(N, colour, vec, tag):
    """Dusk correction of a sky node's colour (view direction vec): once the sun is down Blender's model is violet and has no bright horizon. The sky keeps its luminance but
    takes a twilight blue overhead, pale yellow and orange low; on the sunset side an arch is added, orange low and pale yellow above (as scene/exterior/sky.py AFTERGLOW). Driven by set_twilight."""
    nt = N.nt; val = lambda n: (lambda v: (setattr(v, "name", f"SL_Tw{n}"), v.outputs[0])[1])(N.node("ShaderNodeValue"))
    d = N.vmath("NORMALIZE", vec).outputs[0]; z = N.node("ShaderNodeSeparateXYZ"); nt.links.new(d, z.inputs[0]); z0 = N.math("MAXIMUM", z.outputs["Z"], 0.0)
    sun = N.node("ShaderNodeCombineXYZ"); sun.name = "SL_TwSun"
    flat = N.vmath("NORMALIZE", N.vmath("MULTIPLY", d, (1.0, 1.0, 0.0)).outputs[0]).outputs[0]; cs = N.vmath("DOT_PRODUCT", flat, sun.outputs[0]).outputs["Value"]
    a = N.math("DIVIDE", N.math("ARCCOSINE", N.math("MINIMUM", N.math("MAXIMUM", cs, -1.0), 1.0)), math.radians(55.0))
    side = N.math("ADD", 0.03, N.math("MULTIPLY", N.math("EXPONENT", N.math("MULTIPLY", N.math("MULTIPLY", a, a), -1.0)), 0.97))
    one = lambda col: tuple(float(v) for v in np.array(col) / (np.array(col) @ LUM)); hue = N.node("ShaderNodeRGB").outputs[0]; hue.default_value = (*TW_BLUE, 1.0)
    for (col, h, _), g in ((TW_ARCH[1], 1.6), (TW_ARCH[0], 1.1)):   # hue at unit luminance: blue, pale yellow, orange towards the horizon on the sunset side
        m = N.node("ShaderNodeMix", data_type="RGBA"); nt.links.new(N.math("MINIMUM", N.math("MULTIPLY", N.math("MULTIPLY", N.math("EXPONENT", N.math("DIVIDE", z0, -h)), side), g), 1.0), m.inputs[0])
        nt.links.new(hue, m.inputs[6]); m.inputs[7].default_value = (*one(col), 1.0); hue = m.outputs[2]
    lum = N.vmath("DOT_PRODUCT", colour, tuple(LUM)).outputs["Value"]; tgt = N.vmath("SCALE", hue); nt.links.new(lum, tgt.inputs["Scale"])
    mx = N.node("ShaderNodeMix", data_type="RGBA"); nt.links.new(val("Blue"), mx.inputs[0]); nt.links.new(colour, mx.inputs[6]); nt.links.new(tgt.outputs[0], mx.inputs[7]); out = mx.outputs[2]
    arch = N.math("MULTIPLY", side, val("Arch"))
    for col, h, g in TW_ARCH:
        t = N.vmath("SCALE", col); nt.links.new(N.math("MULTIPLY", N.math("MULTIPLY", N.math("EXPONENT", N.math("DIVIDE", z0, -h)), arch), g), t.inputs["Scale"]); out = N.vmath("ADD", out, t.outputs[0]).outputs[0]
    return out


JUL = {   # hue at unit luminance (scaled below) of the layers of a clear, dry summer twilight
    "blue": (0.50, 1.00, 2.10), "lavender": (1.02, 0.86, 1.55), "pink": (1.38, 0.82, 0.96), "peach": (1.62, 0.88, 0.46), "gold": (1.62, 0.92, 0.26), "orange": (2.10, 0.74, 0.16), "shadow": (0.66, 0.98, 1.75)}


def july_state(el):
    """Strength of each layer for the sun elevation. Order and timing as seen: from ~6 deg the horizon warms; at sunset the belt of Venus rises opposite the sun, above the earth's blue-grey
    shadow, and is gone by -7 deg; the arch over the sunset point goes from gold to orange and sinks away by about -13 deg."""
    c = cal(); e = np.array(c["els"], float); mean = float(np.array([np.interp(max(el, -3), e, np.array(c["sky_h"])[:, i]) for i in range(3)]) @ LUM) / math.pi
    down = _ss((8.0 - el) / 9.0); belt = _ss((3.5 - el) / 4.0) * _ss((el + 8.5) / 5.0); arch = _ss((el + 14.0) / 11.0)
    return {"All": down, "Belt": belt, "BeltZ": math.sin(math.radians(4.5 + 1.1 * min(max(1.0 - el, 0.0), 9.0))), "Warm": _ss((9.0 - el) / 8.0) * (0.25 + 0.75 * arch) * _ss((el + 14.0) / 6.0),
            "Red": _ss((1.0 - el) / 6.0), "Glow": mean * _ss((6.0 - el) / 6.0) * arch}


def twilight_july(N, colour, vec, tag):
    """July's version of twilight(): same principle (the sky keeps its luminance and takes the hue of each layer, then a little light is added low down), more layers, all driven by july_state."""
    nt = N.nt; L = nt.links.new; mul, add, sub = (lambda a, b, o=o: N.math(o, a, b) for o in ("MULTIPLY", "ADD", "SUBTRACT")); V = {}
    def val(n):
        if n not in V: v = N.node("ShaderNodeValue"); v.name = "SL_Jul" + n; V[n] = v.outputs[0]
        return V[n]
    d = N.vmath("NORMALIZE", vec).outputs[0]; z = N.node("ShaderNodeSeparateXYZ"); L(d, z.inputs[0]); z0 = N.math("MAXIMUM", z.outputs["Z"], 0.0)
    sun = N.node("ShaderNodeCombineXYZ"); sun.name = "SL_TwSun"; flat = N.vmath("NORMALIZE", N.vmath("MULTIPLY", d, (1.0, 1.0, 0.0)).outputs[0]).outputs[0]
    cs = N.vmath("DOT_PRODUCT", flat, sun.outputs[0]).outputs["Value"]; near, far = N.ramp(cs, -0.35, 1.0), N.ramp(cs, 0.35, -0.75)      # towards / away from the sun
    exp_ = lambda h: N.math("EXPONENT", N.math("DIVIDE", z0, -h)); bell = lambda x, c0, w: N.math("EXPONENT", mul(N.math("POWER", N.math("DIVIDE", sub(x, c0), w), 2.0), -1.0))
    one = lambda k: tuple(float(v) for v in np.array(JUL[k]) / (np.array(JUL[k]) @ LUM)); hue = N.node("ShaderNodeRGB").outputs[0]; hue.default_value = (*one("blue"), 1.0)
    band = bell(z0, val("BeltZ"), 0.075); under = mul(N.ramp(sub(val("BeltZ"), z0), 0.01, 0.12), far)
    layers = (("lavender", mul(mul(bell(z0, add(val("BeltZ"), 0.065), 0.080), add(0.32, mul(far, 0.33))), N.math("MAXIMUM", val("Belt"), mul(val("Warm"), 0.5)))),
              ("peach", mul(mul(exp_(0.125), add(0.75, mul(near, 0.25))), mul(val("Warm"), 1.25))), ("pink", mul(mul(band, far), mul(val("Belt"), 0.54))),
              ("shadow", mul(mul(under, val("Belt")), mul(val("Red"), 0.45))), ("gold", mul(mul(exp_(0.16), near), mul(val("Warm"), 1.2))), ("orange", mul(mul(exp_(0.065), near), mul(val("Red"), 1.1))))
    for k, w in layers:
        m = N.node("ShaderNodeMix", data_type="RGBA"); L(N.math("MINIMUM", w, 1.0), m.inputs[0]); L(hue, m.inputs[6]); m.inputs[7].default_value = (*one(k), 1.0); hue = m.outputs[2]
    lum = N.vmath("DOT_PRODUCT", colour, tuple(LUM)).outputs["Value"]; tgt = N.vmath("SCALE", hue); L(mul(lum, sub(1.0, mul(mul(under, val("Belt")), 0.18))), tgt.inputs["Scale"])
    mx = N.node("ShaderNodeMix", data_type="RGBA"); L(val("All"), mx.inputs[0]); L(colour, mx.inputs[6]); L(tgt.outputs[0], mx.inputs[7]); out = mx.outputs[2]
    for k, w in (("orange", mul(mul(exp_(0.06), near), 2.0)), ("gold", mul(mul(exp_(0.15), near), 0.9)), ("peach", mul(mul(exp_(0.06), sub(1.0, near)), 0.45)), ("pink", mul(mul(band, far), mul(val("Belt"), 0.16)))):
        t = N.vmath("SCALE", one(k)); L(mul(w, val("Glow")), t.inputs["Scale"]); out = N.vmath("ADD", out, t.outputs[0]).outputs[0]
    return out


def set_twilight(nodes, el, az):
    b, a = twilight_state(el); J = {"SL_Jul" + k: v for k, v in july_state(el).items()}
    for n in nodes:
        k = n.name.split(".")[0]
        if k in J: n.outputs[0].default_value = J[k]
        if k == "SL_TwBlue": n.outputs[0].default_value = b
        if k == "SL_TwArch": n.outputs[0].default_value = a
        if k == "SL_TwSun": n.inputs[0].default_value, n.inputs[1].default_value = math.sin(math.radians(az)), math.cos(math.radians(az))


def build_world(S, el=30.0, az=200.0, season="photo"):
    """World 'SL_Sky': lighting rays see the Nishita sky without the disc; camera rays see it with its disc. Value node 'SL_Fade' = night fade."""
    import bpy
    w = bpy.data.worlds.get("SL_Sky") or bpy.data.worlds.new("SL_Sky"); S.world = w
    nt = w.node_tree; nt.nodes.clear(); N = _N(nt)
    sl, sc = _sky_node(N, el, az, False), _sky_node(N, el, az, True); sl.name, sc.name = "SL_SkyLight", "SL_SkyCam"
    lp = N.node("ShaderNodeLightPath")
    mx = N.node("ShaderNodeMix", data_type="RGBA"); nt.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0])
    dirv = N.node("ShaderNodeTexCoord").outputs["Generated"]
    nt.links.new(sl.outputs[0], mx.inputs[6]); nt.links.new(sc.outputs[0], mx.inputs[7]); tw = (twilight_july if season == "july" else twilight)(N, mx.outputs[2], dirv, "w"); w["season"] = season
    fd = N.node("ShaderNodeValue"); fd.name = "SL_Fade"; fd.outputs[0].default_value = sky_fade(el)
    bg = N.node("ShaderNodeBackground"); nt.links.new(tw, bg.inputs[0]); nt.links.new(fd.outputs[0], bg.inputs[1])
    out = N.node("ShaderNodeOutputWorld"); nt.links.new(bg.outputs[0], out.inputs[0])
    return w


def aerial_group(season="photo"):
    """Node group 'SL_Aerial' (Shader in -> Shader out): Beer-Lambert haze vs camera distance and height, in-scatter from the horizon sky."""
    import bpy
    g = bpy.data.node_groups.get("SL_Aerial")
    if g:
        assert g["season"] == season, "one season per scene"
        return g
    g = bpy.data.node_groups.new("SL_Aerial", "ShaderNodeTree")
    g["season"] = season; g.interface.new_socket("Shader", in_out="INPUT", socket_type="NodeSocketShader")
    g.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    nt = g.nodes; N = _N(g)
    gi, go = N.node("NodeGroupInput"), N.node("NodeGroupOutput")
    cd = N.node("ShaderNodeCameraData"); d = cd.outputs["View Distance"]
    geo = N.node("ShaderNodeNewGeometry")
    camz = N.node("ShaderNodeValue"); camz.name = "SL_CamZ"
    pz = N.node("ShaderNodeSeparateXYZ"); g.links.new(geo.outputs["Position"], pz.inputs[0])
    dz = N.math("SUBTRACT", pz.outputs["Z"], camz.outputs[0])
    taus = []
    for i in range(3):
        t = 0
        for s0, H in ((SIG_R0[i] * math.exp(-ALT_ASL / H_R), H_R), (SIG_A0[i], H_A)):
            x = N.math("DIVIDE", dz, H)
            # f = (1 - e^-x) / x, safe near 0: use x + 1e-4 sign-agnostic (|x| < 0.5 everywhere in this scene)
            xs = N.math("ADD", x, 1e-4)
            f = N.math("DIVIDE", N.math("SUBTRACT", 1.0, N.math("EXPONENT", N.math("MULTIPLY", xs, -1.0))), xs)
            tt = N.math("MULTIPLY", N.math("MULTIPLY", d, s0), f)
            t = tt if t == 0 else N.math("ADD", t, tt)
        taus.append(t)
    T = [N.math("EXPONENT", N.math("MULTIPLY", t, -1.0)) for t in taus]
    fac = N.math("SUBTRACT", 1.0, T[1])                               # BSDF weight = T_green (scalar mix)
    # in-scatter colour: horizon sky in the view azimuth, 2 deg up, x (1 - T_rgb); emitted with Mix fac (1 - T_g) -> divide it back out
    inc = geo.outputs["Incoming"]
    v = N.vmath("MULTIPLY", inc, (-1.0, -1.0, 0.0)).outputs[0]
    v = N.vmath("NORMALIZE", N.vmath("ADD", N.vmath("NORMALIZE", v).outputs[0], (0.0, 0.0, 0.035)).outputs[0]).outputs[0]
    sk = _sky_node(N, 30, 200, False); sk.name = "SL_HazeSky"; g.links.new(v, sk.inputs["Vector"])
    fd = N.node("ShaderNodeValue"); fd.name = "SL_Fade"
    one_m = N.node("ShaderNodeCombineXYZ")
    for i in range(3):
        g.links.new(N.math("DIVIDE", N.math("SUBTRACT", 1.0, T[i]), N.math("MAXIMUM", fac, 1e-6)), one_m.inputs[i])
    sc = N.vmath("SCALE", (twilight_july if season == "july" else twilight)(N, sk.outputs[0], v, "h")); g.links.new(N.math("MULTIPLY", fd.outputs[0], AIRLIGHT_K), sc.inputs["Scale"])
    col = N.vmath("MULTIPLY", sc.outputs[0], one_m.outputs[0])
    em = N.node("ShaderNodeEmission"); g.links.new(col.outputs[0], em.inputs[0])
    mix = N.node("ShaderNodeMixShader"); g.links.new(fac, mix.inputs[0]); g.links.new(gi.outputs[0], mix.inputs[1]); g.links.new(em.outputs[0], mix.inputs[2])
    lp = N.node("ShaderNodeLightPath")   # only camera / glossy / transmission paths see haze (diffuse bounces and shadows do not)
    vis = N.math("MAXIMUM", N.math("MAXIMUM", lp.outputs["Is Camera Ray"], lp.outputs["Is Glossy Ray"]), lp.outputs["Is Transmission Ray"])
    sel = N.node("ShaderNodeMixShader"); g.links.new(vis, sel.inputs[0]); g.links.new(gi.outputs[0], sel.inputs[1]); g.links.new(mix.outputs[0], sel.inputs[2])
    g.links.new(sel.outputs[0], go.inputs[0])
    return g


def add_aerial(mats, season="photo"):
    import bpy
    g = aerial_group(season); n = 0
    for m in mats:
        if m is None or not m.use_nodes or m.get("no_aerial") or m.get("sl_aerial"):
            continue
        out = next((x for x in m.node_tree.nodes if x.type == "OUTPUT_MATERIAL" and x.is_active_output), None)
        if out is None or not out.inputs["Surface"].links:
            continue
        src = out.inputs["Surface"].links[0].from_socket
        gn = m.node_tree.nodes.new("ShaderNodeGroup"); gn.node_tree = g; gn.name = "SL_Aerial"
        m.node_tree.links.new(src, gn.inputs[0]); m.node_tree.links.new(gn.outputs[0], out.inputs["Surface"])
        m["sl_aerial"] = 1; n += 1
    return n


def _stars_obj(S, minute):
    """Star dome: one vertex per star/planet on a 50 km dome, Mesh-to-Points (radius ~0.6 px), emission = flux x amp; camera rays only."""
    import bpy
    st = stars_state(minute)
    cam = S.camera; assert cam is not None, "apply() needs S.camera for the star size"
    res_x = S.render.resolution_x * S.render.resolution_percentage / 100
    hf = 2 * math.atan(cam.data.sensor_width / 2 / cam.data.lens) if cam.data.sensor_fit != "VERTICAL" else cam.data.angle
    pix = hf / res_x; rad = 0.6 * pix * DOME
    o = S.objects.get("SL_Stars")
    if o is None:
        me = bpy.data.meshes.new("SL_Stars"); o = bpy.data.objects.new("SL_Stars", me); S.collection.objects.link(o)
        for a in ("visible_diffuse", "visible_glossy", "visible_shadow", "visible_transmission", "visible_volume_scatter"):
            setattr(o, a, False)
        m = bpy.data.materials.new("SL_Star"); m["no_aerial"] = 1; nt = m.node_tree; nt.nodes.clear(); N = _N(nt)
        at_ = N.node("ShaderNodeAttribute", attribute_name="star_rgb"); af = N.node("ShaderNodeAttribute", attribute_name="star_L")
        em = N.node("ShaderNodeEmission"); nt.links.new(at_.outputs["Color"], em.inputs[0]); nt.links.new(af.outputs["Fac"], em.inputs[1])
        out = N.node("ShaderNodeOutputMaterial"); nt.links.new(em.outputs[0], out.inputs[0])
        me.materials.append(m)
        gm = o.modifiers.new("pts", "NODES"); g = bpy.data.node_groups.new("SL_StarPts", "GeometryNodeTree"); gm.node_group = g
        g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry"); g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        gi, go = g.nodes.new("NodeGroupInput"), g.nodes.new("NodeGroupOutput")
        mp = g.nodes.new("GeometryNodeMeshToPoints"); r = g.nodes.new("GeometryNodeInputNamedAttribute"); r.data_type = "FLOAT"; r.inputs["Name"].default_value = "star_r"
        sm = g.nodes.new("GeometryNodeSetMaterial"); sm.inputs["Material"].default_value = m
        g.links.new(gi.outputs[0], mp.inputs["Mesh"]); g.links.new(r.outputs["Attribute"], mp.inputs["Radius"])
        g.links.new(mp.outputs[0], sm.inputs[0]); g.links.new(sm.outputs[0], go.inputs[0])
    me = o.data; me.clear_geometry()
    show = st["amp"] > 1e-3
    alt, az = st["alt"][show], st["az"][show]
    cp = np.array(cam.matrix_world.translation)
    P = cp + DOME * np.stack([np.cos(alt) * np.sin(az), np.cos(alt) * np.cos(az), np.sin(alt)], 1)
    me.vertices.add(len(P)); me.vertices.foreach_set("co", P.astype(np.float32).ravel())
    disc = math.pi * rad * rad
    L = st["flux"][show] * st["amp"][show] * DOME * DOME / disc        # radiance of the disc so that its illuminance at the camera = flux x amp
    a = me.attributes.new("star_L", "FLOAT", "POINT"); a.data.foreach_set("value", L.astype(np.float32))
    c = me.attributes.new("star_rgb", "FLOAT_COLOR", "POINT"); rgb = np.ones((len(P), 4), np.float32); rgb[:, :3] = st["rgb"][show]
    c.data.foreach_set("color", rgb.ravel())
    rr = me.attributes.new("star_r", "FLOAT", "POINT"); rr.data.foreach_set("value", np.full(len(P), rad, np.float32))
    me.update(); o.hide_render = len(P) == 0
    return int(len(P))


def apply(S, minute, season="july"):
    """Set world, Sun lamp, aerial perspective, stars and exposure. season 'july': minute of day on 19 July 1974. season 'photo': the photo's
    sun exactly (photo_sun(): camera.json sun_az_deg / sun_el_deg, SPEC 3.5 "one sun"), spring date PHOTO_DAY; `minute` is ignored."""
    import bpy
    assert season in ("photo", "july"), season
    if season == "photo":
        az, el = photo_sun(); pt = photo_time(az, el)
        p = {"az": az, "el": el, "hhmm": f"{pt['date']} {pt['time_pdt']} (photo sun)"}; minute = int(pt["time_pdt"][:2]) * 60 + int(pt["time_pdt"][3:])
    else:
        p = at(int(minute)); el, az = p["el"], p["az"]
    sv = sun_vec(el, az)
    if "SL_Sky" not in bpy.data.worlds or S.world is None or S.world.name != "SL_Sky":
        build_world(S, el, az, season)
    assert S.world["season"] == season, "one season per scene"
    f = sky_fade(el)
    n_sky = 0
    for nt in [S.world.node_tree, aerial_group(season)]:
        set_twilight(nt.nodes, el, az)
        for n in nt.nodes:
            if n.bl_idname == "ShaderNodeTexSky":
                aim(n, el, az); n_sky += 1
            if n.name == "SL_Fade":
                n.outputs[0].default_value = f
            if n.name == "SL_CamZ" and S.camera is not None:
                n.outputs[0].default_value = S.camera.matrix_world.translation.z
    assert n_sky == 3, n_sky
    na = add_aerial(bpy.data.materials, season)
    L = S.objects.get("Sun")
    if L is None or L.type != "LIGHT":
        if L is not None:
            bpy.data.objects.remove(L)
        ld = bpy.data.lights.new("Sun", "SUN"); L = bpy.data.objects.new("Sun", ld); S.collection.objects.link(L)
    from mathutils import Vector
    L.data.angle = SUN_ANGLE; L.data.energy = sun_power(el); L.data.color = sun_color(el)
    L.rotation_euler = Vector(sv).to_track_quat("Z", "Y").to_euler(); L.hide_render = sun_power(el) <= 0
    ns = _stars_obj(S, int(minute)) if el < -2 and S.camera is not None else 0
    if el >= -2 and "SL_Stars" in S.objects:
        S.objects["SL_Stars"].hide_render = True
    ev = exposure_july(el, az) if season == "july" else exposure(el); S.view_settings.exposure = ev
    S["sl_minute"], S["sl_sun_el"], S["sl_sun_az"] = int(minute), el, az
    return {"minute": int(minute), "hhmm": p["hhmm"], "sun_az": round(az, 3), "sun_el": round(el, 3), "sun_power": round(sun_power(el), 5),
            "sky_fade": float(f"{f:.4g}"), "exposure": round(ev, 3), "stars_drawn": ns, "aerial_mats_added": na}


# ----------------------------------------------------------------------------- calibration (Blender, camera rays only: fast, deterministic)
def _render_world(S, path):
    import bpy
    S.render.filepath = path; S.render.image_settings.file_format = "OPEN_EXR"; S.render.image_settings.color_depth = "32"
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(path); a = np.empty(im.size[0] * im.size[1] * 4, np.float32); im.pixels.foreach_get(a)
    w, h = im.size; bpy.data.images.remove(im); os.remove(path)
    return a.reshape(h, w, 4)[::-1, :, :3].astype(np.float64)


def calibrate():
    """Nishita sun-disc normal irradiance (disc on - disc off, narrow camera on the sun) and horizontal sky irradiance (equirect of the sky,
    cos-weighted) for CAL_ELS; fits E0, tau (Beer-Lambert, Kasten-Young airmass) on el >= 3. Writes CAL."""
    import bpy, tempfile
    bpy.ops.wm.read_factory_settings(use_empty=True); S = bpy.context.scene
    S.render.engine = "CYCLES"; S.cycles.device = "CPU"; S.cycles.samples = 16; S.cycles.use_denoising = False
    S.view_settings.view_transform = "Standard"; S.view_settings.exposure = 0
    cd = bpy.data.cameras.new("c"); c = bpy.data.objects.new("c", cd); S.collection.objects.link(c); S.camera = c
    tmp = tempfile.mkdtemp(); rows = []
    from mathutils import Vector
    for el in CAL_ELS:
        az = 290.0
        w = build_world(S, el, az); sk = w.node_tree.nodes["SL_SkyCam"]; w.node_tree.nodes["SL_Fade"].outputs[0].default_value = 1.0
        # sky: equirect 256 x 128 of the lighting sky (no disc)
        cd.type = "PANO"; cd.panorama_type = "EQUIRECTANGULAR"; c.rotation_euler = (math.pi / 2, 0, -math.pi / 2); c.location = (0, 0, 0)
        S.render.resolution_x, S.render.resolution_y = 256, 128
        sk.sun_disc = False
        im = _render_world(S, os.path.join(tmp, "p.exr"))
        th = (0.5 - (np.arange(128) + 0.5) / 128) * math.pi                       # elevation of each row
        wgt = np.cos(th) * np.maximum(np.sin(th), 0) * (math.pi / 128) * (2 * math.pi / 256)
        Esky = (im * wgt[:, None, None]).sum((0, 1))
        # sun: 64 x 64 camera with a 2.4 deg field centred on the sun, disc on minus disc off
        if el >= 1:
            cd.type = "PERSP"; cd.sensor_fit = "HORIZONTAL"; cd.sensor_width = 36; cd.lens = 18 / math.tan(math.radians(1.2))
            c.rotation_euler = Vector(sun_vec(el, az)).to_track_quat("-Z", "Y").to_euler(); S.render.resolution_x = S.render.resolution_y = 64
            sk.sun_disc = True; on = _render_world(S, os.path.join(tmp, "a.exr")); sk.sun_disc = False; off = _render_world(S, os.path.join(tmp, "b.exr")); sk.sun_disc = True
            px = 2 * math.tan(math.radians(1.2)) / 64
            Esun = ((on - off) * px * px).sum((0, 1))
        else:
            Esun = np.zeros(3)
        rows.append((el, Esky.tolist(), Esun.tolist())); print(f"cal el {el:+5.1f}: sky_h {np.round(Esky, 5)}  sun_n {np.round(Esun, 4)}", flush=True)
    els = np.array([r[0] for r in rows], float); sun = np.array([r[2] for r in rows])
    k = els >= 3; m = np.array([airmass(e) for e in els[k]])
    tau, E0 = [], []
    for i in range(3):
        A = np.stack([np.ones(k.sum()), -m], 1); b, t = np.linalg.lstsq(A, np.log(sun[k, i]), rcond=None)[0]; E0.append(math.exp(b)); tau.append(t)
    fit_err = float(np.max(np.abs(np.log(np.array(E0)[None] * np.exp(-np.array(tau)[None] * m[:, None])) - np.log(sun[k]))))
    # lux scale: sun at el 64 deg through this air ~ 1.27e5 lx (Kasten-Young airmass, same tau) -> scene units per lux
    e_v = float(np.array(E0) @ LUM)
    j = dict(air=AIR, aerosol=AEROSOL, ozone=OZONE, els=els.tolist(), sky_h=[r[1] for r in rows], sun_n=sun.tolist(),
             sun_E0=E0, sun_tau=tau, fit_max_log_err=fit_err, scene_per_lux=e_v / 127500.0)
    os.makedirs(os.path.dirname(CAL), exist_ok=True); json.dump(j, open(CAL, "w"), indent=1)
    print(f"calibrated: E0 {np.round(E0, 4)} tau {np.round(tau, 4)} (fit max |log err| {fit_err:.3f}) -> {CAL}", flush=True)
    return j


# ----------------------------------------------------------------------------- test scene (previews in out/look/)
HEADING = 192.0   # test-scene camera azimuth: SPEC.md 3.5 / my skyline fit (193); the real camera is data/camera.json


def test_scene(view="lake", res=(480, 320), spp=32):
    """Simple scene: lake plane (water.py), a lawn/shore strip with a 2 deg beach (wet band), a dark basalt box 2 km away along HEADING and a
    lower bench box ~5 km away. view: 'lake' (photo heading, hfov 62), 'sun' (towards the 20:30 sun, az 300), 'water' (close-up: dry silt beach, wetness band, ripples, cliff reflection)."""
    import bpy
    from mathutils import Vector
    import water
    bpy.ops.wm.read_factory_settings(use_empty=True); S = bpy.context.scene
    S.render.engine = "CYCLES"; S.cycles.device = "CPU"; S.cycles.samples = spp; S.cycles.use_denoising = True
    S.cycles.denoiser = "OPENIMAGEDENOISE"; S.render.resolution_x, S.render.resolution_y = res; S.view_settings.view_transform = "AgX"
    S.cycles.max_bounces = 6
    h = math.radians(HEADING); fwd = Vector((math.sin(h), math.cos(h), 0)); right = Vector((math.cos(h), -math.sin(h), 0))

    def mat(name, rgb, rough, bump=0.0):
        m = bpy.data.materials.new(name); b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*rgb, 1); b.inputs["Roughness"].default_value = rough
        if bump:
            nt = m.node_tree; nn = nt.nodes.new("ShaderNodeTexNoise"); nn.inputs["Scale"].default_value = bump; nn.inputs["Detail"].default_value = 8
            bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.6; nt.links.new(nn.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
        return m

    def obj(name, verts, faces, m):
        me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in verts], [], faces); me.update(); o = bpy.data.objects.new(name, me)
        S.collection.objects.link(o); me.materials.append(m); return o

    def box(name, c, w, d, ht, m):
        v = [c + right * sx * w / 2 + fwd * sy * d / 2 + Vector((0, 0, z)) for z in (-5, ht) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        return obj(name, v, [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], m)
    bpy.ops.mesh.primitive_plane_add(size=40000, location=(0, 0, 0)); lk = bpy.context.object; lk.name = "Lake"
    # shore strip: flat lawn at +0.6 m up to 30 m ahead, then a 2 deg beach into the water (the wet band is on it)
    rows = [(-400, 0.6), (30, 0.6), (60, -0.6)]                      # lawn, then a 2.3 deg silt beach (water line at y ~44 m)
    v = [right * x + fwd * y + Vector((0, 0, z)) for y, z in rows for x in (-600, 600)]
    t = obj("Terrain", v, [(0, 1, 3, 2), (2, 3, 5, 4)], mat("T_lawn", (0.10, 0.13, 0.06), 0.85, 8.0))
    t.data.materials.append(mat("T_beach", (0.24, 0.21, 0.16), 0.8, 20.0)); t.data.polygons[1].material_index = 1
    basalt = mat("T_basalt", (0.050, 0.046, 0.042), 0.9, 0.02)
    box("Cliff2km", fwd * 2200, 2600, 400, 190, basalt)
    box("Bench5km", fwd * 5200 + right * 2300, 3000, 600, 70, basalt)
    cd = bpy.data.cameras.new("Camera"); cam = bpy.data.objects.new("Camera", cd); S.collection.objects.link(cam); S.camera = cam
    cd.sensor_fit = "HORIZONTAL"; cd.sensor_width = 36; cd.clip_end = 60000
    if view == "water":
        cam.location = fwd * 28 + Vector((0, 0, 2.2)); d = (fwd * 10 + right * 4 + Vector((0, 0, -2.3))).normalized(); cd.lens = 18 / math.tan(math.radians(25))
    elif view == "sun":
        a = math.radians(300.0); cam.location = (0, 0, 2.2); d = Vector((math.sin(a), math.cos(a), 0.06)).normalized(); cd.lens = 18 / math.tan(math.radians(31))
        b = math.radians(282.0); box("CliffSun", Vector((math.sin(b), math.cos(b), 0)) * 3000, 1500, 400, 120, basalt)   # beside the sun, not over it
    else:
        cam.location = (0, 0, 2.2); d = (fwd + Vector((0, 0, 0.02))).normalized(); cd.lens = 18 / math.tan(math.radians(31))
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    water.apply(S, lk, "july")
    return S


def render(S, minute, prefix):
    """apply(minute) + render -> <prefix>.exr (linear) + <prefix>_agx.png (Blender AgX at the exposure) + <prefix>_eye_srgb_8.png (eyepost)."""
    import bpy
    st = apply(S, minute)
    S.render.filepath = prefix + "_agx.png"; S.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    rr = bpy.data.images["Render Result"]
    im = S.render.image_settings; im.file_format = "OPEN_EXR"; im.color_depth = "32"
    rr.save_render(prefix + ".exr", scene=S)
    from gpurender import splitlib
    import eyepost
    lin = splitlib.read_exr(prefix + ".exr")[..., :3] * 2.0 ** st["exposure"]
    eyepost.write(eyepost.eye(lin, st["sun_el"]), None, prefix + "_eye_srgb_8.png")
    print("render", prefix, st, flush=True)
    return st


if __name__ == "__main__":
    if sys.argv[1:2] == ["calibrate"]:
        calibrate()
    elif sys.argv[1:2] == ["test"]:      # test VIEW RES SPP PREFIX HH:MM [HH:MM ...]
        view, res, spp, pre = sys.argv[2], tuple(int(v) for v in sys.argv[3].split("x")), int(sys.argv[4]), sys.argv[5]
        S = test_scene(view, res, spp)
        for t in sys.argv[6:]:
            render(S, int(t[:2]) * 60 + int(t[3:]), f"{pre}_{t.replace(':', '')}")
    else:
        print(coverage()); print("rise/set", rise_set())
        for h in ("05:40", "06:00", "09:00", "13:00", "18:00", "19:40", "20:30", "21:15", "22:00"):
            p = at(h); print(h, f"el {p['el']:+6.2f} az {p['az']:6.1f}", f"sun {sun_power(p['el']):.4f} EV {exposure(p['el']):+.2f}" if os.path.isfile(CAL) else "")
        print("moon (max alt at night, lit fraction):", moon_down())
        for hd in (192.0, None):
            az, el = ((hd - 75) % 360, 31.5) if hd else photo_sun()
            m, d = photo_minute(az, el); p = at(m)
            print(f"photo sun az {az:.1f} el {el:.1f} ({'heading 192' if hd else 'camera.json'}): July minute {p['hhmm']} sun az {p['az']:.1f} el {p['el']:.1f}, {d:.1f} deg away")
