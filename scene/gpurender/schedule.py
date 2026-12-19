# Frame schedule of the movie (19 July, sun proxy year 2026 for the scene's 19 July 1974; local clock time CEST) and the GPU-time plan. Pure python (no bpy).
#   python schedule.py [BUDGET_H=5]      prints option B (default) vs option A, spp / hours / cost for L4 and 4090, file-size estimates
# Option B (default): every minute while the sun is low (05:40-08:00, 19:00-21:25), every 10 min otherwise, 2 lamp-lit night frames
#   (22:00, 00:00). Minutes in between are made by the player: crossfade (frames.json "blend": frame a, frame b, weight).
# Option A: every minute 06:00-21:30 (reference only).
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gpurender import sun, budget

LOW_SUN = ((5 * 60 + 40, 8 * 60), (19 * 60, 21 * 60 + 25))   # 19 July: sunrise 06:01, sunset 21:07 -> >= 15 min margin (asserted below)
DAY_END = 21 * 60 + 25
_rise, _set = (int(t[:2]) * 60 + int(t[3:]) for t in sun.rise_set())
assert _rise - LOW_SUN[0][0] >= 15 and LOW_SUN[1][1] - _set >= 15, f"low-sun windows must bracket sunrise {sun.rise_set()[0]} / sunset {sun.rise_set()[1]} by >= 15 min"
NIGHT = (22 * 60, 0)


def name(m):
    return f"{m // 60 % 24:02d}{m % 60:02d}"


def hhmm(m):
    return f"{m // 60 % 24:02d}:{m % 60:02d}"


def frames(option="B"):
    """sorted minutes-of-day (0..1439) that get a rendered plate."""
    if option == "A":
        return list(range(6 * 60, 21 * 60 + 31))
    assert option == "B", option
    s = set(range(8 * 60 + 10, 19 * 60, 10)) | set(NIGHT)
    for a, b in LOW_SUN:
        s |= set(range(a, b + 1))
    return sorted(s)


def interior_keys(fr):
    """The interior (lighting of the room, 5 % of the budget) is rendered on a coarser grid: every 10 min, the last daylight frame, the night frames."""
    k = {m for m in fr if m % 10 == 0 or m == DAY_END}
    assert fr[0] % 10 == 0 and DAY_END in k, "the first frame must be on the 10-min grid (no extrapolation)"
    return sorted(k)


def bracket(keys, m):
    """(a, b, minute_a, minute_b) with a <= m <= b among `keys`, wrapping past midnight."""
    lo = [k for k in keys if k <= m]; hi = [k for k in keys if k >= m]
    a = lo[-1] if lo else keys[-1] - 1440
    b = hi[0] if hi else keys[0] + 1440
    return a, b


def blend_table(keys):
    """minute -> (key_a, key_b, w): value = (1-w) * a + w * b in linear light. Exact frames have w = 0."""
    from gpurender import timeofday
    el = lambda m: sun.at(hhmm(m % 1440))["el"]
    out = {}
    for m in range(1440):
        a, b = bracket(keys, m)
        w = 0.0 if a == m else timeofday.blend_weight(el(m), el(a % 1440), el(b % 1440), m, a, b)
        out[m] = (a % 1440, b % 1440, round(w, 5))
    return out


def plan(hours=5.0, sec=None, option="B", kind="L4", tiles=6, strict=False):
    fr = frames(option); ik = interior_keys(fr)
    return {"option": option, "frames": len(fr), "interior_keys": len(ik), **budget.plan(sec or budget.ASSUMED_L4_SEC_PER_SPP, hours, len(fr), len(ik), kind, tiles, strict=strict)}


def sizes(n_frames, W=2880, H=1864):
    """File-size ESTIMATES (bytes). Assumptions, not measurements: half-float RGB EXR with ZIP ~ 55 % of raw for a denoised render (no grain in the linear EXR);
    the window region is where the frame changes. Video: 10-bit, GOP 12 so any minute is decodable quickly; HEVC main10 ~0.060 bits/pixel/frame
    at CRF 16-18 for a static scene with a slowly changing window, AV1 (SVT-AV1) ~0.7 of that; the static film grain adds ~30 %."""
    px = W * H
    exr = px * 3 * 2 * 0.55
    hevc = px * 0.060 * 1.3 / 8; av1 = hevc * 0.7
    return {"exr_MB_per_frame": exr / 1e6, "exr_GB_total": exr * n_frames / 1e9, "hevc10_MB_total": hevc * n_frames / 1e6, "av1_10_MB_total": av1 * n_frames / 1e6,
            "png16_GB_total": px * 3 * 2 * 0.6 * n_frames / 1e9}


if __name__ == "__main__":
    H = float(sys.argv[1]) if len(sys.argv) > 1 else float(os.environ.get("BUDGET_H", 5))
    fr = frames("B"); print(f"sunrise/sunset (upper limb) {sun.rise_set()}; option B frames: {len(fr)} = "
                            f"{sum(a <= m <= b for m in fr for a, b in LOW_SUN[:1])} ({hhmm(LOW_SUN[0][0])}-{hhmm(LOW_SUN[0][1])} per minute) + {sum(a <= m <= b for m in fr for a, b in LOW_SUN[1:])} ({hhmm(LOW_SUN[1][0])}-{hhmm(LOW_SUN[1][1])} per minute) "
                            f"+ {sum(8 * 60 + 10 <= m < 19 * 60 for m in fr)} (every 10 min) + {len(NIGHT)} night; interior keys {len(interior_keys(fr))}")
    budget.show_plans({(o, k): plan(H, option=o, kind=k) for o in ("B", "A") for k in budget.PRICE}, H, sizes)
    # live clock sprites (outside the plate/interior budget): one set = 184 crops = 1.12 full frames of pixels (measured on the 1440 meta), at N/4 spp,
    # rendered per light key (run.sh SPRITE_KEYS, default DIAL_KEYS); interior-like scene, so the interior rate per sample at 1x (it is quoted at INT_SS=2)
    n_keys = len(os.environ.get("SPRITE_KEYS", "06:00 12:00 20:30 23:30").split()) + 1; spp = int(os.environ.get("N", 1024)) // 4
    per_set = 1.12 * spp * budget.ASSUMED_L4_SEC_PER_SPP["interior"] / 4 + 184 * budget.OVH_INT_S
    print(f"sprites: {n_keys} light keys x 184 crops at {spp} spp: {per_set / 60:.1f} min per key, {n_keys * per_set / 60:.0f} min total on an L4 "
          f"(+{(n_keys - 1) * per_set / 60:.0f} min for the {n_keys - 1} keys beyond 15:00; ASSUMED rate and 2 s/crop overhead, not measured)")
