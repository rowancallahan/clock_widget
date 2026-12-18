# Composite the split render and run the build's post chain (glare, vignette, grain) + view transform once.
#   full = interior + T * plate   (linear; plate downsampled SS x SS -> 1 by a box filter)
# usage: python composite.py scene.blend plate.exr interior_beauty.exr matte.exr out.png [out_linear.exr]
#        python composite.py scene.blend --post-only linear.exr out.png [ev [depth]]   (post chain on any linear EXR, used by the split check)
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


class Post:
    """glare / vignette / static film grain + view transform: the compositor chain of a normal render, built once and run on any number of linear frames
    (the movie's post stage runs it on every frame; the grain image is the same for all, so it cannot shimmer)."""
    def __init__(self, blend, w, h, grain=True):
        bpy.ops.wm.open_mainfile(filepath=blend); v = bpy.context.scene.view_settings
        self.vt, self.ex, self.lk = v.view_transform, v.exposure, v.look
        bpy.ops.wm.read_factory_settings(use_empty=True); S = self.S = bpy.context.scene
        import build as B
        S.render.engine = "CYCLES"; S.cycles.samples = 1; S.cycles.use_denoising = False
        S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = w, h, 100
        S.view_settings.view_transform, S.view_settings.look = self.vt, self.lk
        cd = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cd); S.collection.objects.link(co); S.camera = co
        self.im = bpy.data.images.new("split_comp", w, h, alpha=True, float_buffer=True); self.im.colorspace_settings.name = "Linear Rec.709"
        def src(ng):
            n = ng.nodes.new("CompositorNodeImage"); n.image = self.im; return n.outputs["Image"]
        self.grain = grain; self.w, self.h = w, h; self.src = src; self.B = B; self.built = False

    def run(self, lin, png, ev=None, depth="8"):
        """lin: linear RGBA (h, w, 4); ev: exposure in EV (default: the one stored in the blend); depth 8 or 16 (PNG)."""
        assert lin.shape[:2] == (self.h, self.w)
        self.S.view_settings.exposure = self.ex if ev is None else ev
        self.im.pixels.foreach_set(np.ascontiguousarray(lin[::-1], np.float32).ravel()); self.im.update(); self.im.pack()
        if not self.built:
            self.B.build_compositor(self.src, grain=self.grain); self.built = True
        I = self.S.render.image_settings; I.media_type = "IMAGE"; I.file_format = "PNG"; I.color_depth = str(depth); I.color_mode = "RGB"
        self.S.render.filepath = png; bpy.ops.render.render(write_still=True)


def post(blend, lin, png):
    """lin: linear RGBA array. Default (VIEWPOST != 0): the app's viewing post (gpurender/viewpost.py) -> png = 16-bit Display P3,
    plus <name>.srgb8.png (8-bit sRGB fallback). VIEWPOST=0: the old compositor chain + view transform of `blend` (8-bit sRGB)."""
    if os.environ.get("VIEWPOST", "1") != "0":
        from gpurender import viewpost as VP
        bpy.ops.wm.open_mainfile(filepath=blend); v = bpy.context.scene.view_settings
        VP.run(lin, v.exposure, None if v.look in ("None", "") else v.look, png, png.replace(".part.png", ".png")[:-4] + ".srgb8.png")
        return
    Post(blend, lin.shape[1], lin.shape[0]).run(lin, png)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[1] == "--post-only":   # post chain on a linear EXR: [ev] [depth] default = the exposure stored in the blend, 8-bit
        Post(a[0], *L.read_exr(a[2]).shape[1::-1]).run(L.read_exr(a[2]), a[3], ev=float(a[4]) if len(a) > 4 else None, depth=a[5] if len(a) > 5 else "8")
    else:
        blend, plate, inter, matte, png = a[:5]
        lin = compose(L.read_exr(inter), L.read_exr(matte), L.read_exr(plate))
        if len(a) > 5:
            L.write_exr(bpy.context.scene, lin, a[5], depth="32")
        post(blend, lin, png)
    print("composite ok")
