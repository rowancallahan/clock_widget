"""Mesh utilities: UV rasterisation to position/normal maps, brute-force numpy raycast, UV padding, per-vertex fallback.

Raycast = Moller-Trumbore (Moller & Trumbore 1997, "Fast, minimum storage ray-triangle intersection", public algorithm),
re-implemented in numpy; no code copied.
"""
import numpy as np
from scipy import ndimage as ndi


class Mesh:
    def __init__(self, v, f, uv=None):
        self.v, self.f = np.asarray(v, np.float64), np.asarray(f, np.int64)
        self.uv = None if uv is None else np.asarray(uv, np.float64)
        assert self.v.ndim == 2 and self.v.shape[1] == 3 and self.f.shape[1] == 3 and self.f.max() < len(self.v)
        assert self.uv is None or (len(self.uv) == len(self.v) and self.uv.min() >= -1e-6 and self.uv.max() <= 1 + 1e-6), "UVs must lie in 0..1"
        self.tris = self.v[self.f]
        self.uv_m = None
        n = np.cross(self.tris[:, 1] - self.tris[:, 0], self.tris[:, 2] - self.tris[:, 0])
        self.area = 0.5 * np.linalg.norm(n, axis=1)
        self.fn = n / np.maximum(2 * self.area, 1e-20)[:, None]
        vn = np.zeros_like(self.v)
        for k in range(3):
            np.add.at(vn, self.f[:, k], n)
        self.vn = vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-20)
        if self.uv is not None:
            t = self.uv[self.f]
            ua = 0.5 * np.abs((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1])).sum()
            self.uv_m = float(np.sqrt(self.area.sum() / ua))

    @staticmethod
    def load(path):
        d = np.load(path)
        return Mesh(d["v"], d["f"], d["uv"] if "uv" in d else None)

    def save(self, path):
        np.savez_compressed(path, v=self.v, f=self.f, **({} if self.uv is None else dict(uv=self.uv)))


def box_mesh(size):
    """Axis-aligned box centred at origin, split per-face verts, 3x2 face atlas with UNIFORM texel density (square texels).
    `mesh.uv_m` = metres per UV unit."""
    h = np.array(size, float) / 2
    faces = [((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, 1), (0, 1, 0)), ((0, 1, 0), (0, 0, 1), (1, 0, 0)),
             ((0, -1, 0), (1, 0, 0), (0, 0, 1)), ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (0, 1, 0), (1, 0, 0))]
    ext = [(2 * abs(np.dot(a, h)), 2 * abs(np.dot(b, h))) for _, a, b in faces]
    colw = [max(ext[c][0], ext[c + 3][0]) for c in range(3)]; rowh = [max(e[1] for e in ext[:3]), max(e[1] for e in ext[3:])]
    gap = 0.02 * max(size)
    s = 1.0 / max(sum(colw) + 4 * gap, sum(rowh) + 3 * gap)
    V, F, UV = [], [], []
    for i, (n, a, b) in enumerate(faces):
        n, a, b = map(np.array, (n, a, b))
        cu, cv = i % 3, i // 3
        u0 = gap + sum(colw[:cu]) + cu * gap; v0 = gap + sum(rowh[:cv]) + cv * gap
        for sa, sb in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            V.append(n * h + sa * a * h + sb * b * h)
            UV.append(((u0 + (sa + 1) / 2 * ext[i][0]) * s, (v0 + (sb + 1) / 2 * ext[i][1]) * s))
        k = 4 * i
        F += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
    m = Mesh(V, F, UV)
    flip = np.einsum("ij,ij->i", m.fn, m.tris.mean(1)) < 0
    f = m.f.copy(); f[flip] = f[flip][:, ::-1]
    out = Mesh(m.v, f, m.uv); out.uv_m = 1.0 / s
    return out


def rasterize(mesh, res):
    """UV-space position (res,res,3), normal, mask. Row 0 = V=1 (top), i.e. image convention flipped like Blender images."""
    assert mesh.uv is not None
    pos = np.zeros((res, res, 3)); nrm = np.zeros((res, res, 3)); mask = np.zeros((res, res), bool)
    uvp = mesh.uv * res
    for t, (a, b, c) in enumerate(mesh.f):
        p = uvp[[a, b, c]]
        x0, x1 = int(np.floor(p[:, 0].min())), int(np.ceil(p[:, 0].max()))
        y0, y1 = int(np.floor(p[:, 1].min())), int(np.ceil(p[:, 1].max()))
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, res - 1), min(y1, res - 1)
        if x1 < x0 or y1 < y0:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        d = (p[1, 1] - p[2, 1]) * (p[0, 0] - p[2, 0]) + (p[2, 0] - p[1, 0]) * (p[0, 1] - p[2, 1])
        if abs(d) < 1e-12:
            continue
        l0 = ((p[1, 1] - p[2, 1]) * (gx - p[2, 0]) + (p[2, 0] - p[1, 0]) * (gy - p[2, 1])) / d
        l1 = ((p[2, 1] - p[0, 1]) * (gx - p[2, 0]) + (p[0, 0] - p[2, 0]) * (gy - p[2, 1])) / d
        l2 = 1 - l0 - l1
        ins = (l0 >= -1e-9) & (l1 >= -1e-9) & (l2 >= -1e-9)
        ys, xs = np.nonzero(ins)
        L = np.stack([l0[ins], l1[ins], l2[ins]], 1)
        rr, cc = res - 1 - (ys + y0), xs + x0
        pos[rr, cc] = L @ mesh.v[[a, b, c]]
        n = L @ mesh.vn[[a, b, c]]
        nrm[rr, cc] = n / np.linalg.norm(n, axis=1, keepdims=True)
        mask[rr, cc] = True
    assert mask.any(), "UV raster empty"
    return pos, nrm, mask


