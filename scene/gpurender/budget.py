# GPU time budget (hours) of the one-time render: SHARE (95 %) goes to the exterior plates, the rest to the interior keys + the (static) matte.
# Inputs are seconds per sample at FINAL size, measured by preflight on the GPU it runs on (the plate figure includes SS^2 and the window-only border).
# Live and daily parts (sprites, relight passes) are NOT in this budget.
PRICE = {"L4": 0.80, "4090": 0.55, "L40S": 1.00, "A6000": 0.70, "RTX6000Ada": 1.10, "A100-40": 1.30, "A100-80": 1.70, "H100": 2.50, "B200": 5.00}                  # $/h: g6.xlarge on-demand; RunPod/Vast RTX 4090 midpoint of the 0.40-0.70 range
PRICE_RANGE = {"L4": (0.80, 0.80), "4090": (0.40, 0.70), "L40S": (0.80, 1.60), "A6000": (0.45, 0.90), "RTX6000Ada": (0.75, 1.40), "A100-40": (1.00, 1.60), "A100-80": (1.30, 2.20), "H100": (1.50, 3.50), "B200": (3.00, 7.00)}   # L40S 48 GB: ASSUMED rental range
VRAM_GB = {"L4": 24, "4090": 24, "L40S": 48, "A6000": 48, "RTX6000Ada": 48, "A100-40": 40, "A100-80": 80, "H100": 80, "B200": 180}
SPEED = {"L4": 1.0, "4090": 3.0, "L40S": 3.5, "A6000": 2.0, "RTX6000Ada": 3.5, "A100-40": 1.3, "A100-80": 1.3, "H100": 2.0, "B200": 3.0}   # H100/B200 have NO ray-tracing cores: Cycles OptiX traverses in software, so they are slower than their price suggests (guesses). Speeds are relative to the L4, ASSUMED, not measured: override with SPEED_4090=...
NO_RT = ("A100-40", "A100-80", "H100", "B200")   # no RT cores: OptiX runs on the CUDA cores, Cycles slower than L40S / 4090; preflight measures the real rate


def kind_of(name, vram_gb):
    """GPU kind for the plan from the nvidia-smi name (+ VRAM for the two A100s), else None."""
    if "A100" in name: return "A100-80" if vram_gb > 60 else "A100-40"
    if "6000 Ada" in name: return "RTX6000Ada"
    return next((k for k in PRICE if k in name), None)


SHARE, MATTE_SPP, MIN_PLATE_SPP, MIN_INT_SPP = 0.95, 64, 16, 16
OVH_TILE_S, OVH_INT_S = 1.0, 2.0                    # ASSUMED fixed seconds per plate tile / interior frame (time-of-day sync, denoise setup, EXR write)
ASSUMED_L4_SEC_PER_SPP = {"plate": 0.20, "interior": 0.40, "matte": 0.05}   # ASSUMED placeholders for the printout; `run.sh preflight` replaces them by measurements


def plan(sec, hours, n_plate, n_int, kind, tiles=6, measured="L4", speed=None, strict=True, int_ss=2):
    """sec: dict plate/interior/matte seconds per sample measured on `measured`. -> spp per plate frame / interior key so that plates get SHARE of `hours`."""
    sp = {**SPEED, **(speed or {})}; r = sp[measured] / sp[kind]
    s = {p: v * r for p, v in sec.items()}
    s["interior"] *= int_ss ** 2   # interior keys are rendered supersampled (INT_SS=2: 4x the pixels per spp)
    total = hours * 3600
    matte_s = s["matte"] * MATTE_SPP
    t_plate = SHARE * total / n_plate - tiles * OVH_TILE_S
    t_int = ((1 - SHARE) * total - matte_s) / n_int - OVH_INT_S
    npl, ni = int(t_plate / s["plate"]), int(t_int / s["interior"])
    assert not strict or npl >= MIN_PLATE_SPP, f"plate would get {npl} spp (< {MIN_PLATE_SPP}): budget too small for {n_plate} frames"
    assert not strict or ni * int_ss ** 2 >= MIN_INT_SPP, f"interior would get {ni} spp (< {MIN_INT_SPP}) for {n_int} keys: budget too small for the 95/5 split"
    plate_h = n_plate * (npl * s["plate"] + tiles * OVH_TILE_S) / 3600
    int_h = (n_int * (ni * s["interior"] + OVH_INT_S) + matte_s) / 3600
    lo, hi = PRICE_RANGE[kind]
    return {"kind": kind, "hours": round(hours, 2), "usd": (round(hours * lo, 2), round(hours * hi, 2)), "usd_nominal": round(hours * PRICE[kind], 2),
            "plate_spp": npl, "interior_spp": ni, "int_ss": int_ss, "matte_spp": MATTE_SPP, "plate_s_per_frame": round(t_plate + tiles * OVH_TILE_S, 1),
            "interior_s_per_key": round(ni * s["interior"] + OVH_INT_S, 1), "plate_h": round(plate_h, 2), "interior_h": round(int_h, 2),
            "plate_share": round(plate_h / (plate_h + int_h), 3), "n_plate": n_plate, "n_int": n_int, "too_few_spp": npl < MIN_PLATE_SPP or ni * int_ss ** 2 < MIN_INT_SPP}


def show_plans(plans, hours, sizes=None):
    """plans: {(option, kind): plan dict}."""
    print(f"budget {hours:g} GPU-h, {SHARE:.0%} plates / {1 - SHARE:.0%} interior keys + matte (sprites and relight passes are separate). "
          f"Timings: see the line below (ASSUMED until `run.sh preflight` measures them).")
    opt = None
    for (o, k), p in plans.items():
        if o != opt:
            print(f"\nOption {o}: {p['n_plate']} plate frames, {p['n_int']} interior keys" + ("" if o == "B" else "  (per minute 06:00-21:30, for comparison)"))
            if sizes:
                z = sizes(p["n_plate"]); print(f"  sizes (estimates): EXR {z['exr_MB_per_frame']:.0f} MB/frame = {z['exr_GB_total']:.1f} GB, 16-bit PNG {z['png16_GB_total']:.1f} GB, "
                                                f"HEVC 10-bit {z['hevc10_MB_total']:.0f} MB, AV1 10-bit {z['av1_10_MB_total']:.0f} MB")
            opt = o
        print(f"  {k:10s} {p['hours']:g} h  ${p['usd'][0]:.2f}" + (f"-{p['usd'][1]:.2f}" if p['usd'][0] != p['usd'][1] else "") +
              f" (nominal ${p['usd_nominal']:.2f}) | plate {p['plate_spp']} spp x SS = {p['plate_s_per_frame']:.0f} s/frame ({p['plate_h']:.2f} h), "
              f"interior {p['interior_spp']} spp x {p['int_ss']}^2 = {p['interior_s_per_key']:.0f} s/key + matte {p['matte_spp']} spp once ({p['interior_h']:.2f} h), plate share {p['plate_share']:.0%}" + ("  [no RT cores: OptiX on CUDA cores, expect slower Cycles than L40S/4090; preflight measures the real rate]" if k in NO_RT else "") + ("  <-- BELOW MIN SPP, not usable" if p['too_few_spp'] else ""))

