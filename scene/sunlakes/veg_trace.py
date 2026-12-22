"""Trace of the old cottonwood's branches in ref/Park_Lake_5145.jpg -> data/tree_trace.json (2D polylines with widths, photo pixels).

    python veg_trace.py            # writes data/tree_trace.json and out/veg/tree_trace.png (trace drawn over the photo)

Method (x 0-600, y 0-520):
  * branch mask: dark-on-bright. Background = grey closing (13 px) of the luminance; a pixel is branch where it is > 22 below the
    background above the skyline (data/skyline_ref.json), or > 30 below and darker than 40 on the cliff. Only components touching the
    sky part are kept (drops cliff texture and the willow).
  * centrelines: Zhang-Suen thinning of the mask; widths = 2 x distance transform on the skeleton.
  * trunk: centre and width per row from its right edge (half-max of the trunk / background luminance, median-smoothed over the limb
    junctions) and a width profile read by eye where the left edge shows (rows 140-200, 380-420); the cut stub: by eye (STUB).
  * main limbs: shortest thick-weighted paths through the skeleton between anchor points picked by eye (MAIN).
  * twig widths: sub-pixel, from the light missing across the twig in linear light (ink_width), then made growth-consistent (tree_widths).
  * the limbs of the hanging crown (EYE) and the twigs in front of the dark cliff (FAN): by eye on magnified crops; EYE snapped to the ink.
  * twigs: the rest of the skeleton split at junctions into polylines, each attached (parent, at) to the branch it touches, breadth
    first from the trunk and main limbs.

JSON: {"image", "size", "branches": [{"name", "kind": trunk|main|twig, "parent": index or -1, "at": index into the parent's points,
       "pts": [[u, v], ...], "w": [width px, ...]}]}; branches are in parent-before-child order.
"""
import json, os
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
import veg_common as C

