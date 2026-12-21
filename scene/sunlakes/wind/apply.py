"""Apply a baked loop to geometry (numpy; no bpy).

Compact bake (out/wind/<name>.npz, what veg_reeds' node group uses):
    offset(stem, frame, sway) = (tip.x s^2 + tip2.x s^2 (1 - s),  tip.y s^2 + tip2.y s^2 (1 - s),  dz s^3),   s = sway
Full bake (data/cache/wind/<name>_full.npz): the rod itself.  deform() moves each vertex rigidly with the rod point at its sway:
    p' = c_t(s) + Rot(tangent_rest(s) -> tangent_t(s)) (p - c_rest(s))
so leaves and plumes turn with the stem instead of shearing.
"""
import numpy as np


def offset_compact(tip, tip2, dz, sway):
    """tip, tip2 (..., 2), dz (...,), sway (...,) -> offset (..., 3)."""
    s2 = sway * sway
    xy = tip * s2[..., None] + tip2 * (s2 * (1 - sway))[..., None]
    return np.concatenate([xy, (dz * s2 * sway)[..., None]], -1)


def rod_at(q, seg_len, sgn, sway):
    """One stem.  q (N, 2), sway (V,) -> centreline point relative to the pivot (V, 3) and unit tangent (V, 3)."""
    N = len(q)
    d = np.concatenate([q, sgn * np.sqrt(1 - (q * q).sum(-1, keepdims=True))], -1).astype(np.float64)
    node = np.concatenate([np.zeros((1, 3)), np.cumsum(seg_len * d, 0)])
    x = np.clip(sway, 0, 1) * N
    i = np.minimum(x.astype(int), N - 1); f = (x - i)[:, None]
    dm = np.concatenate([d[:1], 0.5 * (d[1:] + d[:-1]), d[-1:]])            # tangent at the nodes: mean of the two segments
    tan = dm[i] * (1 - f) + dm[i + 1] * f
    return node[i] + f * (node[i + 1] - node[i]), tan / np.linalg.norm(tan, axis=-1, keepdims=True)


def deform(P, sway, q_rest, q_t, seg_len, sgn):
    """P (V, 3): rest vertex positions relative to the pivot (after the instance transform).  Returns the deformed positions."""
    c0, t0 = rod_at(q_rest, seg_len, sgn, sway); c1, t1 = rod_at(q_t, seg_len, sgn, sway)
    r = P - c0
    ax = np.cross(t0, t1); c = (t0 * t1).sum(-1, keepdims=True)              # Rodrigues, minimal rotation t0 -> t1
    return c1 + r * c + np.cross(ax, r) + ax * (ax * r).sum(-1, keepdims=True) / (1 + c)


def write_pc2(path, frames):
    """frames (F, V, 3) float32 -> a .pc2 point cache that Blender's Mesh Cache modifier plays back without any Python at render time."""
    import struct
    frames = np.asarray(frames, "<f4")
    with open(path, "wb") as f:
        f.write(struct.pack("<12siiffi", b"POINTCACHE2\0", 1, frames.shape[1], 0.0, 1.0, frames.shape[0])); f.write(frames.tobytes())
