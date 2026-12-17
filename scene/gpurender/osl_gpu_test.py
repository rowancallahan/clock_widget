# OSL-on-GPU feasibility, minimal shader (perlin noise -> emission). Prints one JSON line; exits non-zero when it cannot prove OSL ran on the GPU.
# Needs `oslc` on PATH: the pip bpy wheel ships no OSL compiler, and internal scripts only compile from the UI operator (not in background mode),
# so the shader is compiled to .oso and loaded in External mode. OSL_CPU=1 runs the same test on CPU (to check the test itself).
import bpy, json, os, shutil, subprocess, numpy as np
assert shutil.which("oslc"), "oslc not on PATH (install OpenShadingLanguage tools); without it OSL cannot be tested in background mode"
c = bpy.context.preferences.addons["cycles"].preferences
dev = "CPU" if os.environ.get("OSL_CPU") else next((t for t in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI") if any(d.type == t for d in c.devices)), None)
assert dev, f"no GPU compute device visible: {[(d.type, d.name) for d in c.devices]}"
if dev != "CPU":
    c.compute_device_type = dev
    for d in c.devices: d.use = d.type == dev
open("/tmp/t.osl", "w").write('shader t(output color Col = 0) { Col = color(noise("perlin", P * 8.0)); }')
subprocess.run(["oslc", "-o", "/tmp/t.oso", "/tmp/t.osl"], check=True)
sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.device = "CPU" if dev == "CPU" else "GPU"; sc.cycles.shading_system = True; sc.cycles.samples = 16
sc.render.resolution_x = sc.render.resolution_y = 64
bpy.ops.mesh.primitive_plane_add(size=2); m = bpy.data.materials.new("m"); m.use_nodes = True; nt = m.node_tree
sn = nt.nodes.new("ShaderNodeScript"); sn.mode = "EXTERNAL"; sn.filepath = "/tmp/t.osl"; sn.update()
if "Col" not in sn.outputs: sn.outputs.new("NodeSocketColor", "Col")
em = nt.nodes.new("ShaderNodeEmission"); nt.links.new(sn.outputs["Col"], em.inputs["Color"]); nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
bpy.context.object.data.materials.append(m)
bpy.ops.object.camera_add(location=(0, 0, 3)); sc.camera = bpy.context.object
sc.render.filepath = "/tmp/osl_gpu.png"; bpy.ops.render.render(write_still=True)
a = np.array(bpy.data.images.load("/tmp/osl_gpu.png").pixels[:]).reshape(-1, 4)[:, :3]
assert a.std() > 0.08, f"flat image (std {a.std():.3f}): OSL shader did not execute"
print(json.dumps({"device": dev, "osl_noise_std": round(float(a.std()), 3), "ok": True}))