X1, Y1 = 600, 520
OUT = os.path.join(C.HERE, "data", "tree_trace.json")
# main limbs: anchor chains (photo px) through which the shortest thick path is taken
MAIN = {
    "hero": [(52, 218), (120, 205), (200, 218), (300, 266), (330, 277), (345, 273), (366, 266)],
    "curl": [(222, 226), (232, 195), (222, 180)],
}
# limbs of the hanging crown, read by eye on 12 x gridded crops and snapped to the ink: kind, points, base and tip width (px)
EYE = {
    "fork_up": ("main", [(331, 274), (332, 262), (334, 250), (337, 235), (338, 225), (341, 214), (341, 205), (339, 196), (338, 189)], 6.5, 3.8),
    "fork_right": ("main", [(366, 266), (372, 261), (380, 253), (388, 249), (395, 246), (402, 238), (408, 228), (410, 218), (413, 210), (414, 203), (413, 193), (416, 186), (420, 174), (421, 168)], 6.0, 2.4),
    "cross": ("main", [(334, 258), (343, 258.5), (350, 259), (360, 262), (372, 268), (385, 274), (400, 278)], 4.6, 4.2),
    "upright": ("main", [(400, 278), (404, 274), (408, 268), (412, 262), (417, 253), (422, 245), (423, 235), (425, 225), (424, 214)], 3.8, 3.0),
    "join": ("twig", [(414, 210), (419, 212), (424, 214)], 3.0, 2.6),
    "u1": ("twig", [(338, 189), (350, 189), (360, 190.5), (372, 191.5), (383, 192), (392, 187), (401, 181), (407, 178)], 2.8, 2.2),
    "u1b": ("twig", [(340, 194.5), (345, 193), (351, 191)], 2.0, 1.5),
    "u2": ("twig", [(407, 178), (408, 172), (406, 163), (405, 158)], 2.0, 1.6),
    "u3": ("twig", [(394, 184), (394, 178), (398, 169), (401, 161), (405, 157)], 1.5, 1.2),
    "u4": ("twig", [(354, 189), (354, 180), (355, 176), (360, 170), (362, 165), (359, 160), (355, 157), (344, 156), (342, 148), (339, 139), (335, 128), (335, 120), (337, 110), (339, 104), (338, 98), (333, 91), (327, 85)], 2.2, 1.2),
    "u5": ("twig", [(338, 188), (337, 176), (333, 168), (329, 161), (325, 157)], 1.5, 1.2),
    "u6": ("twig", [(338, 187), (335, 181), (330, 178), (325, 178)], 1.5, 1.2),
    "u7": ("twig", [(339, 198), (334, 194), (325, 190)], 1.3, 1.1),
    "u8": ("twig", [(340, 206), (334, 201), (325, 194)], 1.5, 1.2),
    "u9": ("twig", [(337, 224), (332, 219), (325, 217.5)], 1.1, 0.9),
    "b1": ("twig", [(421, 168), (420, 161), (415, 154), (407, 150), (402, 146), (395, 142), (386, 138), (380, 134), (372, 127), (366, 119), (365, 110), (365, 100), (366, 92), (367, 80)], 2.2, 1.0),
    "b2": ("twig", [(421, 168), (417, 165), (411, 160), (404, 156.5), (398, 150), (390, 143), (383, 137), (375, 130), (368, 125), (360, 118), (350, 112), (340, 107)], 1.8, 1.0),
    "b3": ("twig", [(398, 150), (390, 145), (380, 140), (375, 136), (368, 133), (360, 131), (350, 130.5), (342, 130)], 1.2, 0.8),
    "b4": ("twig", [(402, 146), (403, 138), (405, 128), (406, 124), (410, 119), (415, 116.5), (420, 112), (425, 109), (433, 104.5), (445, 99), (460, 98.5), (470, 91)], 1.7, 0.8),
    "b5": ("twig", [(406, 149), (410, 141), (409, 132), (406, 124), (403, 117), (407, 109), (409, 94)], 1.2, 0.9),
    "r1": ("twig", [(421, 169), (428, 166), (433, 161), (440, 158), (446, 155), (452, 153.5), (458, 150), (463, 147), (470, 144.5), (480, 142), (487, 141.5), (494, 141.5), (497, 144)], 2.4, 1.2),
    "r2": ("twig", [(432, 162), (438, 162), (446, 163), (455, 166), (460, 171), (462, 176), (468, 176), (472, 174.5), (478, 172), (485, 171), (492, 170), (497, 167), (502, 165), (510, 164), (520, 164)], 1.7, 0.9),
    "s1": ("twig", [(424, 214), (430, 215.5), (440, 215.5), (450, 214.5), (460, 212), (463, 214), (470, 217), (480, 218.5), (490, 220.5), (500, 226), (508, 229.5)], 2.6, 1.2),
    "s2": ("twig", [(424, 213), (429, 208), (435, 206.5), (443, 206.5), (450, 209), (460, 208.5), (468, 206.5), (475, 207), (483, 205.5), (495, 207), (503, 204.5), (511, 204.5), (518, 208), (530, 213), (540, 217), (550, 221)], 2.6, 1.0),
    "s3": ("twig", [(461, 209), (462, 200), (461.5, 190), (460, 182), (461, 178), (463, 176)], 2.0, 1.6),
    "s4": ("twig", [(468, 206), (468, 200), (470, 192), (471, 185), (470, 177), (465, 169), (458, 161), (455, 158)], 1.6, 1.1),
    "s5": ("twig", [(462, 190), (468, 187.5), (475, 188), (485, 189), (494, 189), (499, 192), (504, 195), (515, 195), (530, 196.5), (545, 197)], 1.5, 0.9),
    "s6": ("twig", [(475, 208), (483, 209), (490, 210), (497, 213), (502, 216), (510, 218.5), (519, 220), (527, 226)], 1.3, 0.9),
    "s7": ("twig", [(480, 172), (480, 164), (479, 156), (478, 150)], 1.4, 0.8),
    "s7b": ("twig", [(480, 169), (473, 166), (466, 160), (462, 156)], 1.1, 0.9),
    "s8": ("twig", [(478, 173), (485, 175), (492, 176), (500, 179.5), (508, 180.5), (514, 180)], 1.5, 1.0),
    "l1": ("twig", [(424, 241), (431, 240.5), (440, 241), (448, 242), (455, 245)], 1.6, 0.9),
    "l2": ("twig", [(420, 249), (428, 254), (435, 256), (443, 256)], 1.3, 0.8),
    "l3": ("twig", [(431, 241.5), (440, 248), (448, 254), (455, 261)], 1.1, 0.8),
    "l4": ("twig", [(420, 249.5), (414, 250), (408, 252), (404, 259)], 1.4, 1.1),
    "l5": ("twig", [(443, 240), (448, 234), (455, 227)], 1.0, 0.8),
}
# twigs in front of the dark cliff, where the mask finds nothing: read by eye on a 12 x contrast-stretched crop, (u, v), base and tip width (px)
FAN = [([(400, 279), (410, 281), (417, 288), (424, 294), (432, 298), (440, 304), (448, 311), (456, 320), (465, 330), (473, 337)], 4.0, 1.9),
       ([(473, 337), (480, 335.5), (490, 332), (497, 334), (501, 337), (506, 342), (512, 344.5), (518, 346), (526, 347), (533, 347)], 1.7, 0.8),
       ([(473, 337), (477, 343), (482, 349), (490, 351), (498, 355), (506, 359.5), (514, 361)], 1.1, 0.6),
       ([(490, 332), (496, 328), (500, 323), (499, 319)], 1.0, 0.6),
       ([(501, 337), (507, 334.5), (515, 331.5), (524, 328), (532, 327)], 0.9, 0.6),
       ([(506, 342), (510, 348), (514, 352), (520, 357), (525, 359)], 0.9, 0.6),
       ([(448, 311), (452, 314), (456, 317), (464, 318), (470, 320.5), (478, 321.5), (488, 321), (498, 322)], 1.4, 0.7),
       ([(400, 279), (408, 285), (415, 291), (421, 298), (428, 302), (434, 310)], 1.3, 0.7),
       ([(421, 298), (430, 300), (437, 308)], 0.8, 0.5),
       ([(406, 279), (413, 279.5), (417, 277.5), (424, 277), (430, 278), (435, 280), (441, 277.5)], 2.0, 1.0),
       ([(413, 279.5), (420, 284), (428, 289), (433, 294), (438, 299), (446, 306)], 1.1, 0.7),
       ([(435, 280), (440, 284), (446, 288), (451, 294), (455, 299), (461, 306), (466, 309), (472, 312), (477, 317)], 1.1, 0.7),
       ([(451, 294), (456, 297), (462, 303), (470, 308)], 0.7, 0.5),
       ([(465, 330), (473, 329), (477, 323)], 0.7, 0.5),
       ([(390, 278), (396, 284), (400, 286), (407, 284)], 0.8, 0.5),
       ([(262, 242), (268, 236), (276, 234), (288, 230), (302, 222)], 0.9, 0.5),
       ([(337, 247), (349, 246), (358, 253), (366, 262)], 2.0, 1.3),
       ([(362, 249), (376, 249), (382, 254), (388, 262), (396, 273)], 1.6, 1.2)]
