# Does the quiet movement really show? Mean change (of 255) between screenshots a second apart, per part of the room. usage: moves.py NAME shot1.bmp shot2.bmp ...
import struct, sys
W, H = 2880, 1864; PARTS = {"vines": (1130, 1055, 1295, 1115), "trees": (1380, 1010, 1540, 1060), "plant": (2260, 1040, 2460, 1170), "wall": (1800, 300, 2300, 550), "sill": (1100, 1240, 1600, 1280)}
def bmp(f):
    b = open(f, "rb").read(); off, = struct.unpack_from("<I", b, 10); w, h = struct.unpack_from("<ii", b, 18); n = struct.unpack_from("<H", b, 28)[0] // 8; return b, off, w, abs(h), h < 0, n, (w * n + 3) // 4 * 4
S = [bmp(f) for f in sys.argv[2:]]; _, _, w, h, _, _, _ = S[0]; s = max(w / W, h / H); ox, oy = (w - W * s) / 2, (h - H * s) / 2; out = {}
for k, (x0, y0, x1, y1) in PARTS.items():
    X, Y = range(int(x0 * s + ox), int(x1 * s + ox)), range(int(y0 * s + oy), int(y1 * s + oy)); P = []
    for b, off, _, hh, down, n, st in S: P.append([b[off + (y if down else hh - 1 - y) * st + x * n + c] for y in Y for x in X for c in range(3)])
    out[k] = sum(sum(abs(p - q) for p, q in zip(A, B)) / len(A) for A, B in zip(P, P[1:])) / (len(P) - 1)
print("MOVES", sys.argv[1], f"{w}x{h}", {k: round(v, 2) for k, v in out.items()})
