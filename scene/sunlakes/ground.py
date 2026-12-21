"""Off-lawn ground around the photo camera: dry shrub-steppe (bunchgrass, cheatgrass, sagebrush, bare silty soil, basalt cobbles) behind
and around the irrigated resort lawn, a blended lawn edge, and a silty / gravel shore bank.

    import ground; ground.apply(S, terrain_obj, cam, zf, season)      (build.py, after the terrain, before sky_tod)

Owned by the assembly agent. Works on build.py's radial LOD "Terrain" mesh (world frame of terrain.py; z = 0 the lake surface):
1. Per-vertex attributes (numpy, from the vertex positions; z is the DEM height):
     g_irr    irrigated resort lawn: land 0.3-9 m above the lake within R_LAWN of the camera (soft 20 m edge), so the veg lawn patch
              (veg_common VegLawnGround, 46 x 38 m) continues as lawn and blends into the steppe instead of ending at a seam;
     g_shore  wet silty / gravel bank: 0-0.8 m above the lake;
     g_steppe dry steppe = land, not lawn, not bank;  g_near = 1 inside R_NEAR, fading to 0 at R_FAR (where 3D scatter stops).
2. Material "GroundSteppe" (texture for the far ground, and the soil under the near scatter): silty soil / straw / grey-green sage
   patches at several scales, lawn green by g_irr, damp dark silt and pale gravel by g_shore, bump.
3. Real geometry near the camera (Geometry Nodes "GroundScatter" on the Terrain, instances, no cards): bunchgrass tufts (blade fans),
   cheatgrass (fine low tufts), sagebrush (lumpy multi-stem shrubs), basalt cobbles, density x g_steppe x g_near; nothing on the lawn,
   the bank or in the water. Prototypes live in the hidden collection "GroundProtos".
Not done: roads / paths (the lidar was not analysed for them) and the reed-area bank, which is veg's VegLawnGround (the terrain is cut out
under it).
"""
import math
import numpy as np
import bpy

R_LAWN, R_NEAR, R_FAR = 45.0, 110.0, 150.0
SEASON_COL = {   # straw, sage, soil, lawn: linear albedo (dry silt / straw ~0.15-0.30, sage canopy ~0.12; sRGB ~110-150)
    "photo": ((0.30, 0.24, 0.14), (0.13, 0.14, 0.10), (0.20, 0.16, 0.115), (0.10, 0.17, 0.03)),
    "july": ((0.34, 0.27, 0.15), (0.14, 0.15, 0.10), (0.22, 0.18, 0.125), (0.08, 0.16, 0.025)),
}
DENS = {"bunch": 1.2, "cheat": 3.0, "sage": 0.07, "cobble": 0.35}   # per m2 at full steppe weight


def _ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def attributes(me, cam):
    V = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", V); V = V.reshape(-1, 3)
    r = np.hypot(V[:, 0] - cam.x, V[:, 1] - cam.y); z = V[:, 2]
    land = _ss(0.0, 0.3, z)
    shore = land * (1 - _ss(0.5, 0.9, z))
    irr = (1 - _ss(R_LAWN - 20, R_LAWN, r)) * _ss(0.3, 0.8, z) * (1 - _ss(8.0, 10.0, z))
    steppe = np.clip(land - irr - shore, 0, 1)
    near = 1 - _ss(R_NEAR, R_FAR, r)
    for k, a in (("g_irr", irr), ("g_shore", shore), ("g_steppe", steppe), ("g_near", near)):
        at = me.attributes.get(k) or me.attributes.new(k, "FLOAT", "POINT"); at.data.foreach_set("value", a.astype(np.float32))
    print(f"ground: {len(V)} verts; steppe {np.mean(steppe[r < R_FAR] > 0.5):.2f}, lawn {np.mean(irr[r < R_FAR] > 0.5):.2f} of the near ring", flush=True)


