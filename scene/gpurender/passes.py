# Extra passes so later changes (dial sectors, notes, colours) need no re-render:
# new = beauty + (DiffDir+DiffInd) * (new_albedo - DiffCol), masked by Cryptomatte object ids.
import bpy
def enable(S=None):
    S = S or bpy.context.scene
    L = S.view_layers[0]
    for a in ("use_pass_diffuse_color", "use_pass_diffuse_direct", "use_pass_diffuse_indirect",
              "use_pass_glossy_color", "use_pass_glossy_direct", "use_pass_glossy_indirect",
              "use_pass_normal", "use_pass_z", "use_pass_cryptomatte_object"):
        setattr(L, a, True)
    L.cycles.denoising_store_passes = True
    S.render.image_settings.media_type = "MULTI_LAYER_IMAGE"
    S.render.image_settings.file_format = "OPEN_EXR_MULTILAYER"
    S.render.image_settings.color_depth = "16"
    S.render.image_settings.exr_codec = "DWAA"
