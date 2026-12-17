# Composite the split render and run the build's post chain (glare, vignette, grain) + view transform once.
#   full = interior + T * plate   (linear; plate downsampled SS x SS -> 1 by a box filter)
# usage: python composite.py scene.blend plate.exr interior_beauty.exr matte.exr out.png [out_linear.exr]
#        python composite.py scene.blend --post-only linear.exr out.png     (post chain on any linear EXR, used by the split check)
import bpy, sys, os
import numpy as np
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE)
from gpurender import splitlib as L


def compose(I, T, P):
    """I interior RGBA (h,w,4), T matte RGBA (h,w,4), P plate RGBA (h*ss,w*ss,4) straight colour -> linear RGBA (h,w,4)."""
    h, w = I.shape[:2]; ss = P.shape[0] // h
    assert P.shape[:2] == (h * ss, w * ss) and T.shape[:2] == (h, w) and ss >= 1
    Pd = P[..., :3].reshape(h, ss, w, ss, 3).mean((1, 3))
    Tm = np.clip(T[..., :3], 0.0, 1.0)   # a noisy matte sample may exceed 1
    out = np.ones_like(I); out[..., :3] = I[..., :3] + Tm * Pd
    assert np.isfinite(out).all()
    return out


def post(blend, lin, png):
    """lin: linear RGBA array. Same scene colour settings and node chain as a normal render of `blend`."""
    bpy.ops.wm.open_mainfile(filepath=blend); v = bpy.context.scene.view_settings
    vt, ex, lk = v.view_transform, v.exposure, v.look
    bpy.ops.wm.read_factory_settings(use_empty=True); S = bpy.context.scene
    import build as B
    h, w = lin.shape[:2]
    S.render.engine = "CYCLES"; S.cycles.samples = 1; S.cycles.use_denoising = False
    S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = w, h, 100
    S.view_settings.view_transform, S.view_settings.exposure, S.view_settings.look = vt, ex, lk
    cd = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cd); S.collection.objects.link(co); S.camera = co
    im = bpy.data.images.new("split_comp", w, h, alpha=True, float_buffer=True); im.colorspace_settings.name = "Linear Rec.709"
    im.pixels.foreach_set(np.ascontiguousarray(lin[::-1], np.float32).ravel()); im.pack()
    def src(ng):
        n = ng.nodes.new("CompositorNodeImage"); n.image = im; return n.outputs["Image"]
    B.build_compositor(src)
    I = S.render.image_settings; I.media_type = "IMAGE"; I.file_format = "PNG"; I.color_depth = "8"; I.color_mode = "RGB"
    S.render.filepath = png; bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[1] == "--post-only":
        post(a[0], L.read_exr(a[2]), a[3])
    else:
        blend, plate, inter, matte, png = a[:5]
        lin = compose(L.read_exr(inter), L.read_exr(matte), L.read_exr(plate))
        if len(a) > 5:
            L.write_exr(bpy.context.scene, lin, a[5], depth="32")
        post(blend, lin, png)
    print("composite ok")
