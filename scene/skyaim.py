"""Aim a Sky Texture node at the sun. Blender 5.3's SINGLE/MULTIPLE_SCATTERING skies read sun_elevation / sun_rotation and ignore sun_direction
(measured: the sky did not change with sun_direction; sun_rotation = azimuth clockwise from north, +Y)."""
import math


def aim(node, v):
    """v: unit vector towards the sun (build.sun_vec)."""
    el, az = math.asin(max(-1.0, min(1.0, v[2]))), math.atan2(v[0], v[1]) % (2 * math.pi)
    node.sun_direction = tuple(v); node.sun_elevation, node.sun_rotation = el, az
    assert abs(node.sun_elevation - el) < 1e-4 and abs(node.sun_rotation - az) < 1e-4, (el, az, node.sun_elevation, node.sun_rotation)
    return node
