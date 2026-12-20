# OSL on OptiX vs CPU. A procedural shader that depends on the ray footprint (sqrt(area(P)) -> filtered checker) is rendered on a plane at two distances
# (known bug #108372: under OptiX + OSL some coordinates scaled with distance; here a footprint-based shader makes such a scale error visible).
# usage: python osl_parity.py cpu            compiles the shader and renders on the CPU twice (seed 0 / 1 = noise floor); no GPU needed
#        python osl_parity.py gpu            also renders on OptiX and asserts mean |diff| < 0.5 % against the CPU render, at both distances
# Env: N=32 (spp), W=128. No denoise. If OSL does not run on OptiX in this bpy build, the gpu mode fails here (then: from-source Blender build, see README).
import bpy, sys, os, math
import numpy as np
mode = sys.argv[1]; assert mode in ("cpu", "gpu"); N = int(os.environ.get("N", 32)); W = int(os.environ.get("W", 128))
SRC = """shader footprint(point Pt = P, float scale = 8.0, output color Col = 0) {
    float w = sqrt(area(Pt)) * scale;            // footprint of this ray in checker cells
    float c = 0.5 + 0.5 * sin(Pt[0] * scale * 6.2831853) * sin(Pt[1] * scale * 6.2831853);   // not "v": a built-in global in OSL
    float k = clamp(w * 2.0, 0.0, 1.0);          // wide footprint -> fade to the mean
    Col = color(mix(c, 0.5, k), mix(c, 0.5, k) * 0.8, 0.3 + 0.4 * c);
}"""


def render(dist, device, seed, path):
    bpy.ops.wm.read_factory_settings(use_empty=True); S = bpy.context.scene
    S.render.engine = "CYCLES"; c = S.cycles; c.samples = N; c.seed = seed; c.use_denoising = False; c.shading_system = True; c.max_bounces = 1
    if device == "GPU":
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); from gpurender import gpu; assert gpu.enable(S) == "OPTIX", "OSL needs OptiX here"
    else:
        c.device = "CPU"
    S.render.resolution_x = S.render.resolution_y = W; S.render.resolution_percentage = 100
    bpy.ops.mesh.primitive_plane_add(size=dist * 0.6, location=(0, 0, 0), rotation=(math.radians(90), 0, 0)); pl = bpy.context.active_object
    cd = bpy.data.cameras.new("c"); cd.lens = 50; co = bpy.data.objects.new("c", cd); S.collection.objects.link(co); S.camera = co; co.location = (0, -dist, 0); co.rotation_euler = (math.radians(90), 0, 0)
    m = bpy.data.materials.new("osl"); m.use_nodes = True; nt = m.node_tree
    for n in list(nt.nodes): nt.nodes.remove(n)
    sn = nt.nodes.new("ShaderNodeScript"); sn.mode = "EXTERNAL"; sn.filepath = OSL   # as polish_ext: compiled .oso next to it (INTERNAL needs oslquery, absent in pip bpy: it silently gave an empty shader)
    sn.outputs.new("NodeSocketColor", "Col", identifier="Col")
    em = nt.nodes.new("ShaderNodeEmission"); out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(sn.outputs["Col"], em.inputs["Color"]); nt.links.new(em.outputs[0], out.inputs["Surface"]); pl.data.materials.append(m)
    I = S.render.image_settings; I.media_type = "IMAGE"; I.file_format = "OPEN_EXR"; I.color_mode = "RGB"; I.color_depth = "32"
    S.render.filepath = path; bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(path); a = np.empty(W * W * 4, np.float32); im.pixels.foreach_get(a); return a.reshape(W, W, 4)[..., :3]


D = os.path.join(os.environ.get("O", "/tmp"), "osl_parity"); os.makedirs(D, exist_ok=True)
import _cycles
OSL = os.path.join(D, "footprint.osl"); open(OSL, "w").write(SRC)
assert _cycles.osl_compile(OSL, OSL[:-4] + ".oso") and os.path.getsize(OSL[:-4] + ".oso") > 0, "OSL compile failed"
for dist in (2.0, 20.0):
    a, b = render(dist, "CPU", 0, f"{D}/cpu0_{dist}.exr"), render(dist, "CPU", 1, f"{D}/cpu1_{dist}.exr")
    c = a[W // 4:3 * W // 4, W // 4:3 * W // 4]   # centre of the plane: the shader's own pattern, not the plane's outline
    assert a.mean() > 0.05 and c.std() > 0.02, f"centre std {c.std():.4f}: flat render, the OSL shader did not run"
    floor = abs(a - b).mean() / a.mean() * 100; print(f"dist {dist}: cpu mean {a.mean():.4f} std {a.std():.4f}, CPU seed0 vs seed1 {floor:.3f} %", flush=True)
    if mode == "gpu":
        g = render(dist, "GPU", 0, f"{D}/gpu_{dist}.exr"); d = abs(a.mean() - g.mean()) / a.mean() * 100
        print(f"dist {dist}: OptiX mean {g.mean():.4f}, |mean diff| {d:.3f} %, per-pixel mean diff {abs(a - g).mean() / a.mean() * 100:.3f} % (noise floor {floor:.3f} %)")
        assert d < 0.5, f"OSL OptiX vs CPU mean differs {d:.2f} % at distance {dist}"
print("osl parity", "ok (cpu only)" if mode == "cpu" else "ok")
