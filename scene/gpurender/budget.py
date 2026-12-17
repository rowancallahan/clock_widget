# GPU time budget for the key frames: ~95 % of the GPU time goes to the exterior plate, ~5 % to interior + matte.
# Inputs are seconds per sample at FINAL size measured by preflight (the plate figure already includes SS^2 and the window-only border).
import json
PRICE = {"L4": 0.80, "4090": 0.55}      # $/h: README (g6.xlarge on-demand; RunPod/Vast 4090 midpoint of 0.40-0.70)
SPEED = {"L4": 1.0, "4090": 3.0}        # Cycles OptiX speed relative to the L4. ASSUMPTION (not measured here): override with SPEED_4090=...
KEYS, SHARE, MATTE_SPP, MIN_INT_SPP = 8, 0.95, 64, 32


def split(sec_per_spp, budget_usd, kind):
    """sec_per_spp: dict plate/interior/matte measured on `kind`. -> spp per key frame so the plate gets SHARE of the GPU time."""
    key_s = budget_usd / PRICE[kind] * 3600 / KEYS
    matte_s = sec_per_spp["matte"] * MATTE_SPP
    t_plate, t_int = SHARE * key_s, (1 - SHARE) * key_s
    ni = int((t_int - matte_s) / sec_per_spp["interior"])
    assert ni >= MIN_INT_SPP, f"interior would get {ni} spp (< {MIN_INT_SPP}): budget too small for the 95/5 split"
    npl = int(t_plate / sec_per_spp["plate"])
    return {"kind": kind, "key_s": round(key_s), "plate_spp": npl, "interior_spp": ni, "matte_spp": MATTE_SPP,
            "plate_s": round(npl * sec_per_spp["plate"]), "interior_s": round(ni * sec_per_spp["interior"]), "matte_s": round(matte_s),
            "plate_share": round(npl * sec_per_spp["plate"] / (npl * sec_per_spp["plate"] + ni * sec_per_spp["interior"] + matte_s), 3)}


def estimate(sec_per_spp, measured_kind, budget_usd=5.0, speed=None):
    """Scale the measurement from the GPU it was taken on to every GPU in PRICE."""
    sp = {**SPEED, **(speed or {})}; assert measured_kind in sp
    out = {}
    for k in PRICE:
        r = sp[measured_kind] / sp[k]
        out[k] = split({p: v * r for p, v in sec_per_spp.items()}, budget_usd, k)
    return out


def show(est, budget_usd):
    print(f"budget ${budget_usd:g} for {KEYS} key frames, {SHARE:.0%} of GPU time on the plate (sprites not included)")
    for k, e in est.items():
        print(f"  {k:5s} ${PRICE[k]:.2f}/h -> {budget_usd / PRICE[k]:.1f} h, {e['key_s'] / 60:.0f} min per key: plate {e['plate_spp']} spp "
              f"({e['plate_s'] / 60:.1f} min), interior {e['interior_spp']} spp ({e['interior_s'] / 60:.1f} min) + matte {e['matte_spp']} spp ({e['matte_s']} s); plate share {e['plate_share']:.0%}")