TRUNK_W = ([0, 100, 170, 400, 515], [16, 24, 32, 59, 72])        # trunk width (px) by row, from the visible left edge
STUB = [(46, 314, 36), (60, 313, 30), (75, 311, 25), (90, 308, 23), (102, 303, 24), (110, 299, 23), (115, 298, 17)]   # (u, v, width) by eye on an 8 x crop


def load():
    im = np.asarray(Image.open(C.REF).convert("RGB"), float)
    assert im.shape[:2] == (853, 1280), im.shape
    return im[:Y1, :X1] @ [0.299, 0.587, 0.114]


def skyline():
    sk = json.load(open(os.path.join(C.HERE, "data", "skyline_ref.json")))["skyline"]
    return np.interp(np.arange(X1), sk["x"], sk["y"])


TRUNK_RIGHT = ([0, 40, 80, 100, 120, 140, 160, 200, 240, 280, 340, 380, 420, 460, 490, 515],
               [3, 8, 13, 20, 30, 36, 40, 42, 45, 52, 58, 62, 65, 69, 75, 85])        # trunk right edge by eye (photo px)


def trunk_centre(lum):
    """Per row: (centre u, width) of the trunk. Right edge: the eye estimate TRUNK_RIGHT moved to the strongest dark-to-bright step
    within +-6 px (rows where a limb leaves the trunk keep the eye estimate)."""
    rows = np.arange(0, 516)
    eye = np.interp(rows, *TRUNK_RIGHT)
    g = np.gradient(nd.uniform_filter(lum, 3), axis=1)
    right = eye.copy()
    for y in rows:
        if 190 < y < 240 or 275 < y < 330:
            continue
        x0 = int(round(eye[y])); xs = np.arange(max(x0 - 6, 1), x0 + 7)
        k = int(np.argmax(g[y, xs]))
        if g[y, xs[k]] > 6:
            right[y] = xs[k] + 0.5
    right = nd.uniform_filter1d(nd.median_filter(right, 9), 9, mode="nearest")
    w = np.interp(rows, *TRUNK_W)
    return np.stack([right - w / 2, rows], -1), w


def refine_across(lum, pts, half=14):
    """Centre and width of the dark band across the polyline at each point (half-max of the local min / background)."""
    pts = np.asarray(pts, float)
    out, ws = [], []
    for i, p in enumerate(pts):
        d = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]; d /= np.linalg.norm(d)
        nrm = np.array([-d[1], d[0]]); o = np.arange(-half, half + 1)
        q = p[None] + o[:, None] * nrm[None]
        prof = nd.map_coordinates(lum, [q[:, 1], q[:, 0]], order=1, mode="nearest")
        c = half + int(np.argmin(prof[half - 5: half + 6])) - 5
        thr = 0.5 * (prof[c] + np.median(np.r_[prof[:4], prof[-4:]]))
        a = c
        while a > 0 and prof[a - 1] < thr:
            a -= 1
        b = c
        while b < len(prof) - 1 and prof[b + 1] < thr:
            b += 1
        out.append(p + nrm * (0.5 * (a + b) - half)); ws.append(b - a + 1)
    return np.array(out), np.array(ws, float)


