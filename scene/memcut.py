"""Render-memory cuts with no visible change at the approved pose (final 2880x1864): geometry the camera cannot see through the
window is thinned, never removed (it still casts shadows and bounces light).

cone(S, margin_px): f(P world Nx3) -> bool, True where P is seen through Win_Glass / Win2_Glass (convex hulls of the panes as
  projected by the scene camera, grown by margin_px at the final resolution) and lies beyond the glass.
thin_polar(o, keep): o is a polar grid (o["polar"] = [ny, nx, x0], rows = radius, cols = bearing, written by exterior/hills.py).
  Row i keeps the columns where keep(i) is True (first/last always); neighbouring rows are zipped with triangles, so no vertex is
  moved or invented and there are no T-junctions. Point attributes and the per-vertex custom normals carry over exactly.
"""
import bpy, numpy as np
from mathutils import Vector

GLASS = ("Win_Glass", "Win2_Glass")
W_FINAL = 2880


def _proj(S, P):
    """World Nx3 -> (u, v) in final-resolution pixels (top-left origin), depth along the view (>0 in front)."""
    cam = S.camera; M = np.array(cam.matrix_world.inverted())
    pc = P @ M[:3, :3].T + M[:3, 3]
    fr = [np.array(c) for c in cam.data.view_frame(scene=S)]   # frame corners at z = -d in camera space
    d = -fr[0][2]; xs, ys = [c[0] for c in fr], [c[1] for c in fr]
    z = -pc[:, 2]; zs = np.where(z > 1e-6, z, 1e-6)
    W = W_FINAL; H = W * S.render.resolution_y / S.render.resolution_x
    u = (pc[:, 0] * d / zs - min(xs)) / (max(xs) - min(xs)) * W
    v = (1 - (pc[:, 1] * d / zs - min(ys)) / (max(ys) - min(ys))) * H
    return u, v, z


def _hull(p):
    p = sorted(map(tuple, p)); cr = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for q in p:
        while len(lo) > 1 and cr(lo[-2], lo[-1], q) <= 0: lo.pop()
        lo.append(q)
    for q in reversed(p):
        while len(up) > 1 and cr(up[-2], up[-1], q) <= 0: up.pop()
        up.append(q)
    return np.array(lo[:-1] + up[:-1])   # counter-clockwise in (u, v)


def cone(S, margin_px):
    hulls, depth = [], []
    for n in GLASS:
        g = S.objects[n]; C = np.array([g.matrix_world @ Vector(c) for c in g.bound_box])
        u, v, z = _proj(S, C); assert (z > 0).all(), n
        hulls.append(_hull(np.stack([u, v], -1))); depth.append(z.max())

    def f(P):
        u, v, z = _proj(S, P); out = np.zeros(len(P), bool)
        for h, dz in zip(hulls, depth):
            ok = z > dz
            for a, b in zip(h, np.roll(h, -1, 0)):   # inside every edge of the grown convex hull
                e = b - a; nrm = np.hypot(*e)
                ok &= ((e[0] * (v - a[1]) - e[1] * (u - a[0])) / nrm) >= -margin_px
            out |= ok
        return out
    return f


def _zip(A, B, ia, ib):
    """Triangles between row a (sorted kept columns A, vertex ids ia) and row b (B, ib); A and B share first/last column."""
    ea, eb = A[1:], B[1:]
    cols = np.concatenate([ea, eb]); isA = np.concatenate([np.ones(len(ea), bool), np.zeros(len(eb), bool)])
    o = np.lexsort((~isA, cols)); isA = isA[o]                    # by column, row a first on ties
    na = np.cumsum(isA); nb = np.cumsum(~isA)                     # events consumed so far (inclusive)
    t = np.empty((len(o), 3), np.int64)
    a_ = isA; b_ = ~isA
    t[a_] = np.stack([ia[na[a_] - 1], ia[na[a_]], ib[nb[a_]]], -1)          # (a_k, a_k+1, b_cur)
    t[b_] = np.stack([ia[na[b_]], ib[nb[b_]], ib[nb[b_] - 1]], -1)          # (a_cur, b_k+1, b_k)
    return t


