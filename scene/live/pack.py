# Pack the live layers into the web/app build: one horizontal strip per sprite layer, base.jpg, meta.json + meta.js (sprite boxes/angles,
# pivots and plane homographies, dial and note geometry, ink multipliers), dial.js, font.js (Caveat), the app (index.html + app.js),
# a SAMPLE calendar.js (fake events; the macOS app/bridge replaces it with the user's calendar, nothing is fetched) and todos.js.
# usage: python3 pack.py spritedir outdir [moviedir]   (moviedir default: <spritedir>/../movie; its png8/frame_HHMM.png become the background,
#        crossfaded by the app with frames.json's blend table when every frame it names is there, else linearly between the frames present)
import base64, json, sys, os, shutil, numpy as np
from PIL import Image
d, o = sys.argv[1], sys.argv[2]; os.makedirs(f"{o}/sprites", exist_ok=True); HERE = os.path.dirname(os.path.abspath(__file__))
M, G = json.load(open(f"{d}/meta.json")), json.load(open(f"{d}/live_geo.json")); assert (M["W"], M["H"]) == (G["W"], G["H"])
Image.open(f"{d}/base.png").convert("RGB").save(f"{o}/sprites/base.jpg", quality=95)
def frames(kd, Mk, k, L):   # the strip frames; a --contrast-only set (meta "only") leaves the angles it did not render transparent
    if "only" not in Mk: return [np.asarray(Image.open(f"{kd}/{k}_{i:03d}.png")) for i in range(len(L["angles"]))]
    x0, y0, x1, y1 = L["box"]; got = {i: np.asarray(Image.open(f"{kd}/{k}_{i:03d}.png")) for i in Mk["only"][k]}
    shp = next(iter(got.values())).shape if got else (y1 - y0, x1 - x0, 4)
    print(f"WARNING {kd} {k}: contrast-only set, {len(L['angles']) - len(got)} of {len(L['angles'])} frames empty")
    return [got.get(i, np.zeros(shp, np.uint8)) for i in range(len(L["angles"]))]
for k, L in M["layers"].items():
    fr = frames(d, M, k, L)
    assert all(f.shape == fr[0].shape and f.shape[2] == 4 for f in fr), k
    Image.fromarray(np.concatenate(fr, axis=1)).save(f"{o}/sprites/{k}.png", optimize=True)
    L.update(G["layers"][k])
KD = os.path.join(os.path.dirname(os.path.abspath(d)), "sprites_k")   # light-key sprite sets (run.sh SPRITE_KEYS): same crops, other light
SK = [("1500", d)] + ([(k, f"{KD}/{k}") for k in sorted(os.listdir(KD))] if os.path.isdir(KD) else [])
if len(SK) > 1:   # strips as data-URL scripts: the app reads their pixels to blend two keys in linear light
    os.makedirs(f"{o}/sprites/keys", exist_ok=True)
    for kn, kd in SK:
        Mk = json.load(open(f"{kd}/meta.json"))
        for k, L in M["layers"].items():
            assert Mk["layers"][k]["box"] == L["box"] and Mk["layers"][k]["angles"] == L["angles"], f"key {kn} {k}: boxes/angles differ from 15:00"
            st = np.concatenate(frames(kd, Mk, k, L), axis=1); assert st.shape[2] == 4
            import io; b = io.BytesIO(); Image.fromarray(st).save(b, "PNG", optimize=True)
            open(f"{o}/sprites/keys/{kn}_{k}.js", "w").write(f"window.SPRITE_STRIPS['{kn}_{k}']='data:image/png;base64,{base64.b64encode(b.getvalue()).decode()}';\n")
    M["sprite_keys"] = sorted(({"name": kn, "t": int(kn[:2]) * 60 + int(kn[2:])} for kn, _ in SK), key=lambda x: x["t"])
    print("sprite light keys:", [x["name"] for x in M["sprite_keys"]])
