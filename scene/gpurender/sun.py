# Solar position, NOAA solar calculator (Meeus ch. 25: apparent longitude with nutation/aberration, equation of time, NOAA refraction).
# Accuracy ~0.01 deg (2-3 s of sun motion). `python sun.py` cross-checks against pvlib's SPA (Reda & Andreas; needs `pip install pvlib`, not needed by the render).
# Site: Langhe (Piedmont) 44.6416 N, 7.9326 E; 19 July CEST (Europe/Rome, asserted to be UTC+2). The scene is Friday 19 July 1974; the sun uses
# 19 July 2026 as a proxy year (as before): the solar position on a calendar date repeats from year to year to ~0.1 deg (leap-year phase),
# and every timestamp in the pipeline is built on this one date (CEST asserted). Azimuth: degrees clockwise from north.
import math, datetime as dt
from zoneinfo import ZoneInfo

LAT, LON, TZ, DAY = 44.6416, 7.9326, ZoneInfo("Europe/Rome"), dt.date(2026, 7, 19)


def local(hhmm, day=DAY):
    """'HH:MM' -> aware local datetime (CEST)."""
    t = dt.datetime(day.year, day.month, day.day, int(hhmm[:2]), int(hhmm[3:5]), tzinfo=TZ)
    assert t.utcoffset() == dt.timedelta(hours=2), f"{t} is not CEST"
    return t


def position(t, lat=LAT, lon=LON):
    """aware datetime -> dict(az, el_true, el, dec, eot_min); `el` is the refracted (apparent) elevation, what the eye sees."""
    assert t.tzinfo is not None
    u = t.astimezone(dt.timezone.utc)
    jd = (u - dt.datetime(2000, 1, 1, 12, tzinfo=dt.timezone.utc)).total_seconds() / 86400 + 2451545.0
    T = (jd - 2451545.0) / 36525.0
    r, s, c = math.radians, math.sin, math.cos
    L0 = (280.46646 + T * (36000.76983 + T * 0.0003032)) % 360
    M = 357.52911 + T * (35999.05029 - 0.0001537 * T)
    e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T)
    C = s(r(M)) * (1.914602 - T * (0.004817 + 0.000014 * T)) + s(r(2 * M)) * (0.019993 - 0.000101 * T) + s(r(3 * M)) * 0.000289
    om = 125.04 - 1934.136 * T
    lam = L0 + C - 0.00569 - 0.00478 * s(r(om))
    eps = 23 + (26 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60) / 60 + 0.00256 * c(r(om))
    dec = math.degrees(math.asin(s(r(eps)) * s(r(lam))))
    y = math.tan(r(eps) / 2) ** 2
    eot = 4 * math.degrees(y * s(2 * r(L0)) - 2 * e * s(r(M)) + 4 * e * y * s(r(M)) * c(2 * r(L0)) - 0.5 * y * y * s(4 * r(L0)) - 1.25 * e * e * s(2 * r(M)))
    utc_min = u.hour * 60 + u.minute + u.second / 60 + u.microsecond / 6e7
    ha = (utc_min + eot + 4 * lon) / 4 % 360 - 180      # hour angle = true solar time/4 - 180, deg, west positive
    cz = s(r(lat)) * s(r(dec)) + c(r(lat)) * c(r(dec)) * c(r(ha))
    zen = math.degrees(math.acos(max(-1.0, min(1.0, cz))))
    az = math.degrees(math.acos(max(-1.0, min(1.0, (s(r(lat)) * cz - s(r(dec))) / (c(r(lat)) * s(r(zen)))))))
    az = (az + 180) % 360 if ha > 0 else (540 - az) % 360
    h = 90 - zen
    t_ = math.tan(r(h)) if abs(h) > 1e-9 else 1e-9   # NOAA refraction (10 C, 1010 mbar), arcsec -> deg
    ref = 0.0 if h > 85 else (58.1 / t_ - 0.07 / t_ ** 3 + 0.000086 / t_ ** 5 if h > 5 else
                              1735 + h * (-518.2 + h * (103.4 + h * (-12.79 + h * 0.711))) if h > -0.575 else -20.772 / t_) / 3600
    return {"az": az, "el_true": h, "el": h + ref, "dec": dec, "eot_min": eot}


def at(hhmm):
    return {**position(local(hhmm)), "hhmm": hhmm}


def rise_set():
    """(sunrise, sunset) 'HH:MM' local: apparent upper limb on the horizon (true elevation -0.833 deg), 1-minute resolution."""
    up = [m for m in range(1440) if position(local(f"{m // 60:02d}:{m % 60:02d}"))["el_true"] > -0.833]
    return f"{up[0] // 60:02d}:{up[0] % 60:02d}", f"{up[-1] // 60:02d}:{up[-1] % 60:02d}"


if __name__ == "__main__":
    import numpy as np, pandas as pd, csv, os
    ms = list(range(0, 1440, 5)); ts = [local(f"{m // 60:02d}:{m % 60:02d}") for m in ms]
    mine = np.array([[p["az"], p["el_true"]] for p in map(position, ts)])
    import pvlib
    spa = pvlib.solarposition.spa_python(pd.DatetimeIndex(ts), LAT, LON, altitude=0, pressure=0, delta_t=69.2)   # pressure 0: no refraction -> true elevation
    d = np.abs(mine - spa[["azimuth", "elevation"]].to_numpy()); d[:, 0] = np.minimum(d[:, 0], 360 - d[:, 0])
    day = np.array(ms) // 60 >= 5
    print(f"vs pvlib SPA: max |d az| {d[day, 0].max():.4f} deg, max |d el| {d[:, 1].max():.4f} deg (whole day, 5-min grid)")
    assert d[:, 1].max() < 0.02 and d[day, 0].max() < 0.05, "ephemeris disagrees with SPA"
    rows = list(csv.reader(open(os.path.join(os.path.dirname(__file__), "..", "..", "docs", "sun_langhe_2026-07-19.csv"))))[1:]
    dc = max(abs(float(r[1]) - position(local(r[0]))["el"]) for r in rows); da = max(abs(float(r[2]) - position(local(r[0]))["az"]) for r in rows if float(r[1]) > 0)
    print(f"vs docs/sun_langhe CSV: max |d el| {dc:.3f}, max |d az| {da:.3f} deg; rise/set {rise_set()}")
    for h in ("05:50", "06:00", "13:30", "21:15", "21:45", "00:00"):
        print(h, {k: round(v, 3) for k, v in at(h).items()})
