"""Real Langhe terrain for the window view (opt-in: build.py --terrain). See scene/terrain/dem.py for the data.

apply(b) takes the build module and swaps its procedural hills for the DEM:
  * b.terrain_h(u, v): real height (cedar, trees and vine rows now stand on the real hill)
  * b.build_terrain(room): the original near mesh (vineyard shader, vine rows) plus a polar mesh (900 m .. 95 km,
    bearing -85..+115 deg from the window normal, finest in the view) with land-cover colours and aerial perspective
  * b.alps(): disabled, the DEM carries the skyline out to Monviso and beyond
NOTE build.py's ROOM_ROT = WALL_AZ - 230 is wrong for WALL_AZ != 250 (window faces 500 - WALL_AZ); apply() overrides it.
Room-local (u, v) maps to ENU as: P = P0 + (u + wall) e_out + v e_right, with e_out the window normal (azimuth WALL_AZ)
and P0 chosen so the cedar (CRATE_U, CRATE_V) sits on the DEM centre (the Monfalletto knoll). Earth curvature with
refraction k = 0.13 lowers distant terrain by d^2 / (2 R / (1 - k)).
"""
import math, os, sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "terrain"))
import dem  # noqa: E402

R_EARTH, K_REF = 6371000.0, 0.13


def _noise(E, N, s):
    return 0.5 + 0.5 * (np.sin(E / s * 0.9 + np.sin(N / s * 1.3)) * np.sin(N / s * 0.8 - np.sin(E / s * 0.7)) * 0.6 + 0.4 * np.sin((E + N) / s * 0.37))


