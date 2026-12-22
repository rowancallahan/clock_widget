"""1 m lidar over the cliffs (raw 3DEP tiles, not block-averaged) -> data/cliffs_1m.npz, and 3 m over the far benches
(1.7-3.5 km, where terrain.py has 6 m) -> data/cliffs_far_3m.npz; both in terrain.py's world frame.

    python cliffs_lidar.py        # downloads two 280 MB tiles to data/cache/3dep once; the .npz is committed

terrain.py keeps 1 m only within 600 m of the camera; every cliff in the photo is farther, where it averages 2x2 cells and
loses the buttresses, slots and boulders. z = height above the lake with the curvature drop already subtracted, 2 cm steps."""
import os
import numpy as np
import terrain as T

PATCH = {"cliffs_1m": (1.0, (-900.0, -1700.0, 460.0, -380.0)),            # spacing, (x0, y0, x1, y1): left wall, mesa and its boulder bench
         "cliffs_far_3m": (3.0, (-2700.0, -3480.0, -300.0, -1701.0))}     # the low far benches at the right of the photo


def path(name): return os.path.join(T.HERE, "data", name + ".npz")


def main():
    T.LIDAR_TILES = ["x31y528", "x32y528"]
    lv = T.load()[0]
    for name, (st, (x0, y0, x1, y1)) in PATCH.items():
        X, Y = np.meshgrid(np.arange(x0, x1 + 0.1, st), np.arange(y0, y1 + 0.1, st))
        h = T.lidar([(X, Y, st)])[0]
        assert np.isfinite(h).all()
        z = h - T.LAKE_ELEV - (X ** 2 + Y ** 2) / (2 * T.R_EFF)
        d = z - T.sample(lv, X.ravel(), Y.ravel()).reshape(X.shape)
        print(name, z.shape, "against terrain.py's levels: mean %.3f, std %.2f, max %.1f m" % (d.mean(), d.std(), abs(d).max()))
        assert abs(d.mean()) < 0.10 and d.std() < 0.8           # a 2x2 average sits half a cell off: ~6 cm on this slope
        q = np.round(z * 50).astype(np.int32)                                  # 2 cm
        dq = np.diff(q, axis=1, prepend=0); dq = np.diff(dq, axis=0, prepend=0)
        assert abs(dq).max() < 32767
        np.savez_compressed(path(name), dq=dq.astype(np.int16), rect=(x0, y0, x1, y1))
        assert abs(load(name)[0] - z).max() < 0.011
        print(path(name), os.path.getsize(path(name)) // 1024, "kB")


def load(name="cliffs_1m"):
    j = np.load(path(name))
    return (np.cumsum(np.cumsum(j["dq"].astype(np.int32), 0), 1) * 0.02).astype(np.float32), tuple(float(v) for v in j["rect"])


if __name__ == "__main__":
    main()