def material(season):
    straw, sage, soil, lawn = SEASON_COL[season]
    m = bpy.data.materials.new("GroundSteppe"); nt = m.node_tree; N = nt.nodes; Lk = nt.links
    b = N["Principled BSDF"]; b.inputs["Roughness"].default_value = 0.95
    att = lambda n: (lambda a: (setattr(a, "attribute_name", n), a)[1])(N.new("ShaderNodeAttribute"))
    tc = N.new("ShaderNodeTexCoord")
    def noise(scale, det=6):
        t = N.new("ShaderNodeTexNoise"); t.inputs["Scale"].default_value = scale; t.inputs["Detail"].default_value = det
        Lk.new(tc.outputs["Object"], t.inputs["Vector"]); return t.outputs["Fac"]
    def mix(fac, a, bcol):
        x = N.new("ShaderNodeMix"); x.data_type = "RGBA"; Lk.new(fac, x.inputs[0])
        for i, c in ((6, a), (7, bcol)):
            if isinstance(c, tuple): x.inputs[i].default_value = (*c, 1)
            else: Lk.new(c, x.inputs[i])
        return x.outputs[2]
    def ramp(fac, lo, hi):
        r = N.new("ShaderNodeMapRange"); r.inputs["From Min"].default_value = lo; r.inputs["From Max"].default_value = hi
        Lk.new(fac, r.inputs["Value"]); return r.outputs["Result"]
    c = mix(ramp(noise(0.08), 0.42, 0.62), soil, straw)                 # soil / straw patches (10 m)
    c = mix(ramp(noise(0.9), 0.55, 0.70), c, sage)                       # sage-grey blotches (1 m)
    c = mix(ramp(noise(9.0, 3), 0.3, 0.8), c, tuple(v * 0.8 for v in soil))   # grain
    c = mix(att("g_shore").outputs["Fac"], c, mix(ramp(noise(2.0), 0.4, 0.6), (0.09, 0.08, 0.07), (0.26, 0.24, 0.21)))
    c = mix(att("g_irr").outputs["Fac"], c, mix(ramp(noise(0.3), 0.3, 0.7), lawn, tuple(v * 1.25 for v in lawn)))
    Lk.new(c, b.inputs["Base Color"])
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.4; Lk.new(noise(6.0, 4), bump.inputs["Height"])
    Lk.new(bump.outputs[0], b.inputs["Normal"])
    return m


def _mesh(name, V, F, mat, coll):
    me = bpy.data.meshes.new(name); me.from_pydata(V, [], F); me.update(calc_edges=True); me.materials.append(mat)
    o = bpy.data.objects.new(name, me); (coll or bpy.context.scene.collection).objects.link(o); return o


def _pmat(name, rgb, rough=0.8, sss=0.0):
    m = bpy.data.materials.new(name); b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1); b.inputs["Roughness"].default_value = rough
    if sss:
        b.inputs["Transmission Weight"].default_value = sss
    return m


def tuft(name, n, h, w, spread, mat, coll, rng):
    """Fan of n tapered, curved blades (3 quads + tip each), h tall."""
    V, F = [], []
    for i in range(n):
        a = rng.uniform(0, 2 * math.pi); lean = rng.uniform(0.1, spread); hh = h * rng.uniform(0.6, 1.1)
        ca, sa = math.cos(a), math.sin(a); px, py = -sa * w / 2, ca * w / 2
        k = len(V)
        for j, t in enumerate((0.0, 0.35, 0.7)):
            d = lean * hh * t * t; x, y, z = ca * d, sa * d, hh * t; s = 1 - t * 0.7
            V += [(x - px * s, y - py * s, z), (x + px * s, y + py * s, z)]
        d = lean * hh; V.append((ca * d, sa * d, hh))
        F += [(k, k + 1, k + 3, k + 2), (k + 2, k + 3, k + 5, k + 4), (k + 4, k + 5, k + 6)]
    return _mesh(name, V, F, mat, coll)


def lump(name, r, hz, n_sub, mat, coll, rng, rough=0.25):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=n_sub, radius=1.0)
    o = bpy.context.object; o.name = name
    for c in o.users_collection: c.objects.unlink(o)
    coll.objects.link(o)
    me = o.data; V = np.array([v.co[:] for v in me.vertices])
    V *= (1 + rough * rng.uniform(-1, 1, (len(V), 1))); V[:, :2] *= r; V[:, 2] = V[:, 2] * hz
    me.vertices.foreach_set("co", V.astype(np.float32).ravel()); me.materials.append(mat); me.update()
    return o


def protos(season):
    coll = bpy.data.collections.new("GroundProtos"); bpy.context.scene.collection.children.link(coll); coll.hide_render = True
    coll.hide_viewport = True
    rng = np.random.default_rng(7)
    straw, sage, soil, _ = SEASON_COL[season]
    m_bunch = _pmat("GroundBunchgrass", tuple(v * 0.9 for v in straw), 0.7, 0.15)
    m_cheat = _pmat("GroundCheatgrass", (0.33, 0.22, 0.14) if season == "photo" else (0.36, 0.28, 0.16), 0.7, 0.15)
    m_sage = _pmat("GroundSage", sage, 0.9); m_cob = _pmat("GroundBasalt", (0.045, 0.042, 0.04), 0.6)
    sub = {}
    for kind, mk in (("bunch", lambda i: tuft(f"GP_bunch{i}", 40, 0.45, 0.012, 0.5, m_bunch, None, rng)),
                     ("cheat", lambda i: tuft(f"GP_cheat{i}", 14, 0.18, 0.006, 0.8, m_cheat, None, rng)),
                     ("sage", lambda i: _sage(f"GP_sage{i}", m_sage, m_bunch, rng)),
                     ("cobble", lambda i: lump(f"GP_cobble{i}", rng.uniform(0.08, 0.2), rng.uniform(0.05, 0.12), 2, m_cob, coll, rng))):
        c = bpy.data.collections.new("GP_" + kind); coll.children.link(c)
        for i in range(4):
            o = mk(i)
            for uc in list(o.users_collection): uc.objects.unlink(o)
            c.objects.link(o)
        sub[kind] = c
    return sub


