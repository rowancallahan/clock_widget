# 128x128 tileable blue-noise dither texture (deterministic): iterate "white noise minus its low-pass, rank-equalised" in the Fourier domain.
# usage: python bluenoise.py [out.png]   -> assets/bluenoise_128.png (uniform 0..255). The player adds (tex - 0.5 code) before quantising to 8 bit.
import numpy as np, sys, os
from PIL import Image
def make(n=128, it=12, sigma=1.5, seed=7):
    r = np.random.default_rng(seed).random((n, n)); f = np.fft.fftfreq(n); k = np.exp(-2 * (np.pi * sigma) ** 2 * (f[:, None] ** 2 + f[None, :] ** 2))
    for _ in range(it):
        hp = r - np.fft.ifft2(np.fft.fft2(r) * k).real; r = (np.argsort(np.argsort(hp.ravel())).reshape(n, n) + 0.5) / n ** 2
    return r
if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "bluenoise_128.png")
    b = make(); Image.fromarray((b * 255.999).astype(np.uint8)).save(out)
    F = np.abs(np.fft.fft2(b - b.mean())); f = np.fft.fftfreq(128); R = np.hypot(f[:, None], f[None, :])
    print("blue noise: low-frequency power / high-frequency power", round(float(F[R < 0.08].mean() / F[R > 0.3].mean()), 3), "(white noise ~1)")
