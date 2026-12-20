"""texlab common: seeded RNG, tileable fbm, MapSet (the map-set container) and 16-bit PNG writer.

Algorithms here are textbook (gaussian-filtered value noise, central-difference height->normal); no third-party code adapted.
Licence of this file: same as the repo.
"""
import hashlib, json, os, struct, zlib
import numpy as np
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
# fixed encodings (documented in README.md); delta = (v - 0.5) * 2 * RANGE
RANGE = dict(rough=0.5, spec=0.5, color=0.25, height_um=100.0)
UP = np.array([0.0, 0.0, 1.0])


def rng(seed, *tags):
    """Deterministic generator from (seed, tags): independent of call order."""
    return np.random.default_rng(int.from_bytes(hashlib.sha256(repr((seed,) + tags).encode()).digest()[:8], "little"))


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def fbm(shape, r, cells, octaves=4, wrap=True, gain=0.5):
    """Zero-mean unit-std fractal noise; `cells` = lowest-octave grid cells across the width. Tileable when wrap."""
    h, w = shape
    assert cells >= 1 and cells <= w
    out, amp = np.zeros(shape, np.float32), 1.0
    for o in range(octaves):
        ch, cw = max(2, int(cells * 2 ** o * h / w)), max(2, int(cells * 2 ** o))
        if cw > w or ch > h:
            break
        g = r.standard_normal((ch, cw)).astype(np.float32)
        out += amp * ndi.zoom(g, (h / ch, w / cw), order=3, mode="grid-wrap" if wrap else "nearest", grid_mode=True)[:h, :w]
        amp *= gain
    out -= out.mean()
    return out / (out.std() + 1e-9)


class MapSet:
    """All maps of one surface, as float32 arrays. Layers from different generators merge with `add`.

    height  (h,w)   um, signed (negative = groove)
    rough   (h,w)   roughness delta  (additive, clamp after)
    spec    (h,w)   specular delta   (additive on Specular IOR Level)
    coat    (h,w)   0..1 oily/lacquer film mask
    color   (h,w,3) albedo delta     (additive, linear)
    aniso   (h,w,2) strength*(cos 2t, sin 2t); t = highlight-streak tangent angle in UV space (x=U, y=V-down-in-image rows)
    dust    (h,w)   0..1 = 0..DUST_MAX_UM of settled dust
    """
    DUST_MAX_UM = 200.0

    def __init__(self, h, w, size_m):
        assert size_m[0] > 0 and size_m[1] > 0
        self.h, self.w, self.size_m = h, w, tuple(size_m)
        self.texel_um = size_m[0] * 1e6 / w
        assert abs(size_m[1] * 1e6 / h / self.texel_um - 1) < 0.02, "texels must be square (size_m aspect != w:h)"
        z = lambda *s: np.zeros(s, np.float32)
        self.m = dict(height=z(h, w), rough=z(h, w), spec=z(h, w), coat=z(h, w), color=z(h, w, 3), aniso=z(h, w, 2), dust=z(h, w))

    def add(self, other=None, **ch):
        src = other.m if other is not None else ch
        for k, v in src.items():
            assert k in self.m and v.shape == self.m[k].shape, k
            if k == "coat" or k == "dust":
                self.m[k] = 1 - (1 - self.m[k]) * (1 - np.clip(v, 0, 1))
            elif k == "aniso":
                a = self.m[k] + v
                mag = np.linalg.norm(a, axis=-1, keepdims=True)
                self.m[k] = a / np.maximum(mag, 1.0)
            else:
                self.m[k] = self.m[k] + v
        return self

    def normal(self, wrap):
        """Tangent-space OpenGL (+Y up in image = -row) normals from height; slopes are physical (um/um)."""
        hgt = self.m["height"]
        pad = "wrap" if wrap else "edge"
        p = np.pad(hgt, 1, mode=pad)
        dx = (p[1:-1, 2:] - p[1:-1, :-2]) / (2 * self.texel_um)
        dy_img = (p[2:, 1:-1] - p[:-2, 1:-1]) / (2 * self.texel_um)
        n = np.stack([-dx, dy_img, np.ones_like(dx)], -1)       # +Y up: image row grows downward, so +dh/drow tilts toward +Y
        return n / np.linalg.norm(n, axis=-1, keepdims=True)

    def save(self, folder, name, wrap, meta=None):
        os.makedirs(folder, exist_ok=True)
        m = self.m
        enc = lambda x, rng_: np.clip(0.5 + 0.5 * x / rng_, 0, 1)
        files = {
            "height": enc(m["height"], RANGE["height_um"]),
            "rough": enc(m["rough"], RANGE["rough"]),
            "spec": enc(m["spec"], RANGE["spec"]),
            "coat": np.clip(m["coat"], 0, 1),
            "dust": np.clip(m["dust"], 0, 1),
            "color": enc(m["color"], RANGE["color"]),
            "normal": 0.5 + 0.5 * self.normal(wrap),
            "aniso": np.concatenate([0.5 + 0.5 * m["aniso"], np.linalg.norm(m["aniso"], axis=-1, keepdims=True)], -1),
        }
        # scalar rotation 0..1 for Principled "Anisotropic Rotation" (t / 2pi, t in [0,pi)); strength in the aniso map B channel
        t = 0.5 * np.arctan2(m["aniso"][..., 1], m["aniso"][..., 0]) % np.pi
        files["aniso_rot"] = t / (2 * np.pi)
        paths = {}
        for k, a in files.items():
            paths[k] = f"{name}_{k}.png"
            write_png16(os.path.join(folder, paths[k]), a)
        man = dict(name=name, w=self.w, h=self.h, size_m=self.size_m, texel_um=self.texel_um, tileable=wrap, files=paths, ranges=RANGE, dust_max_um=self.DUST_MAX_UM)
        man.update(meta or {})
        json.dump(man, open(os.path.join(folder, f"{name}.json"), "w"), indent=1)
        return paths