def _sage(name, m_leaf, m_wood, rng):
    """Big sagebrush: 3-5 lumpy grey-green crowns on short woody stems, 0.6-1.1 m."""
    coll = bpy.context.scene.collection
    parts = []
    hgt = rng.uniform(0.6, 1.1)
    for k in range(rng.integers(3, 6)):
        o = lump(name + f"_c{k}", rng.uniform(0.2, 0.35), rng.uniform(0.15, 0.25), 2, m_leaf, coll, rng, 0.35)
        o.location = (rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), hgt * rng.uniform(0.55, 0.85)); parts.append(o)
        bpy.ops.mesh.primitive_cylinder_add(vertices=5, radius=0.025, depth=o.location.z, location=(o.location.x * 0.5, o.location.y * 0.5, o.location.z / 2))
        s = bpy.context.object; s.data.materials.append(m_wood); parts.append(s)
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    with bpy.context.temp_override(active_object=parts[0], selected_editable_objects=parts, selected_objects=parts):
        bpy.ops.object.join()
    o = parts[0]; o.name = name
    with bpy.context.temp_override(active_object=o, selected_editable_objects=[o], selected_objects=[o]):
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return o


def _rand(N, typ, lo, hi, seed):
    n = N.new("FunctionNodeRandomValue"); n.data_type = typ
    ins = [i for i in n.inputs if i.enabled]
    ins[0].default_value = lo; ins[1].default_value = hi; n.inputs["Seed"].default_value = seed
    return n


def _out(n):
    return [o for o in n.outputs if o.enabled][0]


def scatter(ter, sub):
    ng = bpy.data.node_groups.new("GroundScatter", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, Lk = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    join = N.new("GeometryNodeJoinGeometry"); Lk.new(gi.outputs[0], join.inputs[0])
    near = N.new("GeometryNodeInputNamedAttribute"); near.data_type = "FLOAT"; near.inputs["Name"].default_value = "g_near"
    st = N.new("GeometryNodeInputNamedAttribute"); st.data_type = "FLOAT"; st.inputs["Name"].default_value = "g_steppe"
    w = N.new("ShaderNodeMath"); w.operation = "MULTIPLY"; Lk.new(near.outputs["Attribute"], w.inputs[0]); Lk.new(st.outputs["Attribute"], w.inputs[1])
    for i, (kind, d) in enumerate(DENS.items()):
        dn = N.new("ShaderNodeMath"); dn.operation = "MULTIPLY"; Lk.new(w.outputs[0], dn.inputs[0]); dn.inputs[1].default_value = d
        dist = N.new("GeometryNodeDistributePointsOnFaces"); dist.distribute_method = "RANDOM"
        Lk.new(gi.outputs[0], dist.inputs["Mesh"]); Lk.new(dn.outputs[0], dist.inputs["Density"]); dist.inputs["Seed"].default_value = 11 + i
        ci = N.new("GeometryNodeCollectionInfo"); ci.inputs["Collection"].default_value = sub[kind]
        ci.inputs["Separate Children"].default_value = True; ci.inputs["Reset Children"].default_value = True
        rot = _rand(N, "FLOAT_VECTOR", (-0.08, -0.08, 0.0), (0.08, 0.08, 6.283), 3 + i)
        sc = _rand(N, "FLOAT", 0.6, 1.4, 5 + i)
        idx = _rand(N, "INT", 0, 3, 9 + i)
        inst = N.new("GeometryNodeInstanceOnPoints")
        Lk.new(dist.outputs["Points"], inst.inputs["Points"]); Lk.new(ci.outputs[0], inst.inputs["Instance"])
        inst.inputs["Pick Instance"].default_value = True; Lk.new(_out(idx), inst.inputs["Instance Index"])
        Lk.new(_out(rot), inst.inputs["Rotation"]); Lk.new(_out(sc), inst.inputs["Scale"])
        Lk.new(inst.outputs[0], join.inputs[0])
    Lk.new(join.outputs[0], go.inputs[0])
    md = ter.modifiers.new("GroundScatter", "NODES"); md.node_group = ng
    return md


def apply(S, ter, cam, zf, season):
    assert season in SEASON_COL, season
    attributes(ter.data, cam)
    ter.data.materials.clear(); ter.data.materials.append(material(season))
    scatter(ter, protos(season))
    dg = bpy.context.evaluated_depsgraph_get(); ev = ter.evaluated_get(dg)
    n = sum(1 for _ in dg.object_instances if _.is_instance and _.parent and _.parent.name == ter.name)
    print(f"ground: {season}, scatter instances {n} within {R_FAR:.0f} m ({', '.join(f'{k} {v}/m2' for k, v in DENS.items())})", flush=True)
