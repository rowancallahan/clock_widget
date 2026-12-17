"""Load and validate ~/Clock/today.json (format: docs/today-json.md). Fails with an assert on anything unexpected."""
import json, os, datetime, re
DEFAULT = os.path.expanduser("~/Clock/today.json")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$"); HM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
MAX_EVENTS, MAX_TODOS, MAX_TODO_CHARS = 12, 10, 28

def hm(s): return int(s[:2]) + int(s[3:]) / 60

def load(path=DEFAULT):
    d = json.load(open(path)); validate(d); return d

def validate(d):
    assert set(d) == {"date", "events", "todos"}, sorted(d)
    datetime.date.fromisoformat(d["date"])
    assert isinstance(d["events"], list) and len(d["events"]) <= MAX_EVENTS
    for e in d["events"]:
        assert set(e) == {"start", "end", "title", "color"}, e
        assert HM.match(e["start"]) and HM.match(e["end"]) and hm(e["start"]) < hm(e["end"]), e   # no events across midnight
        assert HEX.match(e["color"]) and isinstance(e["title"], str), e
    assert isinstance(d["todos"], list) and len(d["todos"]) <= MAX_TODOS
    assert all(isinstance(t, str) and 0 < len(t) <= MAX_TODO_CHARS and "\n" not in t for t in d["todos"]), d["todos"]

def rgb(hexstr): return [int(hexstr[i:i + 2], 16) for i in (1, 3, 5)]

def sectors(d, now_hour):
    """12-hour dial placement: before noon show AM events, from noon show PM events. Returns [(deg0, deg1, srgb 0-255)],
    degrees clockwise from 12 o'clock. Events that straddle noon are clipped to the half being shown."""
    h0 = 12.0 if now_hour >= 12 else 0.0; out = []
    for e in d["events"]:
        s, t = max(hm(e["start"]), h0), min(hm(e["end"]), h0 + 12)
        if s < t: out.append(((s - h0) * 30.0, (t - h0) * 30.0, rgb(e["color"])))
    return out

def note_split(d, notes=("Note_0", "Note_1"), per_note=5):
    """to-dos 0..4 on the first note, 5..9 on the second."""
    return {n: d["todos"][i * per_note:(i + 1) * per_note] for i, n in enumerate(notes)}
