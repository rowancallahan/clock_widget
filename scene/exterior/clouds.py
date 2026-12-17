"""--ext clouds: photoreal clouds for the window view (Langhe, 15 Jul). Replaces the built-in clouds (B.build_clouds -> no-op).

Modes (env CLOUDS_MODE, default "photo": it won the comparison, see scene/previews/ext_clouds_README.md):
  photo   camera-only dome of a CC0 Poly Haven HDRI, azimuth-rotated so its sun sits at the scene sun azimuth
  volume  numpy-generated cloud density fields (Schneider/Nubis-style) baked to OpenVDB, Principled Volume, sun-lit
  hybrid  photo dome + 1-3 volumetric hero clouds in front of it
The photo dome replaces the camera-visible sky colour only (world sky still lights the room); the HDRI's own sun is
clamped so the sky agent's SunDisc stays the only sun. Assets are fetched into scene/cache/hdri (CC0, Poly Haven):
  evening  kloppenheim_06 (Greg Zaal)   day  kloofendal_48d_partly_cloudy (Greg Zaal)
"""
import json, math, os, sys, urllib.request
import numpy as np
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "..", "cache", "hdri")
# (sun elevation, sun azimuth column) detected in the image, deg
HDRI = {
    "kloppenheim_06": (7.98, 218.52),
    "evening_road_01": (16.37, 216.89),
    "industrial_sunset": (4.20, 216.45),
    "grasslands_sunset": (3.27, 215.79),
    "kloofendal_48d_partly_cloudy": (47.88, 214.26),
    "kloppenheim_03": (58.65, 216.06),
    "cloud_layers": (57.59, 317.35),
}
R_DOME = 250000.0   # m, camera clip_end is 300 km


def _fetch(name, res="8k"):
    dst = os.path.join(CACHE, f"{name}_{res}.hdr")
    if not os.path.exists(dst):
        os.makedirs(CACHE, exist_ok=True)
        req = urllib.request.Request("https://api.polyhaven.com/files/" + name, headers={"User-Agent": "scene-layout/1"})
        url = json.load(urllib.request.urlopen(req, timeout=60))["hdri"][res]["hdr"]["url"]
        urllib.request.urlretrieve(url, dst + ".part")
        os.replace(dst + ".part", dst)
    return dst


def _window_crop(name, res, az_rel, el=(0.0, 40.0), sun_clamp=30.0):
    assert tuple(el) == _EL
    """Crop the sector of the HDRI the window can see, sun clamped. Returns (exr path, az0, az1, el0, el1) in image degrees."""
    sun_el, sun_az = HDRI[name]
    out = os.path.join(CACHE, f"{name}_{res}_win_{az_rel[0]:.0f}_{az_rel[1]:.0f}.exr")
    a0, a1 = sun_az + az_rel[0], sun_az + az_rel[1]
    meta = (out, a0, a1, el[0], el[1])
    if os.path.exists(out):
        return meta
    im = bpy.data.images.load(_fetch(name, res))
    w, h = im.size
    buf = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(buf); bpy.data.images.remove(im)
    buf = buf.reshape(h, w, 4)                      # row 0 = bottom (Blender)
    x0, x1 = int(a0 / 360 * w), int(a1 / 360 * w)
    y0, y1 = int((90 + el[0]) / 180 * h), int((90 + el[1]) / 180 * h)
    assert 0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h, (x0, x1, y0, y1)
    c = np.ascontiguousarray(buf[y0:y1, x0:x1])
    assert np.isfinite(c).all()
    c[..., :3] = np.minimum(c[..., :3], sun_clamp)  # no second sun
    c[..., 3] = 1.0
    ci = bpy.data.images.new("crop", c.shape[1], c.shape[0], alpha=True, float_buffer=True)
    ci.pixels.foreach_set(c.ravel()); ci.filepath_raw = out; ci.file_format = "OPEN_EXR"; ci.save()
    bpy.data.images.remove(ci)
    return meta


_EL = (0.0, 40.0)