def thin_polar(o, keep):
    me = o.data; ny, nx = int(o["polar"][0]), int(o["polar"][1]); nv = ny * nx
    assert len(me.vertices) == nv and len(me.polygons) == (ny - 1) * (nx - 1), (len(me.vertices), ny, nx)
    assert len(me.materials) == 1, "one material: the rebuilt mesh has no material_index"
    co = np.empty(nv * 3, np.float32); me.vertices.foreach_get("co", co)
    nrm = np.empty(len(me.loops) * 3, np.float32); me.corner_normals.foreach_get("vector", nrm)
    cv = np.empty(len(me.loops), np.int32); me.loops.foreach_get("vertex_index", cv)
    vn = np.zeros((nv, 3), np.float32); vn[cv] = nrm.reshape(-1, 3)       # set from vertices in hills.py: every corner of a vertex agrees
    pts = {}
    for a in me.attributes:
        if a.domain == "POINT" and not a.name.startswith(".") and a.name != "position":
            k = "color" if a.data_type in ("FLOAT_COLOR", "BYTE_COLOR") else ("vector" if a.data_type == "FLOAT_VECTOR" else "value")
            w = {"color": 4, "vector": 3, "value": 1}[k]; arr = np.empty(nv * w, np.float32); a.data.foreach_get(k, arr)
            pts[a.name] = (a.data_type, k, arr.reshape(nv, w))
    K = []
    for i in range(ny):
        m = keep(i).copy(); m[0] = m[-1] = True; K.append(np.flatnonzero(m))
    used = np.zeros(nv, bool)
    for i, k in enumerate(K): used[i * nx + k] = True
    new_id = np.full(nv, -1, np.int64); new_id[used] = np.arange(used.sum())
    tris = np.concatenate([_zip(K[i], K[i + 1], new_id[i * nx + K[i]], new_id[(i + 1) * nx + K[i + 1]]) for i in range(ny - 1)])
    assert (tris >= 0).all()
    nm = bpy.data.meshes.new(me.name + "_thin"); n2 = int(used.sum())
    nm.vertices.add(n2); nm.vertices.foreach_set("co", co.reshape(nv, 3)[used].ravel())
    nm.loops.add(len(tris) * 3); nm.polygons.add(len(tris))
    nm.loops.foreach_set("vertex_index", tris.ravel().astype(np.int32))
    nm.polygons.foreach_set("loop_start", (np.arange(len(tris)) * 3).astype(np.int32))
    nm.polygons.foreach_set("loop_total", np.full(len(tris), 3, np.int32))
    nm.polygons.foreach_set("use_smooth", np.ones(len(tris), bool))
    nm.update(calc_edges=True)
    nm.normals_split_custom_set_from_vertices(vn[used].tolist())
    for n, (dt, k, arr) in pts.items():
        a = nm.color_attributes.new(n, dt, "POINT") if k == "color" else nm.attributes.new(n, dt, "POINT")
        a.data.foreach_set(k, arr[used].ravel())
    for mt in me.materials: nm.materials.append(mt)
    old = me.name; o.data = nm; bpy.data.meshes.remove(me); nm.name = old
    print(f"thin_polar {o.name}: {nv / 1e6:.2f} -> {n2 / 1e6:.2f} M verts, {(ny - 1) * (nx - 1) * 2 / 1e6:.2f} -> {len(tris) / 1e6:.2f} M tris", flush=True)
    return n2, len(tris)


