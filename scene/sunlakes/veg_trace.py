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
  * twig widths: sub-pixel, from the integrated darkness across the twig (ink_width).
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
    "hero": [(52, 218), (120, 205), (200, 218), (300, 266), (335, 274), (400, 272), (440, 292), (468, 305)],
    "fork_up": [(338, 270), (340, 215), (342, 190)],
    "fork_right": [(362, 268), (395, 245), (412, 212), (440, 200)],
    "curl": [(222, 226), (232, 195), (222, 180)],
}
TRUNK_W = ([0, 100, 170, 400, 515], [16, 24, 32, 59, 72])        # trunk width (px) by row, from the visible left edge
STUB = [(46, 307, 22), (58, 308, 21), (70, 309, 20), (85, 307, 19), (95, 303, 18), (104, 297, 17), (111, 291, 16)]   # (u, v, width) by eye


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
    """Sub-pixel branch width (px): the darkness integrated across the polyline, as a fraction of a fully dark (lum 25) branch in front of
    the local background. The mask width 2 x dt cannot go below 2 px; a 1-px JPEG twig is 0.4-1 px wide by this measure."""
    bg = nd.grey_closing(lum, size=(13, 13)); dark = np.clip((bg - lum) / np.maximum(bg - 25.0, 20.0), 0, 1)
    pts = np.asarray(pts, float); tan = np.gradient(pts, axis=0); tan /= np.maximum(np.linalg.norm(tan, axis=1, keepdims=True), 1e-9)
    nrm = np.stack([-tan[:, 1], tan[:, 0]], -1)
    out = []
    for p, n, ww in zip(pts, nrm, w):
        h = max(ww / 2 + 1.0, 1.75); o = np.arange(-h, h + 1e-6, 0.25)
        q = p[None] + o[:, None] * n[None]
        out.append(nd.map_coordinates(dark, [q[:, 1], q[:, 0]], order=1, mode="nearest").sum() * 0.25)
    out = nd.median_filter(np.array(out), min(7, len(out)), mode="nearest")
    dim = nd.map_coordinates(bg, [pts[:, 1], pts[:, 0]], order=1, mode="nearest") < 110      # on the dark cliff the contrast says little
    out[dim] = np.minimum(out[dim], 1.6)
    return np.minimum(out, 1.6 * np.median(out))                             # the first points can lie inside a thick parent limb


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
    for name in ("hero", "fork_up", "fork_right", "curl"):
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
    # twigs: shortest-path tree over the skeleton from the trunk / main limbs; branches = leaf-to-tree walks, longest first
    G, ys, xs, idx = pix_graph(sk & ~taken | (sk & (lab >= 0)), np.ones_like(wmap))
    seed = np.nonzero(lab[ys, xs] >= 0)[0]
    dist, pred, src = dijkstra(G, indices=seed, min_only=True, return_predecessors=True, unweighted=True)
    has_child = np.zeros(len(ys), bool); ok = pred >= 0; has_child[pred[ok]] = True
    owner = -np.ones(len(ys), int); oat = -np.ones(len(ys), int)
    owner[seed] = lab[ys[seed], xs[seed]]; oat[seed] = labi[ys[seed], xs[seed]]
    leaves = np.nonzero(~has_child & np.isfinite(dist) & (owner < 0))[0]
    nleft = int((~np.isfinite(dist)).sum())
    for lf in leaves[np.argsort(-dist[leaves])]:
        walk = [lf]
        while owner[walk[-1]] < 0 and pred[walk[-1]] >= 0:
            walk.append(pred[walk[-1]])
        root = walk[-1]; walk = walk[:-1][::-1]
        if len(walk) < 5 or owner[root] < 0:
            continue
        P = np.stack([xs[walk], ys[walk]], -1).astype(float)
        w = np.maximum(wmap[ys[walk], xs[walk]], 1.0)
        sub = np.r_[np.arange(0, len(P) - 1, 2), len(P) - 1]
        bi = len(B)
        B.append(dict(name=f"t{bi}", kind="twig", parent=int(owner[root]), at=int(oat[root]),
                      pts=nd.uniform_filter1d(P, 3, axis=0, mode="nearest")[sub], w=nd.median_filter(w, 3)[sub]))
        owner[walk] = bi; oat[walk] = np.searchsorted(sub, np.arange(len(walk))).clip(0, len(sub) - 1)
    for b in B:
        if b["kind"] == "twig":
            b["w"] = ink_width(lum, b["pts"], b["w"])
    todo = [0] * nleft
    print(f"trace: {len(B)} branches, {sum(len(b['pts']) for b in B)} points, {len(todo)} skeleton pixels unreachable")
    js = dict(image="ref/Park_Lake_5145.jpg", size=[1280, 853], method=__doc__.split("Method")[1].split("JSON")[0].strip(),
              branches=[dict(name=b["name"], kind=b["kind"], parent=b["parent"], at=b["at"], pts=np.round(np.asarray(b["pts"], float), 2).tolist(),
                             w=np.round(np.asarray(b["w"], float), 2).tolist()) for b in B])
    json.dump(js, open(OUT, "w"))
    return js, m


def draw(js, path):
    from PIL import ImageDraw
    im = Image.open(C.REF).convert("RGB").crop((0, 0, X1, Y1)).resize((X1 * 2, Y1 * 2))
    d = ImageDraw.Draw(im)
    col = dict(trunk=(255, 40, 40), main=(255, 200, 0), twig=(0, 255, 255))
    for b in js["branches"]:
        P = [(u * 2, v * 2) for u, v in b["pts"]]
        d.line(P, fill=col[b["kind"]], width=3 if b["kind"] != "twig" else 1)
    im.save(path)


if __name__ == "__main__":
    js, m = trace()
    os.makedirs(C.OUT, exist_ok=True)
    draw(js, os.path.join(C.OUT, "tree_trace.png"))