def write_png16(path, a):
    """16-bit grey/RGB PNG (PIL cannot write 16-bit RGB). a float 0..1, shape (h,w) or (h,w,3)."""
    a = np.asarray(a)
    assert a.ndim in (2, 3) and (a.ndim == 2 or a.shape[2] == 3) and np.isfinite(a).all()
    h, w = a.shape[:2]
    q = np.round(np.clip(a, 0, 1) * 65535).astype(">u2")
    rows = np.concatenate([np.zeros((h, 1), np.uint8), q.reshape(h, -1).view(np.uint8)], 1)
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    ihdr = struct.pack(">IIBBBBB", w, h, 16, 0 if a.ndim == 2 else 2, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(rows.tobytes(), 1)) + chunk(b"IEND", b""))


def read_png16(path):
    """Counterpart of write_png16 (float 0..1); only for our own files."""
    d = open(path, "rb").read()
    assert d[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, ihdr = 8, b"", None
    while pos < len(d):
        n = struct.unpack(">I", d[pos:pos + 4])[0]; t = d[pos + 4:pos + 8]; body = d[pos + 8:pos + 8 + n]
        if t == b"IHDR": ihdr = struct.unpack(">IIBBBBB", body)
        if t == b"IDAT": idat += body
        pos += 12 + n
    w, h, bd, ct = ihdr[:4]
    assert bd == 16
    ch = 1 if ct == 0 else 3
    raw = np.frombuffer(zlib.decompress(idat), np.uint8).reshape(h, 1 + w * ch * 2)
    assert (raw[:, 0] == 0).all()
    a = raw[:, 1:].copy().view(">u2").astype(np.float32) / 65535
    return a.reshape(h, w) if ch == 1 else a.reshape(h, w, 3)


def res_for_coverage(px, lo=256, hi=8192, oversample=1.0):
    """Texture resolution from the longest on-screen extent of the surface (final-frame pixels): next pow2, clamped."""
    assert px > 0
    r = 1 << int(np.ceil(np.log2(px * oversample)))
    return int(min(max(r, lo), hi))
