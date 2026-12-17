# Switch the open scene to GPU Cycles (OptiX, else CUDA). Fails loudly if no GPU is found.
import bpy
def enable(scene=None):
    S = scene or bpy.context.scene
    p = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        p.compute_device_type = kind
        p.get_devices()
        devs = [d for d in p.devices if d.type == kind]
        if devs: break
    assert devs, "no OptiX/CUDA GPU visible to Cycles"
    for d in p.devices: d.use = d.type == kind
    S.cycles.device = "GPU"
    print("GPU", kind, [d.name for d in devs], flush=True)
    return kind