def ink_width(lum, pts, w):
    """Sub-pixel branch width (px): the light missing across the polyline, as a fraction of what a black branch in front of the local
    background would take. In linear light: a pixel half covered by a twig is half as bright in light, but only 27 % darker in sRGB code."""
    lin = (lum / 255.0) ** 2.2
    bg = nd.grey_closing(lin, size=(17, 17)); dark = np.clip((bg - lin) / np.maximum(bg - 0.008, 0.02), 0, 1)
    pts = np.asarray(pts, float); tan = np.gradient(pts, axis=0); tan /= np.maximum(np.linalg.norm(tan, axis=1, keepdims=True), 1e-9)
    nrm = np.stack([-tan[:, 1], tan[:, 0]], -1)
    out = []
    for p, n, ww in zip(pts, nrm, w):
        h = ww / 2 + 1.0; o = np.arange(-h, h + 1e-6, 0.25)
        q = p[None] + o[:, None] * n[None]
        out.append(nd.map_coordinates(dark, [q[:, 1], q[:, 0]], order=1, mode="nearest").sum() * 0.25)
    out = np.array(out)
    dim = nd.map_coordinates(bg, [pts[:, 1], pts[:, 0]], order=1, mode="nearest") < 0.16     # on the dark cliff the contrast says little
    out[dim] = np.minimum(out[dim], np.asarray(w)[dim])
    return nd.median_filter(out, min(5, len(out)), mode="nearest")


def snap(lum, P, w):
    """Move an eye-drawn polyline (at most 2 px across) onto the centroid of the ink under it."""
    lin = (lum / 255.0) ** 2.2; dark = np.clip(nd.grey_closing(lin, size=(17, 17)) - lin, 0, 1)
    tan = np.gradient(P, axis=0); tan /= np.linalg.norm(tan, axis=1, keepdims=True); nrm = np.stack([-tan[:, 1], tan[:, 0]], -1)
    o = np.arange(-4, 4.01, 0.25); s = []
    for p, n, ww in zip(P, nrm, w):
        q = p[None] + o[:, None] * n[None]
        a = nd.map_coordinates(dark, [q[:, 1], q[:, 0]], order=1, mode="nearest") * np.exp(-np.maximum(np.abs(o) - ww / 2, 0) ** 2 / 2)
        s.append(np.clip((a * o).sum() / max(a.sum(), 1e-6), -2, 2) if a.max() > 0.15 else 0.0)
    return P + nrm * nd.gaussian_filter1d(nd.median_filter(np.array(s), 5, mode="nearest"), 1.0, mode="nearest")[:, None]


def falling(w, wt):
    """Weighted least-squares fit of w that never grows from base to tip (pool adjacent violators), lightly smoothed."""
    P = []
    for a, b in zip(w, wt):
        P.append([a * b, b, 1])
        while len(P) > 1 and P[-2][0] / P[-2][1] < P[-1][0] / P[-1][1]:
            q = P.pop(); P[-1] = [P[-1][k] + q[k] for k in range(3)]
    f = np.concatenate([np.full(n, a / b) for a, b, n in P])
    return nd.uniform_filter1d(f, 5, mode="nearest")


def tree_widths(B):
    """Growth-consistent widths: each branch falls from base to tip, no branch starts thicker than its parent there, and a parent carries
    at least its thickest child up to the point where that child leaves."""
    for b in B[2:]:
        w = np.asarray(b["w"], float); wt = np.ones(len(w))
        if b["kind"] == "twig":                                             # the first points lie inside the parent
            d = np.linalg.norm(np.asarray(b["pts"], float) - np.asarray(B[b["parent"]]["pts"], float)[b["at"]], axis=1)
            wt[d < 0.6 * B[b["parent"]]["w"][b["at"]] + 1] = 0.05
        b["w"] = falling(w, wt)
    for b in B[:1:-1]:
        if b["parent"] > 1:
            p = B[b["parent"]]; p["w"][:b["at"] + 1] = np.maximum(p["w"][:b["at"] + 1], 0.95 * min(b["w"][0], 1.6 * p["w"][b["at"]]))
    for b in B[2:]:
        b["w"] = np.minimum(b["w"], B[b["parent"]]["w"][b["at"]] if b["parent"] > 1 else 99.0)


def branch_mask(lum, trunk):
    bg = nd.grey_closing(lum, size=(13, 13)); dark = bg - lum
    rows = np.arange(Y1)[:, None]; sky = skyline()[None]
    above = rows < sky - 1
    m = np.where(above, dark > 22, (dark > 30) & (lum < 40)) & (rows < 380)
    c, w = trunk
    tr = np.interp(np.arange(Y1), c[:, 1], c[:, 0] + w / 2)
    m &= np.arange(X1)[None] > tr[:, None] + 1                 # the trunk is traced separately
    lab, n = nd.label(m, np.ones((3, 3)))
    keep = np.zeros(n + 1, bool); keep[np.unique(lab[m & above])] = True; keep[0] = False
    size = nd.sum(m, lab, np.arange(n + 1)); keep &= size >= 25
    return keep[lab]


