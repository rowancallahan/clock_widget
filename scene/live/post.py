# Alpha for each sprite = where it differs from the base frame (the part and its shadow; isolated denoiser speckle of the separately
# rendered crop is dropped: only regions (alpha > 0.1) with >= 12 core pixels (alpha > 0.5) not touching the crop border keep alpha). usage: python post.py dir
import json, sys, numpy as np
from scipy import ndimage as ndi
from PIL import Image
d = sys.argv[1]; M = json.load(open(f"{d}/meta.json")); base = np.asarray(Image.open(f"{d}/base.png").convert("RGB")).astype(np.float32)
for k, L in M["layers"].items():
    x0, y0, x1, y1 = L["box"]; b = base[y0:y1, x0:x1]
    for i in (M["only"][k] if "only" in M else range(len(L["angles"]))):   # --contrast-only sets: the rendered angles
        f = f"{d}/{k}_{i:03d}.png"; im = np.asarray(Image.open(f).convert("RGB")).astype(np.float32)
        # Cycles' border crop can round to 1 px more/less than the box: take the crop's own size, anchored at the box
        assert abs(im.shape[0] - b.shape[0]) <= 1 and abs(im.shape[1] - b.shape[1]) <= 1, (f, im.shape, b.shape)
        h, w = im.shape[:2]; L["box"] = [x0, y0, x0 + w, y0 + h]; b = base[y0:y0 + h, x0:x0 + w]
        assert b.shape == im.shape, (f, im.shape, b.shape)
        diff = np.abs(im - b).max(axis=2)
        a = np.clip((diff - 3) / 9, 0, 1)            # ignore denoiser noise below ~3/255
        lab, n = ndi.label(a > 0.1); core = ndi.sum(a > 0.5, lab, range(1, n + 1))   # weak regions (thin hands stay whole) and their core pixels
        edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))   # the part never reaches the crop border (box margin): edge noise does
        ok = [i + 1 for i in range(n) if core[i] >= 12 and i + 1 not in edge]
        if not ok:   # very noisy crops (the 1-spp tiny dry run): the noise joins the part to the border
            ok = [i + 1 for i in range(n) if core[i] >= 12]; print(f"WARNING {f}: part touches the crop border (noise): border rule skipped")
        assert ok, f"{f}: no part found"
        a *= ndi.binary_dilation(np.isin(lab, ok), iterations=1)   # the part and its shadow; drop the crop's denoiser speckle and edge patches
        Image.fromarray(np.dstack([im, a * 255]).astype(np.uint8), "RGBA").save(f)
    print("alpha", k, len(L["angles"]))
json.dump(M, open(f"{d}/meta.json", "w"), indent=1)   # boxes now match the crops