def pad(arr, mask):
    """Fill texels outside the UV islands with the nearest island texel (seam bleed; mip-safe)."""
    idx = ndi.distance_transform_edt(~mask, return_distances=False, return_indices=True)
    return arr[idx[0], idx[1]]


def raycast_hit(origins, dirs, tmax, tris, chunk=2_000_000):
    """bool[n]: does segment origin + t*dir, 1e-5 < t < tmax hit any triangle? tris (m,3,3). Brute force, chunked."""
    n, m = len(origins), len(tris)
    hit = np.zeros(n, bool)
    v0, e1, e2 = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    step = max(1, chunk // m)
    tmax = np.broadcast_to(tmax, (n,))
    for s in range(0, n, step):
        o, d, tm = origins[s:s + step][:, None], dirs[s:s + step][:, None], tmax[s:s + step][:, None]
        p = np.cross(d, e2[None])
        det = np.einsum("nmk,nmk->nm", p, np.broadcast_to(e1[None], p.shape))
        ok = np.abs(det) > 1e-12
        inv = 1.0 / np.where(ok, det, 1)
        tv = o - v0[None]
        u = np.einsum("nmk,nmk->nm", tv, p) * inv
        q = np.cross(tv, e1[None])
        v = np.einsum("nmk,nmk->nm", d, q) * inv
        t = np.einsum("nmk,nmk->nm", np.broadcast_to(e2[None], q.shape), q) * inv
        hit[s:s + step] = (ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-5) & (t < tm)).any(1)
    return hit


def cosine_dirs(normals, r, n_rays):
    """(n, n_rays, 3) cosine-weighted hemisphere directions around each normal (deterministic via r)."""
    n = len(normals)
    u1, u2 = r.random((n, n_rays)), r.random((n, n_rays))
    rad, phi = np.sqrt(u1), 2 * np.pi * u2
    loc = np.stack([rad * np.cos(phi), rad * np.sin(phi), np.sqrt(1 - u1)], -1)
    a = np.where(np.abs(normals[:, 2:3]) < 0.9, [[0, 0, 1.0]], [[1.0, 0, 0]])
    t = np.cross(a, normals); t /= np.linalg.norm(t, axis=1, keepdims=True)
    b = np.cross(normals, t)
    return loc[..., 0:1] * t[:, None] + loc[..., 1:2] * b[:, None] + loc[..., 2:3] * normals[:, None]


def field_grid(mesh, res_field):
    """Rasterise once at low res -> (pos, nrm, mask) flattened to the valid texels for fast field evaluation."""
    pos, nrm, mask = rasterize(mesh, res_field)
    return pos[mask], nrm[mask], mask


def upsample_field(vals, mask, res, fill=0.0):
    """Scatter per-valid-texel values back to (res_f,res_f), pad into islands, bilinear-upsample to res."""
    img = np.full(mask.shape, fill, np.float32)
    img[mask] = vals
    img = pad(img, mask)
    return ndi.zoom(img, res / mask.shape[0], order=1, mode="nearest", grid_mode=True)


def island_edge_distance_m(mask, pos):
    """Per-valid-texel distance (metres) to the nearest island border, from texel count x local world texel size."""
    d = ndi.distance_transform_edt(mask)
    gx = np.linalg.norm(np.diff(pos, axis=1, prepend=pos[:, :1]), axis=2)
    gy = np.linalg.norm(np.diff(pos, axis=0, prepend=pos[:1]), axis=2)
    texel = np.where(mask, 0.5 * (gx + gy), 0)
    ref = np.median(texel[mask & (texel > 0)])
    return d * np.clip(texel, 0.2 * ref, 5 * ref)


def uv_of_point(mesh, p, res=512):
    """UV (u, v) of the surface texel nearest to world point p (raster lookup; accurate to 1/res)."""
    pos, _, mask = rasterize(mesh, res)
    d = np.where(mask, np.linalg.norm(pos - np.asarray(p), axis=2), np.inf)
    r, c = np.unravel_index(np.argmin(d), d.shape)
    return (c + 0.5) / res, (res - r - 0.5) / res