def thin(m):
    """Zhang-Suen thinning (vectorised)."""
    m = np.pad(m.astype(np.uint8), 1)
    while True:
        changed = False
        for step in (0, 1):
            P = [np.roll(np.roll(m, -dy, 0), -dx, 1) for dy, dx in ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))]
            B = sum(P)
            A = sum(((P[k] == 0) & (P[(k + 1) % 8] == 1)) for k in range(8))
            c1 = (P[0] * P[2] * P[4] == 0) if step == 0 else (P[0] * P[2] * P[6] == 0)
            c2 = (P[2] * P[4] * P[6] == 0) if step == 0 else (P[0] * P[4] * P[6] == 0)
            d = (m == 1) & (B >= 2) & (B <= 6) & (A == 1) & c1 & c2
            if d.any():
                m[d] = 0; changed = True
        if not changed:
            return m[1:-1, 1:-1].astype(bool)


NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def pix_graph(sk, wmap):
    ys, xs = np.nonzero(sk)
    idx = -np.ones(sk.shape, int); idx[ys, xs] = np.arange(len(ys))
    I, J, W = [], [], []
    for dy, dx in NB:
        y2, x2 = ys + dy, xs + dx
        ok = (y2 >= 0) & (y2 < sk.shape[0]) & (x2 >= 0) & (x2 < sk.shape[1])
        j = np.full(len(ys), -1); j[ok] = idx[y2[ok], x2[ok]]
        ok = j >= 0
        L = np.hypot(dy, dx)
        I.append(np.nonzero(ok)[0]); J.append(j[ok]); W.append(L / (0.3 + wmap[ys[ok], xs[ok]]) ** 2)
    G = coo_matrix((np.concatenate(W), (np.concatenate(I), np.concatenate(J))), shape=(len(ys),) * 2).tocsr()
    return G, ys, xs, idx


def main_paths(m, lum):
    """Minimal paths through the branch mask, weighted to stay on its medial axis (cost ~ 1 / distance-to-edge^2)."""
    cor = corridor()
    m = m | ((lum < 42) & cor)
    m = m | (nd.binary_closing(m, np.ones((3, 3))) & cor)
    lab, _ = nd.label(m, np.ones((3, 3)))
    u0, v0 = MAIN["hero"][0]; m = lab == lab[v0, u0]
    assert m[v0, u0]
    dt = nd.distance_transform_edt(m)
    G, ys, xs, idx = pix_graph(m, dt)
    out = {}
    for name, anchors in MAIN.items():
        ids = [int(np.argmin((xs - u) ** 2 + (ys - v) ** 2)) for u, v in anchors]
        path = []
        for a, b in zip(ids[:-1], ids[1:]):
            _, pred = dijkstra(G, indices=a, return_predecessors=True)
            seg = [b]
            while seg[-1] != a:
                assert pred[seg[-1]] >= 0, (name, a, b)
                seg.append(pred[seg[-1]])
            path += seg[::-1][1 if path else 0:]
        P = np.stack([xs[path], ys[path]], -1).astype(float)
        out[name] = (nd.uniform_filter1d(P, 5, axis=0, mode="nearest"), 2 * dt[ys[path], xs[path]])
    return out


def corridor():
    """Where the main limbs run against the dark cliff: a band around the hand anchors."""
    c = np.zeros((Y1, X1), bool)
    for anchors in MAIN.values():
        A = np.array(anchors, float)
        for a, b in zip(A[:-1], A[1:]):
            for t in np.linspace(0, 1, int(np.linalg.norm(b - a)) + 1):
                u, v = (a + (b - a) * t).astype(int)
                c[max(v - 10, 0):v + 11, max(u - 10, 0):u + 11] = True
    return c


def edges(sk):
    """Split a skeleton into polylines between junctions / ends (pixel coordinates)."""
    sk = sk.copy()
    deg = nd.convolve(sk.astype(int), np.ones((3, 3), int), mode="constant") - 1
    node = sk & (deg != 2)
    seen = np.zeros_like(sk)
    out = []
    H, W = sk.shape

    def nbrs(y, x):
        return [(y + dy, x + dx) for dy, dx in NB if 0 <= y + dy < H and 0 <= x + dx < W and sk[y + dy, x + dx]]
    starts = list(zip(*np.nonzero(node)))
    for y0, x0 in starts:
        for y, x in nbrs(y0, x0):
            if seen[y, x] and not node[y, x]:
                continue
            path = [(y0, x0), (y, x)]
            while not node[path[-1]]:
                seen[path[-1]] = True
                nx = [p for p in nbrs(*path[-1]) if p != path[-2] and (not seen[p] or node[p]) and p not in path]
                if not nx:
                    break
                path.append(nx[0])
            if len(path) >= 2:
                key = (min(path[0], path[-1]), max(path[0], path[-1]), len(path))
                out.append((key, path))
    uniq = {}
    for key, p in out:
        uniq.setdefault(key, p)
    loops = sk & ~seen & ~node                                      # closed loops without junctions
    lab, n = nd.label(loops, np.ones((3, 3)))
    for i in range(1, n + 1):
        yy, xx = np.nonzero(lab == i)
        uniq[("loop", i)] = list(zip(yy, xx))
    return [np.array([(x, y) for y, x in p], float) for p in uniq.values()]