def apply(b):
    levels, center = dem.load()
    # build.py sets ROOM_ROT = WALL_AZ - 230, but a room rotated by R has its -X wall facing azimuth 270 - R (equal to WALL_AZ only
    # at 250), so at 285 the window really faces 215. Rotate the room so the window normal is truly WALL_AZ, in world space.
    b.ROOM_ROT = 270.0 - b.WALL_AZ
    az = math.radians(b.WALL_AZ)
    e_out = np.array([math.sin(az), math.cos(az)])                  # (E, N) of the window normal
    e_r = np.array([math.sin(az + math.pi / 2), math.cos(az + math.pi / 2)])
    wall = b.RX / 2 + b.WALL_T
    P0 = -((b.CRATE_U + wall) * e_out + b.CRATE_V * e_r)            # room centre, metres E/N of the DEM centre (the cedar)
    h_house = float(dem.sample(levels, P0[0], P0[1]))
    assert 150 < h_house < 600, h_house
    print(f"terrain: room centre {center[0] + P0[1] / dem.M_LAT:.5f} N {center[1] + P0[0] / (dem.M_LAT * math.cos(math.radians(center[0]))):.5f} E, ground {h_house:.0f} m a.s.l.")

    def height(E, N, d):
        return dem.sample(levels, E, N) - h_house + b.HOUSE_Z - d ** 2 / (2 * R_EARTH / (1 - K_REF))

    def terrain_h(u, v, dip=True):
        u, v = np.asarray(u, float), np.asarray(v, float)
        out = u + wall
        return height(P0[0] + out * e_out[0] + v * e_r[0], P0[1] + out * e_out[1] + v * e_r[1], np.hypot(out, v))

    def far_mesh(room):
        th = np.radians(np.concatenate([np.arange(-85, -50, 0.5), np.arange(-50, 60, 0.1), np.arange(60, 115.01, 0.5)]))
        r = 900.0 * 1.0058 ** np.arange(int(math.log(95000 / 900) / math.log(1.0058)) + 1)
        TH, RR = np.meshgrid(th, r)
        E = P0[0] + RR * (np.cos(TH) * e_out[0] + np.sin(TH) * e_r[0])
        N = P0[1] + RR * (np.cos(TH) * e_out[1] + np.sin(TH) * e_r[1])
        Z = height(E, N, RR)
        # slope (rise over run) from index differences along r and along the arc
        ds_r = np.gradient(RR, axis=0)
        ds_t = RR * np.gradient(TH, axis=1)
        slope = np.hypot(np.gradient(Z, axis=0) / ds_r, np.gradient(Z, axis=1) / ds_t)
        hh = dem.sample(levels, E, N)
        n1, n2 = _noise(E, N, 700.0), _noise(E + 3000, N - 1000, 90.0)
        crop = np.where(n1 > 0.5, 1.0, 0.0) * 0.6 + 0.4 * n2
        col = (np.array([0.07, 0.10, 0.025]) * (1 - crop[..., None]) + np.array([0.20, 0.145, 0.045]) * crop[..., None])   # green / straw fields
        wood = np.clip((slope - 0.12) / 0.15, 0, 1) * 0.8 + np.clip((hh - 600) / 500, 0, 1) * 0.8
        col = col * (1 - np.clip(wood, 0, 1)[..., None]) + np.array([0.03, 0.055, 0.02]) * np.clip(wood, 0, 1)[..., None]
        alp = np.clip((hh - 1700) / 500, 0, 1)[..., None]
        col = col * (1 - alp) + np.array([0.09, 0.10, 0.045]) * alp
        rock = np.clip((hh - 2300) / 500, 0, 1) * np.clip(0.5 + slope, 0, 1)
        rock = np.clip(rock + np.clip((slope - 0.8) / 0.5, 0, 1) * np.clip((hh - 1800) / 400, 0, 1), 0, 1)[..., None]
        col = col * (1 - rock) + np.array([0.17, 0.155, 0.14]) * rock
        snow = (np.clip((hh - 2900) / 500, 0, 1) * np.clip(0.4 + n2 * 0.8 - slope * 0.25, 0, 1))[..., None]
        col = col * (1 - snow) + np.array([0.62, 0.65, 0.72]) * snow
        ny, nx = Z.shape
        x0 = -b.RX / 2 - b.WALL_T
        verts = np.stack([-RR * np.cos(TH), RR * np.sin(TH), Z], -1).reshape(-1, 3)   # room-local: x = x0 - U = -r cos(th)
        idx = np.arange(ny * nx).reshape(ny, nx)
        quad = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1)
        U, V = RR * np.cos(TH) - wall, RR * np.sin(TH)
        inside = (U < 1600.0) & (np.abs(V) < 1000.0) & (U > 0.5)                    # covered by the original near mesh
        keep = ~(inside[:-1, :-1] & inside[:-1, 1:] & inside[1:, 1:] & inside[1:, :-1])
        quad = quad[keep]
        assert len(quad) > 100000, len(quad)
        me = b.mesh_from("TerrainFar", verts.tolist(), quad.tolist(), smooth=True)
        attr = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
        attr.data.foreach_set("color", np.concatenate([col.reshape(-1, 3), np.ones((ny * nx, 1))], -1).flatten())
        o = b.new_obj("TerrainFar", me, room)
        m = b.bpy.data.materials.new("TerrainFar"); m.use_nodes = True
        bs = m.node_tree.nodes["Principled BSDF"]
        bs.inputs["Roughness"].default_value = 0.95; bs.inputs["Specular IOR Level"].default_value = 0.0
        at = m.node_tree.nodes.new("ShaderNodeAttribute"); at.attribute_name = "Col"
        m.node_tree.links.new(at.outputs["Color"], bs.inputs["Base Color"])
        o.data.materials.append(m)
        b.hazify(m, float(os.environ.get("TERRAIN_HAZE_L", 50000.0)), cap=0.85)
        print(f"TerrainFar: {len(quad)} quads, Z {Z.min():.0f}..{Z.max():.0f} m")
        return o

    orig = b.build_terrain

    def build_terrain(room):
        orig(room)
        far_mesh(room)

    b.terrain_h, b.build_terrain, b.alps = terrain_h, build_terrain, lambda room, el: None
