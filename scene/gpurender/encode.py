# Encode the post-processed frames (png16/) to 10-bit HEVC and AV1, in frames.json order (one video frame per rendered frame; the player maps minute -> frame index).
# usage: python encode.py OUTDIR   -> OUTDIR/movie_hevc10.mp4, OUTDIR/movie_av1_10.mp4 (+ prints sizes). Needs ffmpeg with libx265 and libsvtav1. GOP 12: any minute decodes within 12 frames.
import json, os, subprocess, sys
O = sys.argv[1]; F = json.load(open(f"{O}/frames.json"))["frames"]
order = sorted(F.values(), key=lambda f: f["video_index"]); assert [f["video_index"] for f in order] == list(range(len(order)))
lst = f"{O}/png16/list.txt"
open(lst, "w").write("".join(f"file '{os.path.basename(f['file']).replace('.exr', '.png')}'\nduration 1\n" for f in order))
assert all(os.path.exists(f"{O}/png16/" + os.path.basename(f["file"]).replace(".exr", ".png")) for f in order), "post stage incomplete"
vf = "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p10le"; tag = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1"]   # PNGs are sRGB display-referred
base = ["ffmpeg", "-y", "-v", "error", "-r", "24", "-f", "concat", "-safe", "0", "-i", lst, "-vf", vf, *tag]
subprocess.run([*base, "-c:v", "libx265", "-preset", "slow", "-crf", "16", "-tag:v", "hvc1", "-x265-params", "keyint=12:min-keyint=12:open-gop=0:log-level=error", f"{O}/movie_hevc10.mp4"], check=True)
subprocess.run([*base, "-c:v", "libsvtav1", "-preset", "6", "-crf", "24", "-g", "12", "-svtav1-params", "tune=0", f"{O}/movie_av1_10.mp4"], check=True)
for n in ("movie_hevc10.mp4", "movie_av1_10.mp4"):
    print(n, round(os.path.getsize(f"{O}/{n}") / 1e6, 1), "MB for", len(order), "frames")
