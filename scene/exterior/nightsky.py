"""One night-sky model (numpy only), shared by exterior/sky.py (build), gpurender/timeofday.py (movie path) and exterior/stars.py (visibility).
Zenith luminance of the twilight sky vs the Sun's elevation (rough fit of published twilight luminances, down to the moonless rural floor of
4e-4 cd/m2), the sky luminance at any altitude / azimuth from the Sun, a de Vries-Rose -> Weber limiting-magnitude model, and the two fades:
  night_fade(el): camera-ray sky radiance relative to the -3 deg sky (1.0 at and above -3 deg).
  room_fade(el):  the older decade-per-3.2-deg fade of the world light (room fill, ground) with a 3e-4 floor; gpurender/timeofday.py's `sky_fade`."""
import numpy as np

_LZ = [(-90, 4e-4), (-18, 6e-4), (-16, 1.5e-3), (-14, 6e-3), (-12, 3e-2), (-10, 0.2), (-8, 1.2), (-6, 8.0), (-4, 60.0), (-2, 300.0), (0, 1500.0), (10, 8000.0), (90, 8000.0)]


def zenith_lum(sun_el):
    """Zenith sky luminance (cd/m2) for the Sun at sun_el (deg): log-linear table _LZ."""
    return float(10 ** np.interp(sun_el, [p[0] for p in _LZ], np.log10([p[1] for p in _LZ])))


def sky_lum(sun_el, alt, dazsun):
    """Sky luminance (cd/m2) at altitude alt (deg), azimuth difference to the sun dazsun (rad); arrays ok."""
    lz = 10 ** np.interp(sun_el, [p[0] for p in _LZ], np.log10([p[1] for p in _LZ]))
    tw = np.clip((lz - 4e-4) / max(lz, 1e-9), 0, 1)                               # twilight share of the zenith sky
    sunside = 0.5 * (1 + np.cos(dazsun)) * np.clip((sun_el + 20) / 20, 0, 1)
    return lz * (1 + 3.0 * np.exp(-np.maximum(alt, 0) / 12.0) * (0.3 + 0.7 * sunside) * tw) + 4e-4 * 1.0 * np.exp(-np.maximum(alt, 0) / 15.0)


def m_lim(L, L0=4e-4, Lw=0.1):
    L = np.asarray(L, float)
    t = np.where(L <= Lw, 0.5 * np.log10(1 + L / L0), 0.5 * np.log10(1 + Lw / L0) + np.log10(np.maximum(L, 1e-12) / Lw))
    return 6.9 - 2.5 * t


def visibility(m_eff, L):
    """-> (flux over threshold r, rendered amplitude 0..1)."""
    r = 10 ** (0.4 * (m_lim(L) - m_eff))
    s = np.clip((r - 0.6) / 2.4, 0, 1)
    return r, s * s * (3 - 2 * s)


def night_fade(el):
    return 1.0 if el >= -3 else zenith_lum(el) / zenith_lum(-3.0)


def room_fade(el):
    return 1.0 if el >= -3 else max(10 ** ((el + 3) / 3.2), 3e-4)


def exposure(el):
    """View exposure (EV): build.py's old steps (1.8 night, 0.8 day, 1.0 high sun) as one continuous curve. The single exposure curve of the build and the movie."""
    return float(np.interp(el, [-3, 0, 3, 20, 24], [1.8, 1.8, 0.8, 0.8, 1.0]))
