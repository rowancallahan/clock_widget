# Banding assert for the encoded video: sky gradient in one window pane (cloud-free sky assumed: a cloud edge is a real step and would trip it), decoded, dithered (blue noise, as the player does) to 8 bit.
# The row-averaged sky profile must not step by more than 1 code value between neighbouring rows. usage: python banding.py video.mp4 OUTDIR [frame indices...]
import numpy as np, subprocess, sys, json, os
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import bluenoise
video, O = sys.argv[1:3]; M = json.load(open(f"{O}/frames.json")); W, H = M["camera"]["resolution"]; x0, y0, x1, y1 = M["meta"].get("window_box", [W // 3, H // 8, W // 2, H // 2])
idx = [int(i) for i in sys.argv[3:]] or [0, len(M["frames"]) // 2, len(M["frames"]) - 1]
bn = np.asarray(Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "bluenoise_128.png")), np.float32) / 255 if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "bluenoise_128.png")) else bluenoise.make()
worst = 0.0
for k in idx:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-vf", f"select=eq(n\\,{k})", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-"], check=True, capture_output=True).stdout
    w_, h_ = x1 - x0, y1 - y0   # one clear pane: middle third of the window (no mullions), rows 8-38 % from the top (above the horizontal mullion), sky only
    a = np.frombuffer(raw, "<u2").reshape(H, W, 3)[y0 + round(.08 * h_):y0 + round(.38 * h_), x0 + round(.4 * w_):x0 + round(.6 * w_)].astype(np.float32) / 65535 * 255   # top quarter of the window: sky
    t = np.tile(bn, (a.shape[0] // 128 + 1, a.shape[1] // 128 + 1))[:a.shape[0], :a.shape[1], None]
    q = np.floor(a + t).clip(0, 255); prof = q.mean((1, 2)); step = np.abs(np.diff(prof)).max(); worst = max(worst, float(step)); print(f"frame {k}: max row-to-row step {step:.2f} code values")
assert worst <= 1.0, f"banding: step {worst:.2f} > 1 code value"
print("banding ok")