def hills(S, margin_px=60, lattice_deg=0.5):
    """Thin "Hills": inside the window cone (+margin_px) every column stays; elsewhere only the first column of each lattice_deg bearing bin."""
    o = S.objects["Hills"]; ny, nx = int(o["polar"][0]), int(o["polar"][1])
    co = np.empty(ny * nx * 3, np.float32); o.data.vertices.foreach_get("co", co); co = co.reshape(ny, nx, 3)
    d = co[-1] - co[0]; th = np.degrees(np.arctan2(d[:, 1], -d[:, 0]))       # bearing per column (X = x0 - r cos, Y = r sin)
    assert (np.diff(th) > 0).all(), "columns are not sorted by bearing"
    b = np.floor(th / lattice_deg); lat = np.concatenate([[True], b[1:] != b[:-1]])
    Mw = np.array(o.matrix_world); Pw = co.reshape(-1, 3) @ Mw[:3, :3].T + Mw[:3, 3]
    inc = cone(S, margin_px)(Pw).reshape(ny, nx)
    inc[:, 1:] |= inc[:, :-1]; inc[:, :-1] |= inc[:, 1:]                       # one column of slack each side
    print(f"hills cone: {inc.mean():.1%} of the vertices in view, lattice {lat.mean():.1%} of the columns", flush=True)
    return thin_polar(o, lambda i: inc[i] | lat)


def _reach_offsets(reach=(4.0, 10.0, 25.0), elev=(6.0, 25.0, 60.0), naz=8):
    """Offsets q -> p = q - t*sun over every sun direction above elev[0]: a caster q at most reach[-1] m from a point it shadows."""
    out = [np.zeros(3)]
    for e in np.radians(elev):
        for a in np.arange(naz) * 2 * np.pi / naz:
            s = np.array([np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)])
            out += [-t * s for t in reach]
    return out


def cull(S, names, margin_px=120, min_faces=50000):
    """Delete faces of the named exterior meshes (single user, no modifiers) whose vertices are all outside the window cone and
    cannot shadow anything inside it (_reach_offsets). Returns {name: (faces before, after)}."""
    import bmesh
    f = cone(S, margin_px); offs = _reach_offsets(); res = {}
    for n in names:
        o = S.objects[n]; me = o.data
        assert o.type == "MESH" and o.get("exterior") and me.users == 1 and not o.modifiers, n
        if len(me.polygons) < min_faces: continue
        co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co)
        M = np.array(o.matrix_world); P = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
        keep = np.zeros(len(P), bool)
        for d in offs:
            keep |= f(P + d)
        bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
        kv = keep
        dead = [fa for fa in bm.faces if not any(kv[v.index] for v in fa.verts)]
        n0 = len(bm.faces); bmesh.ops.delete(bm, geom=dead, context="FACES"); n1 = len(bm.faces)
        bm.to_mesh(me); bm.free(); me.update()
        res[n] = (n0, n1); print(f"cull {n}: {n0 / 1e6:.2f} -> {n1 / 1e6:.2f} M faces", flush=True)
    return res


CULL = ("VineRows_", "Alps_Real", "CedarHero", "Settle_Ridge")   # big single meshes; grounds (HillsNear, Meadow*) stay whole


def apply(S):
    """build.py, final exterior, after build_camera: the render-memory pass (CPU dry run: final plate peak 15+ GB -> 10.0 GB RSS)."""
    bpy.context.view_layer.update()   # matrix_world of the new camera / glass is stale until the depsgraph runs
    if "Hills" in S.objects:
        n0 = len(S.objects["Hills"].data.polygons); hills(S)
        assert len(S.objects["Hills"].data.polygons) < n0, "Hills thinning kept more than half of the triangles"
    cull(S, [o.name for o in S.objects if o.type == "MESH" and not o.hide_render and o.get("exterior") and o.name.startswith(CULL)
             and o.data.users == 1 and not o.modifiers])
    S["memcut_cam"] = _cam_key(S)


def _cam_key(S):
    c = S.camera; return [round(x, 5) for x in [*sum(map(list, c.matrix_world), []), c.data.lens, c.data.shift_x, c.data.shift_y]]


def check(S):
    """Renderers: geometry was thinned for this camera; a re-posed camera would see the holes."""
    if "memcut_cam" in S:
        assert list(S["memcut_cam"]) == _cam_key(S), "camera moved after memcut (build.py): rebuild the scene for the new pose"
