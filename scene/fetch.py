"""Fetch CC0 Poly Haven assets by id into scene/cache/. Stdlib only (prepare_clock needs bpy).

Draft copies from a local seed folder when present (2k files), otherwise downloads 1k.
Final downloads 4k. A fresh machine needs network access to api.polyhaven.com / dl.polyhaven.org.
"""
import json, os, shutil, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")
SEED = os.environ.get("SEED_DIR", "/tmp/claude-0/s/219103107253/scratchpad/farm3d/assets")
API = "https://api.polyhaven.com/files/"
UA = {"User-Agent": "scene-layout/1"}


def _get(url, dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return dest
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, open(dest + ".part", "wb") as f:
        shutil.copyfileobj(r, f)
    os.replace(dest + ".part", dest)
    return dest


def _files(asset_id):
    with urllib.request.urlopen(urllib.request.Request(API + asset_id, headers=UA), timeout=60) as r:
        return json.load(r)


def _seeded(kind, asset_id, quality):
    return quality == "draft" and os.path.isdir(os.path.join(SEED, kind, asset_id))


def fetch_model(asset_id, quality="draft"):
    """Path of the .blend; its textures sit in <dir>/textures (relative paths kept)."""
    d = os.path.join(CACHE, "models", asset_id)
    if _seeded("models", asset_id, quality):
        if not os.path.isdir(d):
            shutil.copytree(os.path.join(SEED, "models", asset_id), d)
        return os.path.join(d, asset_id + ".blend")
    res = "1k" if quality == "draft" else "4k"
    out = os.path.join(d, f"{asset_id}_{res}.blend")
    if not os.path.exists(out):
        b = _files(asset_id)["blend"][res]["blend"]
        _get(b["url"], out)
        for rel, inc in b.get("include", {}).items():
            _get(inc["url"], os.path.join(d, rel))
    return out


def fetch_texture(asset_id, quality="draft", cap=None):
    """{'Diffuse','Rough','nor_gl'[,'Displacement' final]} -> file paths."""
    d = os.path.join(CACHE, "textures", asset_id)
    res = "1k" if quality == "draft" else (cap or "4k")   # cap: e.g. "8k" for hero ground scans in final
    if _seeded("textures", asset_id, quality):
        os.makedirs(d, exist_ok=True)
        for f in os.listdir(os.path.join(SEED, "textures", asset_id)):
            if not os.path.exists(os.path.join(d, f)):
                shutil.copy(os.path.join(SEED, "textures", asset_id, f), d)
        res = "2k"
    maps = ["Diffuse", "Rough", "nor_gl"] + (["Displacement"] if quality == "final" else [])
    out, info = {}, None
    for m in maps:
        fn = os.path.join(d, f"{asset_id}_{m}_{res}.jpg")
        if not os.path.exists(fn):
            info = info or _files(asset_id)
            ent = info[m][res]
            ent = ent.get("jpg") or ent.get("png")
            fn = os.path.join(d, f"{asset_id}_{m}_{res}." + ent["url"].rsplit(".", 1)[1])
            _get(ent["url"], fn)
        out[m] = fn
    return out


def prepare_clock(quality="draft"):
    """Copy committed assets/clock.blend into cache/clock, re-pointing its textures (formerly
    absolute paths) at the cached Poly Haven vintage_grandfather_clock_01 textures, relative."""
    import bpy
    cid = "vintage_grandfather_clock_01"
    tex_dir = os.path.join(os.path.dirname(fetch_model(cid, quality)), "textures")
    dst = os.path.join(CACHE, "clock", f"clock_{quality}.blend")
    if os.path.exists(dst):
        return dst
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=os.path.join(HERE, "assets", "clock.blend"))
    have = {f.rsplit("_", 1)[0]: f for f in os.listdir(tex_dir)}
    for im in bpy.data.images:
        stem = os.path.basename(im.filepath).rsplit("_", 1)[0]
        if stem in have:
            im.filepath = bpy.path.relpath(os.path.join(tex_dir, have[stem]), start=os.path.dirname(dst))
            im.reload()
    bpy.ops.wm.save_as_mainfile(filepath=dst, relative_remap=True)
    return dst
