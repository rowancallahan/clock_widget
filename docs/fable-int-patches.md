# Interior Fable patches for files it does not own

## pencils.py `cone_shape` overhanging lip (NOT applied, NOT tested)
The cone radius reaches ~1.19×R6 at the facet centres while the hex body is 0.87×R6 at its flats, so the sharpened
cone overhangs the body. Clamp the returned radius to 0.99× the hex boundary at each angle, as props2 did for BookPencil:

    hexr = np.cos(np.pi / 6) / np.cos((th + PHASE) % (np.pi / 3) - np.pi / 6)   # hex boundary / R6; PHASE = the body sweep's hex orientation
    return np.maximum(np.minimum(r, 0.99 * hexr[None, :]), 0.0011 / R6)

PHASE must be read off the body sweep (flat-up vs corner-up) and checked in a close crop; the pencils are approved, so this was not applied blind.
