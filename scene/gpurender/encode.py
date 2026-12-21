# Encode the post-processed frames (png16/) to 10-bit HEVC and AV1, in frames.json order (one video frame per rendered frame; the player maps minute -> frame index).
# usage: python encode.py OUTDIR   -> OUTDIR/movie_hevc10.mp4, OUTDIR/movie_av1_10.mp4 (+ prints sizes). Needs ffmpeg with libx265 and libsvtav1. GOP 12: any minute decodes within 12 frames.
import json, os, subprocess, sys
O = sys.argv[1]; F = json.load(open(f"{O}/frames.json"))["frames"]
order = sorted(F.values(), key=lambda f: f["video_index"]); assert [f["video_index"] for f in order] == list(range(len(order)))
lst = f"{O}/png8/list.txt"   # the 8-bit sRGB frames (viewpost fallback): the bt709 / sRGB tags below are then correct
open(lst, "w").write("".join(f"file '{os.path.basename(f['file']).replace('.exr', '.png')}'\nduration 1\n" for f in order))
assert all(os.path.exists(f"{O}/png8/" + os.path.basename(f["file"]).replace(".exr", ".png")) for f in order), "post stage incomplete (png8/)"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gpurender import viewpost as VP
SRGB = VP._icc("srgb_rec709_display.icc")
for f in order:   # every input frame must be 8-bit and carry the sRGB profile, or the video's colour tags would lie
    dep, icc = VP.png_info(f"{O}/png8/" + os.path.basename(f["file"]).replace(".exr", ".png")); assert dep == 8 and icc == SRGB, (f["file"], dep)
vf = "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p10le"; tag = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1"]   # PNGs are sRGB display-referred
base = ["ffmpeg", "-y", "-v", "error", "-r", "24", "-f", "concat", "-safe", "0", "-i", lst, "-vf", vf, *tag]
HERE = os.path.dirname(os.path.abspath(__file__))
def gate(ok, msg):   # BANDING_GATE=warn (the Fluid job): the sky check assumes a cloud-free pane, so a cloud edge can trip it; warn rather than lose the run at its last step
    if os.environ.get("BANDING_GATE") == "warn" and not ok: print("WARNING", msg, flush=True); return
    assert ok, msg
band = lambda v: subprocess.run([sys.executable, f"{HERE}/banding.py", v, O]).returncode == 0
# no grain in the bake (the player adds grain + blue-noise dither after decode); lower the CRF step by step until the sky-banding check passes
for crf in (16, 14, 12, 10):
    subprocess.run([*base, "-c:v", "libx265", "-preset", "slow", "-crf", str(crf), "-tag:v", "hvc1", "-x265-params", "keyint=12:min-keyint=12:open-gop=0:log-level=error", f"{O}/movie_hevc10.mp4"], check=True)
    if band(f"{O}/movie_hevc10.mp4"): break
print("hevc crf", crf); gate(band(f"{O}/movie_hevc10.mp4"), "HEVC still bands at CRF 10: bake a little noise or raise the bit depth path")
for crf in (24, 20, 16, 12):
    subprocess.run([*base, "-c:v", "libsvtav1", "-preset", "6", "-crf", str(crf), "-g", "12", "-svtav1-params", "tune=0", f"{O}/movie_av1_10.mp4"], check=True)
    if band(f"{O}/movie_av1_10.mp4"): break
print("av1 crf", crf); gate(band(f"{O}/movie_av1_10.mp4"), "AV1 still bands at CRF 12")
for n in ("movie_hevc10.mp4", "movie_av1_10.mp4"):
    print(n, round(os.path.getsize(f"{O}/{n}") / 1e6, 1), "MB for", len(order), "frames")