def trace():
    lum = load()
    tc, tw = trunk_centre(lum)
    m = branch_mask(lum, (tc, tw))
    sk = thin(m)
    wmap = 2 * nd.distance_transform_edt(m)
    mains = main_paths(m, lum)
    B = [dict(name="trunk", kind="trunk", parent=-1, at=0, pts=tc[::-1][::4], w=tw[::-1][::4])]   # base first
    sp, sw = np.array(STUB, float)[:, :2], np.array(STUB, float)[:, 2]
    B.append(dict(name="stub", kind="main", parent=0, at=int(np.argmin(np.abs(B[0]["pts"][:, 1] - sp[0, 1]))), pts=sp, w=sw))
    # main limbs: hero from the trunk, the others from the hero / each other
    lab = np.full(m.shape, -1); labi = np.full(m.shape, -1)

    def stamp(bi):
        P = np.round(B[bi]["pts"]).astype(int); W = np.asarray(B[bi]["w"])
        for k, (u, v) in enumerate(P):
            r = int(max(1, W[k] // 2 + 1))
            y0, y1, x0, x1 = max(v - r, 0), min(v + r + 1, Y1), max(u - r, 0), min(u + r + 1, X1)
            sel = lab[y0:y1, x0:x1] < 0
            lab[y0:y1, x0:x1][sel] = bi; labi[y0:y1, x0:x1][sel] = k
    for bi in range(len(B)):
        stamp(bi)
    taken = np.zeros_like(sk)
    for name in ("hero", "curl"):
        P, w = mains[name]
        P = P[::2]; w = nd.median_filter(w, 7)[::2]
        if name == "hero":
            par, at = 0, int(np.argmin(np.abs(B[0]["pts"][:, 1] - P[0, 1])))
        else:
            u, v = P[0].astype(int)
            win = lab[v - 4:v + 5, u - 4:u + 5]; wi = labi[v - 4:v + 5, u - 4:u + 5]
            assert (win >= 0).any(), name
            k = np.argmax(win.ravel() >= 0); par, at = int(win.ravel()[k]), int(wi.ravel()[k])
        B.append(dict(name=name, kind="main", parent=par, at=at, pts=P, w=w))
        stamp(len(B) - 1)
        for (u, v), ww in zip(mains[name][0].astype(int), mains[name][1]):
            r = int(ww // 2 + 1)
            taken[max(v - r, 0):v + r + 1, max(u - r, 0):u + r + 1] = True
    for name, kind, P, w0, w1 in [(n, *q) for n, q in EYE.items()] + [(f"fan{i}", "twig", *q) for i, q in enumerate(FAN)]:
        P = np.array(P, float); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; q = np.linspace(0, L[-1], max(4, int(L[-1] / 2.5)))
        P = np.stack([nd.gaussian_filter1d(np.interp(q, L, P[:, c]), 1.0, mode="nearest") for c in (0, 1)], -1); w = np.linspace(w0, w1, len(q))
        if name in EYE:
            P = snap(lum, P, w)
        near = [(float(np.min(np.linalg.norm(np.asarray(b["pts"]) - P[0], axis=1) - np.asarray(b["w"]) / 2)), bi) for bi, b in enumerate(B) if bi > 1]
        assert min(near)[0] < 6, (name, "starts off the tree", P[0], min(near))
        bi = min(near)[1]; at = int(np.argmin(np.linalg.norm(np.asarray(B[bi]["pts"]) - P[0], axis=1)))
        B.append(dict(name=name, kind=kind, eye=True, parent=bi, at=at, pts=P, w=w))
        stamp(len(B) - 1)
        for (u, v), ww in zip(P.astype(int), w):
            r = int(max(1, ww // 2 + 1)); taken[max(v - r, 0):v + r + 1, max(u - r, 0):u + r + 1] = True
    # twigs: shortest-path tree over the skeleton from the trunk / main limbs; branches = leaf-to-tree walks, longest first
    G, ys, xs, idx = pix_graph(sk & ~taken | (sk & (lab >= 0)), np.ones_like(wmap))
    seed = np.nonzero(lab[ys, xs] >= 0)[0]
    dist, pred, src = dijkstra(G, indices=seed, min_only=True, return_predecessors=True, unweighted=True)
    has_child = np.zeros(len(ys), bool); ok = pred >= 0; has_child[pred[ok]] = True
    owner = -np.ones(len(ys), int); oat = -np.ones(len(ys), int)
    owner[seed] = lab[ys[seed], xs[seed]]; oat[seed] = labi[ys[seed], xs[seed]]
    sky = nd.gaussian_filter(nd.maximum_filter(lum[:Y1, :X1], 15), 4)
    leaves = np.nonzero(~has_child & np.isfinite(dist) & (owner < 0))[0]
    nleft = int((~np.isfinite(dist)).sum())
    for lf in leaves[np.argsort(-dist[leaves])]:
        walk = [lf]
        while owner[walk[-1]] < 0 and pred[walk[-1]] >= 0:
            walk.append(pred[walk[-1]])
        root = walk[-1]; walk = walk[:-1][::-1]
        if len(walk) < 5 or owner[root] < 0 or np.mean(sky[ys[walk], xs[walk]] > 190) > 0.5:      # twigs on the sky: fine()
            continue
        P = np.stack([xs[walk], ys[walk]], -1).astype(float)
        w = np.maximum(wmap[ys[walk], xs[walk]] - 1.0, 1.0)
        sub = np.r_[np.arange(0, len(P) - 1, 2), len(P) - 1]
        bi = len(B)
        B.append(dict(name=f"t{bi}", kind="twig", parent=int(owner[root]), at=int(oat[root]),
                      pts=nd.uniform_filter1d(P, 3, axis=0, mode="nearest")[sub], w=nd.median_filter(w, 3)[sub]))
        owner[walk] = bi; oat[walk] = np.searchsorted(sub, np.arange(len(walk))).clip(0, len(sub) - 1)
    for b in B:
        if b.get("eye"):
            b["w"] = np.clip(ink_width(lum, b["pts"], b["w"]), 0.8 * b["w"], 1.3 * b["w"])
        elif b["kind"] == "twig":
            b["w"] = np.minimum(ink_width(lum, b["pts"], b["w"]), np.interp(np.asarray(b["pts"])[:, 0], [30, 110, 160], [1.1, 1.5, 1.8]))   # dense tangles merge
        elif b["name"] in MAIN:
            b["w"] = np.maximum(np.asarray(b["w"]) - 1.0, 1.0)                # mask width -> branch width
    tree_widths(B)
    for b in B:
        if b["kind"] == "twig" and not b.get("eye"):
            n_ = len(b["pts"]); b["pts"], b["w"] = straighten(np.asarray(b["pts"], float), np.asarray(b["w"], float)); b["rs"] = (len(b["pts"]) - 1) / max(n_ - 1, 1)
    for b in B[1:]:                                                       # resampled parents: move the junction index along
        b["at"] = int(round(b["at"] * B[b["parent"]].get("rs", 1.0)))
    fine(B, lum)
    todo = [0] * nleft
    print(f"trace: {len(B)} branches, {sum(len(b['pts']) for b in B)} points, {len(todo)} skeleton pixels unreachable")
    js = dict(image="ref/Park_Lake_5145.jpg", size=[1280, 853], method=__doc__.split("Method")[1].split("JSON")[0].strip(),
              branches=[dict(name=b["name"], kind=b["kind"], parent=b["parent"], at=b["at"], pts=np.round(np.asarray(b["pts"], float), 2).tolist(),
                             w=np.round(np.asarray(b["w"], float), 2).tolist()) for b in B])
    json.dump(js, open(OUT, "w"))
    return js, m


def straighten(P, w, sig=2.0):
    """Skeleton walk (pixel stairs) -> smooth, nearly straight internodes; the first point stays on the parent."""
    L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; q = np.linspace(0, L[-1], max(3, int(L[-1] / 2.5)))
    S = np.stack([np.interp(q, L, P[:, c]) for c in (0, 1)], -1); d = S - np.linspace(S[0], S[-1], len(S))      # deviation from the chord: both ends keep their place
    return np.linspace(S[0], S[-1], len(S)) + nd.gaussian_filter1d(d, sig, axis=0, mode="nearest") * np.minimum(1, np.minimum(np.arange(len(S)), np.arange(len(S))[::-1]) / 2)[:, None], np.interp(q, L, w)


def fine(B, lum, t=0.06, share=0.75, bridge=4.0):
    """The last, sub-pixel twigs the mask misses: cheapest paths over the sky's thin dark lines (Hessian ridges), from the tree out to every unexplained
    ridge pixel, farthest first; kept where at least `share` of the path lies on a ridge."""
    g = lum[:Y1, :X1].astype(float); sky = nd.gaussian_filter(nd.maximum_filter(g, 15), 4)
    H = [nd.gaussian_filter(g / sky, 0.7, order=o) for o in ((2, 0), (0, 2), (1, 1))]
    ink = np.where(sky > 170, np.clip((H[0] + H[1]) / 2 + np.hypot((H[0] - H[1]) / 2, H[2]), 0, None), 0)
    own, at = np.full(g.shape, -1), np.zeros(g.shape, int); used = np.zeros(g.shape, bool)

    def mark(bi):
        P, w = np.asarray(B[bi]["pts"], float), np.asarray(B[bi]["w"], float)
        L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; q = np.arange(0, L[-1] + 0.5, 0.5); k_ = np.interp(q, L, np.arange(len(P))).round().astype(int)
        for u, v, r, k in zip(np.interp(q, L, P[:, 0]), np.interp(q, L, P[:, 1]), np.interp(q, L, w) / 2 + 1.0, k_):
            y, x = np.mgrid[max(int(v - r), 0):min(int(v + r) + 2, Y1), max(int(u - r), 0):min(int(u + r) + 2, X1)]; near = np.hypot(x - u, y - v) <= r; used[y[near], x[near]] = True
            y0, x0 = min(max(int(round(v)), 0), Y1 - 1), min(max(int(round(u)), 0), X1 - 1)
            if own[y0, x0] < 0:
                own[y0, x0], at[y0, x0] = bi, k
    n0 = len(B)
    for bi in range(n0):
        mark(bi)
    on = (ink > t) & (nd.minimum_filter(sky, 9) > 190) & (np.arange(Y1)[:, None] < skyline()[None] - 4); free0 = on & ~used
    from scipy.sparse import coo_matrix
    idx = np.arange(Y1 * X1).reshape(Y1, X1); cost = np.where(on, np.clip(0.10 / np.maximum(ink, 1e-6), 0.15, 1.5), bridge); a_, b_, c_ = [], [], []
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        A = idx[:Y1 - dy, max(0, -dx):X1 - max(0, dx)]; Bq = idx[dy:, max(0, dx):X1 + min(0, dx)]
        a_.append(A.ravel()); b_.append(Bq.ravel()); c_.append((cost.ravel()[A.ravel()] + cost.ravel()[Bq.ravel()]) / 2 * np.hypot(dx, dy))
    G = coo_matrix((np.concatenate(c_), (np.concatenate(a_), np.concatenate(b_))), (idx.size, idx.size)).tocsr()
    seed = np.nonzero(own.ravel() >= 0)[0]; dist, pred, _ = dijkstra(G, directed=False, indices=seed, min_only=True, return_predecessors=True)
    end = np.nonzero(free0.ravel())[0]
    for e in end[np.argsort(-dist[end])]:
        if used.ravel()[e]:
            continue
        walk = [e]
        while own.ravel()[walk[-1]] < 0:
            walk.append(pred[walk[-1]])
        walk = np.array(walk[::-1]); new = ~used.ravel()[walk]
        if new.sum() < 4 or on.ravel()[walk[1:]].mean() < share:
            continue
        P = np.stack([walk % X1, walk // X1], -1).astype(float); w = np.interp(ink.ravel()[walk], [t, 0.45], [0.6, 1.4]); P, w = straighten(P, nd.uniform_filter1d(w, 5), 1.0)
        B.append(dict(name=f"f{len(B)}", kind="twig", parent=int(own.ravel()[walk[0]]), at=int(at.ravel()[walk[0]]), pts=P, w=w)); mark(len(B) - 1)
    L = sum(np.linalg.norm(np.diff(b["pts"], axis=0), axis=1).sum() for b in B[n0:])
    print(f"fine twigs: {len(B) - n0}, {L:.0f} px; sky ridge pixels explained {(on & used).sum() / on.sum():.2f} (before {1 - free0.sum() / on.sum():.2f})")


def draw(js, path):
    from PIL import ImageDraw
    im = Image.open(C.REF).convert("RGB").crop((0, 0, X1, Y1)).resize((X1 * 2, Y1 * 2))
    im = im.resize((X1 * 3, Y1 * 3)); d = ImageDraw.Draw(im)
    col = dict(trunk=(255, 40, 40), main=(255, 200, 0), twig=(0, 255, 255))
    for b in js["branches"]:
        P = [(u * 3 + 1.5, v * 3 + 1.5) for u, v in b["pts"]]
        for p, q, w in zip(P[:-1], P[1:], b["w"]):
            d.line([p, q], fill=col[b["kind"]], width=max(1, round(3 * w)))
    im.save(path)


if __name__ == "__main__":
    js, m = trace()
    os.makedirs(C.OUT, exist_ok=True)
    draw(js, os.path.join(C.OUT, "tree_trace.png"))