M["dial"], M["notes"] = G["dial"], G["notes"]; M["notes"]["inkmul"] = json.load(open(f"{d}/notes_ink.json"))
shutil.copy(f"{d}/dial.js", f"{o}/sprites/dial.js")
font = base64.b64encode(open(os.path.join(os.path.dirname(HERE), "overlay", "Caveat.ttf"), "rb").read()).decode()
open(f"{o}/sprites/font.js", "w").write(f"window.CAVEAT_B64='{font}';\n")
shutil.copy(f"{HERE}/app.html", f"{o}/index.html"); shutil.copy(f"{HERE}/app.js", f"{o}/app.js"); shutil.copy(f"{HERE}/alive.js", f"{o}/alive.js"); shutil.copy(f"{HERE}/light.js", f"{o}/sprites/light.js")   # lightmaps.py; shutil.copy(f"{HERE}/player.html", f"{o}/fx.html")
MD = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.abspath(d)), "movie")
mv = sorted(f for f in os.listdir(f"{MD}/png8") if f.startswith("frame_") and f.endswith(".png")) if os.path.isdir(f"{MD}/png8") else []
MOVIE = None
if mv:
    os.makedirs(f"{o}/sprites/movie", exist_ok=True); fr = []
    for f in mv:
        n = f[6:10]; im = Image.open(f"{MD}/png8/{f}").convert("RGB"); assert im.size == (M["W"], M["H"]), (f, im.size)
        import io; b = io.BytesIO(); im.save(b, "JPEG", quality=95)
        open(f"{o}/sprites/movie/{n}.js", "w").write(f"window.MOVIE_FRAMES['{n}']='data:image/jpeg;base64,{base64.b64encode(b.getvalue()).decode()}';\n")
        fr.append({"name": n, "t": int(n[:2]) * 60 + int(n[2:])})
    J = json.load(open(f"{MD}/frames.json")); bl = J["blend"]; have = {x["name"] for x in fr}
    full = all(a.replace(":", "") in have and b.replace(":", "") in have for a, b, _ in bl.values()) and len(bl) == 1440
    MOVIE = {"frames": fr, "blend": bl if full else None}
    IK = json.load(open(f"{d}/notes_ink_movie.json")); used = have | ({x.replace(":", "") for v in bl.values() for x in v[:2]} if full else set())
    assert used <= set(IK), f"notes ink: no multiplier for movie frames {sorted(used - set(IK))} (rerun notes_ref.py with this movie)"
    if os.path.exists(f"{MD}/daylift.json"):   # gpurender/daylift.py brightened the room in these frames: the app lifts its own layers (hands, pendulum, sectors) by the same gain
        M["lift"] = json.load(open(f"{MD}/daylift.json")); assert set(M["lift"]) == have, "daylift.json is not from these frames"
    M["notes"]["inkkeys"] = {n: IK[n] for n in sorted(used)}
    print(f"movie: {len(fr)} frames from {MD}" + ("" if full else f" (blend table needs {len({x for v in bl.values() for x in v[:2]})}: linear crossfade between the {len(fr)} present)"))
open(f"{o}/sprites/movie.js", "w").write("window.MOVIE=" + json.dumps(MOVIE) + ";   // null: no movie, the static base frame\n")
json.dump(M, open(f"{o}/sprites/meta.json", "w"), indent=1)   # after the movie: notes.inkkeys
open(f"{o}/sprites/meta.js", "w").write("window.META=" + json.dumps(M) + ";\n")
src = open(os.path.join(os.path.dirname(os.path.dirname(HERE)), "web", "src", "ical.js")).read()   # the existing .ics parser: pure functions only (no fetch)
ics = src[src.index("function icsParse"):src.index("let icalTimer")]; assert "fetch" not in ics and "localStorage" not in ics
PAL = ["#c8553d", "#3c8dad", "#6a994e", "#7b3f8c", "#d4a03a", "#5b6abf"]   # sector colours for .ics events (in order of start); #7b3f8c replaced mauve #b07aa1 (0.137 from the v2 silvered dial vs 0.275, test_measure palette >= 0.12)
open(f"{o}/ics.js", "w").write("// .ics parser from web/src/ical.js (icsParse); used by app.js setCalendarICS(text). Nothing here downloads anything.\n"
                               f"const PAL={json.dumps(PAL)};\n" + ics)
CAL = [{"title": "Standup", "start": "09:30", "end": "09:45", "color": "#c8553d"}, {"title": "Lunch", "start": "12:30", "end": "13:30", "color": "#3c8dad"},
       {"title": "Review", "start": "16:00", "end": "17:00", "color": "#6a994e"}]
open(f"{o}/calendar.js", "w").write("// SAMPLE calendar (fake). The app writes the user's events here: HH:MM (today) or ISO date-times, colour #rrggbb.\n"
                                    "window.CALENDAR=" + json.dumps(CAL, indent=1) + ";\n")
open(f"{o}/todos.js", "w").write("// The to-dos on the cork-board notes, verbatim (never translated or restyled).\nwindow.TODOS="
                                 + json.dumps({f"Note_{i}": t for i, t in enumerate(G["notes"]["todo"])}, indent=1) + ";\n")
print("packed", list(M["layers"]), "->", o)
