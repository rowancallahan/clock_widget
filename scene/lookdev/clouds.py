"""add_clouds(scene, kind, seed): fair-weather cumulus + cirrus in the west sky (Langhe, 15 Jul). Units: metres.
Scene axes: +Y north, +X east, Z up (see build.sun_vec). Cumulus 1-2 km wide, base 1.2-1.8 km, 5-15 km away."""
import math, random
import bpy
from mathutils import Vector


def _dir(el, az):
    e, a = math.radians(el), math.radians(az)
    return Vector((math.cos(e) * math.sin(a), math.cos(e) * math.cos(a), math.sin(e)))


def _volume_mat(name, color, dens, aniso, scale, detail):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    ln = nt.nodes.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"
    nt.links.new(tc.outputs["Generated"], ln.inputs[0])   # generated coords are 0..1 over the bbox
    cen = nt.nodes.new("ShaderNodeVectorMath"); cen.operation = "SUBTRACT"
    cen.inputs[1].default_value = (0.5, 0.5, 0.5)
    nt.links.new(tc.outputs["Generated"], cen.inputs[0]); nt.links.new(cen.outputs[0], ln.inputs[0])
    fall = nt.nodes.new("ShaderNodeMapRange")
    fall.inputs["From Min"].default_value, fall.inputs["From Max"].default_value = 0.1, 0.5
    fall.inputs["To Min"].default_value, fall.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(ln.outputs["Value"], fall.inputs[0])
    no = nt.nodes.new("ShaderNodeTexNoise")
    no.inputs["Scale"].default_value, no.inputs["Detail"].default_value, no.inputs["Roughness"].default_value = scale, detail, 0.6
    nt.links.new(tc.outputs["Object"], no.inputs["Vector"])
    mu = nt.nodes.new("ShaderNodeMath"); mu.operation = "MULTIPLY"
    nt.links.new(no.outputs["Fac"], mu.inputs[0]); nt.links.new(fall.outputs[0], mu.inputs[1])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.2, 0.5
    mr.inputs["To Max"].default_value = dens
    nt.links.new(mu.outputs[0], mr.inputs[0])
    v = nt.nodes.new("ShaderNodeVolumePrincipled")
    v.inputs["Color"].default_value = (*color, 1); v.inputs["Anisotropy"].default_value = aniso
    nt.links.new(mr.outputs[0], v.inputs["Density"])
    nt.links.new(v.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    return m


def _surface_mat(name, color, emit, alpha=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1); b.inputs["Roughness"].default_value = 1.0
    b.inputs["Emission Color"].default_value = (*color, 1); b.inputs["Emission Strength"].default_value = emit
    b.inputs["Alpha"].default_value = alpha
    return m


def add_clouds(scene, kind="draft", seed=0, sun_az=None, sun_el=None):
    """Cumulus field + cirrus. Returns list of created objects. If sun_el/az given, one cumulus is placed beside the sun."""
    assert kind in ("draft", "volume"), kind
    assert scene.name and scene.collection is not None
    rnd = random.Random(seed)
    out = []
    # (az, el_of_centre, dist): cumulus 1-2 km wide, 1.2-1.8 km base, 5-15 km away, west sky
    specs = [(rnd.uniform(255, 310), None, rnd.uniform(5000, 15000)) for _ in range(rnd.randint(4, 6))]
    if sun_az is not None:
        specs[0] = (sun_az + rnd.uniform(4, 7), None, 8000.0)   # near-sun cloud for Jacob's ladder
    mat_d = _surface_mat("CuDraft", (1, 1, 1), 0.12)
    for i, (az, _, dist) in enumerate(specs):
        w = rnd.uniform(1000, 2000); base = rnd.uniform(1200, 1800); h = w * rnd.uniform(0.5, 0.8)
        assert 1000 <= w <= 2000 and 1200 <= base <= 1800 and 5000 <= dist <= 15000
        d = _dir(0, az)
        loc = Vector((d.x * dist, d.y * dist, base + h / 2))
        if kind == "volume":
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
            o = bpy.context.active_object; o.name = f"Cumulus_{i}"
            o.scale = (w, w * 0.8, h)
            o.rotation_euler[2] = math.radians(rnd.uniform(0, 360))
            o.data.materials.append(_volume_mat(f"CuVol{i}", (1, 1, 1), 0.012, 0.7, 4.0, 10.0))
            o.visible_diffuse = o.visible_glossy = False
        else:
            o = bpy.data.objects.new(f"Cumulus_{i}", None); scene.collection.objects.link(o); o.location = loc
            tex = bpy.data.textures.new(f"cu{i}", "CLOUDS"); tex.noise_scale = 0.5; tex.noise_depth = 4
            for k in range(rnd.randint(22, 32)):
                u = rnd.uniform(-1, 1); r = math.sqrt(max(0.0, 1 - u * u))
                z = rnd.uniform(0.0, 1.0) ** 0.8   # fraction of height; flat base, domed top
                bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=1.0, location=loc + Vector((u * .38 * w * (1 - .5 * z), rnd.uniform(-.3, .3) * w * (1 - .5 * z), (z - .5) * h)))
                s = bpy.context.active_object
                rr = w * rnd.uniform(.07, .14) * (1.3 - .6 * z)
                s.scale = (rr, rr * .9, rr * .75)
                dm = s.modifiers.new("d", "DISPLACE"); dm.texture = tex; dm.strength = 0.5
                s.data.materials.append(mat_d)
                bpy.ops.object.shade_smooth(); s.parent = o; s.matrix_parent_inverse = o.matrix_world.inverted()
        out.append(o)
    # cirrus: thin streaky high layer ~8 km altitude, always a cheap emissive plane stretched along wind
    cm = bpy.data.materials.new("Cirrus"); cm.use_nodes = True
    nt = cm.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 6.0, 1.0)   # stretch streaks
    no = nt.nodes.new("ShaderNodeTexNoise"); no.inputs["Scale"].default_value = 3.0; no.inputs["Detail"].default_value = 8
    ed = nt.nodes.new("ShaderNodeMapRange"); ed.inputs["From Min"].default_value, ed.inputs["From Max"].default_value = 0.5, 0.75
    ed.inputs["To Max"].default_value = 0.35
    pr = nt.nodes.new("ShaderNodeEmission"); tr = nt.nodes.new("ShaderNodeBsdfTransparent"); mx = nt.nodes.new("ShaderNodeMixShader")
    pr.inputs["Strength"].default_value = 0.35
    nt.links.new(tc.outputs["Generated"], mp.inputs[0]); nt.links.new(mp.outputs[0], no.inputs["Vector"])
    nt.links.new(no.outputs["Fac"], ed.inputs[0]); nt.links.new(ed.outputs[0], mx.inputs[0])
    nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(pr.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    d = _dir(0, 285.0)
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(d.x * 20000, d.y * 20000, 8000))
    c = bpy.context.active_object; c.name = "Cirrus"
    c.scale = (60000, 60000, 1); c.data.materials.append(cm)
    c.visible_diffuse = c.visible_glossy = c.visible_shadow = False
    out.append(c)
    return out