def _dome(name, az_target, res, gain, warm, cool, warm_el, off=0.0):
    # the window sees scene azimuth 312..342 (camera in the SE corner looking NW through the 285-facing window); 12 deg margin
    exr, a0, a1, e0, e1 = _window_crop(name, res, (300.0 - az_target + off, 354.0 - az_target + off))
    sun_az = HDRI[name][1]
    d_az = az_target - sun_az - off                  # image azimuth -> scene azimuth (off: use a sector `off` deg further from the sun; evening default 22, the sector right next to the sun is featureless haze)
    na, ne = int((a1 - a0) / 0.5), int((e1 - e0) / 0.5)
    az = np.radians(a0 + d_az + (a1 - a0) * np.arange(na + 1) / na)
    el = np.radians(e0 + (e1 - e0) * np.arange(ne + 1) / ne)
    AZ, EL = np.meshgrid(az, el, indexing="ij")
    P = R_DOME * np.stack([np.cos(EL) * np.sin(AZ), np.cos(EL) * np.cos(AZ), np.sin(EL)], -1).reshape(-1, 3)
    U, V = np.meshgrid(np.arange(na + 1) / na, np.arange(ne + 1) / ne, indexing="ij")
    uv = np.stack([U, V], -1).reshape(-1, 2)
    idx = np.arange((na + 1) * (ne + 1)).reshape(na + 1, ne + 1)
    faces = np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], -1).reshape(-1, 4)
    me = bpy.data.meshes.new("SkyPhoto")
    me.from_pydata(P.tolist(), [], faces.tolist())
    uvl = me.uv_layers.new(name="UV")
    uvl.data.foreach_set("uv", uv[faces.ravel()].ravel())
    o = bpy.data.objects.new("CloudsPhoto", me); bpy.context.scene.collection.objects.link(o)
    m = bpy.data.materials.new("CloudsPhoto"); m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = bpy.data.images.load(exr); tx.image.colorspace_settings.name = "Linear Rec.709"
    tx.interpolation, tx.extension = "Cubic", "EXTEND"
    # warm low / cool high grade by elevation (v), the photo is a pale overcast-ish evening: push it toward Langhe sunset
    uv = nt.nodes.new("ShaderNodeTexCoord"); sv = nt.nodes.new("ShaderNodeSeparateXYZ")
    mr = nt.nodes.new("ShaderNodeMapRange"); mr.clamp = True
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.0, warm_el / (_EL[1] - _EL[0])
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 0.0, 1.0
    nt.links.new(uv.outputs["UV"], sv.inputs[0]); nt.links.new(sv.outputs["Y"], mr.inputs[0])
    gr = nt.nodes.new("ShaderNodeMix"); gr.data_type = "RGBA"
    gr.inputs[6].default_value = (*warm, 1); gr.inputs[7].default_value = (*cool, 1)
    nt.links.new(mr.outputs[0], gr.inputs[0])
    mu = nt.nodes.new("ShaderNodeMix"); mu.data_type, mu.blend_type = "RGBA", "MULTIPLY"
    mu.inputs[0].default_value = 1.0
    nt.links.new(tx.outputs["Color"], mu.inputs[6]); nt.links.new(gr.outputs[2], mu.inputs[7])
    gn = nt.nodes.new("ShaderNodeMix"); gn.data_type, gn.blend_type = "RGBA", "MULTIPLY"; gn.inputs[0].default_value = 1.0
    gn.inputs[7].default_value = (gain, gain, gain, 1)
    nt.links.new(mu.outputs[2], gn.inputs[6])
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(gn.outputs[2], em.inputs["Color"])
    nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    o.data.materials.append(m)
    o.visible_diffuse = o.visible_glossy = o.visible_shadow = o.visible_volume_scatter = False
    assert o.visible_camera and o.visible_transmission
    return o


def apply(B, room, el, az):
    mode = os.environ.get("CLOUDS_MODE", "photo")
    assert mode in ("photo", "volume", "hybrid"), mode
    B.build_clouds = lambda preset: []             # remove the built-in cartoon clouds
    name = os.environ.get("CLOUDS_HDRI") or ("kloofendal_48d_partly_cloudy" if el > 25 else "kloppenheim_06")
    assert name in HDRI, name
    gain = float(os.environ.get("CLOUDS_GAIN", 0.6))
    f3 = lambda k, d: tuple(float(t) for t in os.environ.get(k, d).split(","))
    warm, cool = f3("CLOUDS_WARM", "1.0,0.74,0.52") if el < 25 else (1, 1, 1), f3("CLOUDS_COOL", "0.92,0.97,1.08") if el < 25 else (1, 1, 1)
    warm_el = float(os.environ.get("CLOUDS_WARM_EL", 20.0))
    if mode in ("photo", "hybrid"):
        o = _dome(name, az, os.environ.get("CLOUDS_RES", "8k"), gain, warm, cool, warm_el, float(os.environ.get("CLOUDS_AZ_OFFSET", 22.0 if el < 25 else 0.0)))
        print(f"clouds: photo dome {name} sun image az {HDRI[name][1]:.1f} -> scene az {az:.1f}", flush=True)
    if mode in ("volume", "hybrid"):
        sys.path.insert(0, HERE)
        import clouds_vol
        clouds_vol.apply(B, room, el, az, hybrid=(mode == "hybrid"))
        boost = float(os.environ.get("CLOUDS_SUNBOOST", 6.0))
        sky = B.build_sky

        def sky_then_cloud_sun(e, a):
            sky(e, a)
            if e > 0:
                clouds_vol.add_cloud_sun(boost)
        B.build_sky = sky_then_cloud_sun
