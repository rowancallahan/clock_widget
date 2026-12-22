"""1 m lidar over the cliffs (raw 3DEP tiles, not block-averaged) -> data/cliffs_1m.npz, in terrain.py's world frame.

    python cliffs_lidar.py        # downloads two 280 MB tiles to data/cache/3dep once; the .npz is committed

terrain.py keeps 1 m only within 600 m of the camera; every cliff in the photo is farther, where it averages 2x2 cells and
loses the buttresses, slots and boulders. z = height above the lake with the curvature drop already subtracted, 2 cm steps."""
import os
import numpy as np
import terrain as T

OUT = os.path.join(T.HERE, "data", "cliffs_1m.npz")
RECT = (-900.0, -1700.0, 460.0, -380.0)          # x0, y0, x1, y1: left wall, mesa and its boulder bench


def main():
    T.LIDAR_TILES = ["x31y528", "x32y528"]
    X, Y = np.meshgrid(np.arange(RECT[0], RECT[2] + 1), np.arange(RECT[1], RECT[3] + 1))
    h = T.lidar([(X, Y, 1.0)])[0]
    assert np.isfinite(h).all()
    z = h - T.LAKE_ELEV - (X ** 2 + Y ** 2) / (2 * T.R_EFF)
    d = z - T.sample(T.load()[0], X.ravel(), Y.ravel()).reshape(X.shape)
    print("shape", z.shape, "against the 2 m level: mean %.3f, std %.2f, max %.1f m" % (d.mean(), d.std(), abs(d).max()))
    assert abs(d.mean()) < 0.10 and d.std() < 0.6           # the 2x2 average sits half a cell off: ~6 cm on this slope
    q = np.round(z * 50).astype(np.int32)                                  # 2 cm
    dq = np.diff(q, axis=1, prepend=0); dq = np.diff(dq, axis=0, prepend=0)
    assert abs(dq).max() < 32767
    np.savez_compressed(OUT, dq=dq.astype(np.int16), rect=RECT)
    assert abs(load()[0] - z).max() < 0.011
    print(OUT, os.path.getsize(OUT) // 1024, "kB")


def load():
    j = np.load(OUT)
    return (np.cumsum(np.cumsum(j["dq"].astype(np.int32), 0), 1) * 0.02).astype(np.float32), tuple(float(v) for v in j["rect"])


if __name__ == "__main__":
    main()
