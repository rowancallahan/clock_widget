# Pixel difference of two images, every channel of every layer: python exrdiff.py a b [max_mean max_abs]
# EXR (scanline; NONE / ZIPS / ZIP; HALF / FLOAT; multipart too) is read here in numpy, PNG through PIL. Asserts mean |d| and max |d|.
# Lossy DWAA/DWAB EXRs (the multilayer relight passes) are not decoded: same parts/channels and file size within 5 % only.
import sys, struct, zlib
import numpy as np


def _header(b, i):
    hd = {}
    while b[i] != 0:
        j = b.index(0, i); name = b[i:j].decode(); k = b.index(0, j + 1); typ = b[j + 1:k].decode()
        n = struct.unpack_from("<i", b, k + 1)[0]; hd[name] = (typ, b[k + 5:k + 5 + n]); i = k + 5 + n
    return hd, i + 1


def _part(b, hd, offs, multi, pre):
    ch, v, p = [], hd["channels"][1], 0
    while v[p] != 0:
        q = v.index(0, p); ch.append((v[p:q].decode(), struct.unpack_from("<i", v, q + 1)[0])); p = q + 17
        assert ch[-1][1] in (1, 2), f"pixel type {ch[-1][1]} (UINT) not supported"
    comp = hd["compression"][1][0]; assert comp in (0, 2, 3), f"compression {comp} not supported"
    x0, y0, x1, y1 = struct.unpack("<4i", hd["dataWindow"][1]); w = x1 - x0 + 1; lines = {0: 1, 2: 1, 3: 16}[comp]
    out = {pre + n: np.empty((y1 - y0 + 1, w), np.float32) for n, _ in ch}
    for o in offs:
        o += 4 if multi else 0; y, size = struct.unpack_from("<ii", b, o); d = b[o + 8:o + 8 + size]; nl = min(lines, y1 - y + 1)
        if comp != 0 and size < nl * w * sum(2 if t == 1 else 4 for _, t in ch):
            t = np.frombuffer(zlib.decompress(d), np.uint8).astype(np.int32)
            t = (np.cumsum(np.concatenate([[t[0]], t[1:] - 128])) & 0xFF).astype(np.uint8)          # predictor
            hlf = (len(t) + 1) // 2; r = np.empty_like(t); r[0::2] = t[:hlf]; r[1::2] = t[hlf:]; d = r.tobytes()   # de-interleave
        p = 0
        for yy in range(nl):
            for n, typ in ch:
                out[pre + n][y - y0 + yy] = np.frombuffer(d, np.float16 if typ == 1 else np.float32, w, p).astype(np.float32); p += w * (2 if typ == 1 else 4)
    return out


def headers(path):
    b = open(path, "rb").read(); assert b[:4] == b"\x76\x2f\x31\x01", "not an EXR"
    multi = bool(struct.unpack_from("<I", b, 4)[0] & 0x1000); hds, i = [], 8
    while True:
        hd, i = _header(b, i); hds.append(hd)
        if not multi or b[i] == 0: return hds


def read_exr(path):
    """-> {part/channel name: float32 (h, w)}; scanline single- or multi-part"""
    b = open(path, "rb").read(); assert b[:4] == b"\x76\x2f\x31\x01", "not an EXR"
    fl = struct.unpack_from("<I", b, 4)[0]; assert not fl & 0x200, "tiled EXR not supported"; multi = bool(fl & 0x1000)
    hds, i = [], 8
    while True:
        hd, i = _header(b, i); hds.append(hd)
        if not multi or b[i] == 0: break
    i += 1 if multi else 0
    out = {}
    for hd in hds:
        y0, y1 = struct.unpack("<4i", hd["dataWindow"][1])[1::2]
        n = struct.unpack("<i", hd["chunkCount"][1])[0] if multi else (y1 - y0 + 1 + {0: 1, 2: 1, 3: 16}[hd["compression"][1][0]] - 1) // {0: 1, 2: 1, 3: 16}[hd["compression"][1][0]]
        offs = struct.unpack_from(f"<{n}Q", b, i); i += 8 * n
        out.update(_part(b, hd, offs, multi, (hd["name"][1].decode().rstrip("\x00") + "/") if multi else ""))
    return out


def load(path):
    if path.endswith(".exr"): return read_exr(path)
    from PIL import Image
    a = np.asarray(Image.open(path)).astype(np.float32); return {"rgb": a / (65535.0 if a.max() > 255 else 255.0)}


if __name__ == "__main__":
    import os
    if sys.argv[1].endswith(".exr") and any(h["compression"][1][0] in (8, 9) for h in headers(sys.argv[1])):
        ha, hb = headers(sys.argv[1]), headers(sys.argv[2]); sa, sb = os.path.getsize(sys.argv[1]), os.path.getsize(sys.argv[2])
        key = lambda hs: [(h.get("name", ("", b""))[1], h["channels"][1]) for h in hs]
        assert key(ha) == key(hb) and abs(sa - sb) < 0.05 * sa, (sys.argv[2], sa, sb)
        print(f"  {sys.argv[2]}: lossy DWA, {len(ha)} parts: same channels, size {sa} vs {sb} (pixels not decoded)"); sys.exit(0)
    A, B = load(sys.argv[1]), load(sys.argv[2]); mm, mx = (float(sys.argv[3]), float(sys.argv[4])) if len(sys.argv) > 4 else (5e-4, 0.05)
    assert sorted(A) == sorted(B), (sorted(A), sorted(B))
    d = np.concatenate([np.abs(A[k] - B[k]).ravel() for k in A]); assert d.size
    print(f"  {sys.argv[2]}: {len(A)} channels, mean |d| {d.mean():.2g}, max {d.max():.3g}")
    assert d.mean() < mm and d.max() < mx, f"{sys.argv[2]} differs beyond rerun noise"
