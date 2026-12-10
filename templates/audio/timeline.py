"""The picture timeline, as the sound sees it: shots, crossfades, flashes and the story's event times.

Copy templates/audio/ to video_N/audio/. The shot plan is read from the export
(video_N/tmp/export/shots.json, written by export_server.mjs), so the sound always follows the picture.
Export first (SKILL.md Pipeline step 7) and re-export after any story change. Lock the picture timing, then add
the story's own event times to EVENTS (impacts, a snap, a door slam ...) in seconds, taken from the world's story
code, and read them in sfx.py as T.EVENTS["name"], so every sound lands on its frame.
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
VIDEO = os.path.dirname(HERE)  # video_N/
EXPORT_INDEX = os.path.join(VIDEO, "tmp", "export", "shots.json")
WORDS = os.path.join(VIDEO, "voice", "words.json")

FPS = 30
if not os.path.exists(EXPORT_INDEX):
    raise SystemExit(f"no export index at {EXPORT_INDEX}: run the export first (SKILL.md Pipeline step 7)")
_index = json.load(open(EXPORT_INDEX, encoding="utf-8"))
TOTAL = int(_index["total"])  # frames
DUR = TOTAL / FPS  # seconds: the length of every stem and of the mix
SHOTS = {s["id"]: (s["a"], s["b"]) for s in _index["shots"]}  # id -> (first frame, end frame)
XFADE = {s["id"]: s.get("xf", 0) for s in _index["shots"] if s.get("xf")}  # crossfade INTO a shot, frames
FLASHES = [f / FPS for f in _index.get("flash", [])]  # white-flash times (s)

# ---- story events: name -> time in seconds (or a list of times), e.g. {"impact": 12.40, "hits": [30.1, 30.6]}
EVENTS = {}


# ---- helpers for sfx.py / music.py


def fr(f):
    """frame -> seconds"""
    return f / FPS


def shot_t(shot_id):
    """(start, end) of a shot in seconds"""
    a, b = SHOTS[shot_id]
    return fr(a), fr(b)


def shot_at(t):
    """the shot on screen at time t (the last shot past the end)"""
    f = t * FPS
    for shot_id, (a, b) in SHOTS.items():
        if a <= f < b:
            return shot_id
    return list(SHOTS)[-1]


def cut_times():
    """start time of every shot after the first, with its crossfade length in seconds (0 = hard cut)"""
    ids = list(SHOTS)
    return [(fr(SHOTS[i][0]), XFADE.get(i, 0) / FPS) for i in ids[1:]]


def ease_out(u):
    """quartic ease-out of u in [0, 1] (fades, swells)"""
    u = min(1.0, max(0.0, u))
    return 1 - (1 - u) ** 4


def interp(points, x):
    """piecewise-linear value of [(x, y), ...] at x (an automation curve)"""
    return float(np.interp(x, [p[0] for p in points], [p[1] for p in points]))


def words(path=WORDS):
    """the voice's words.json (scripts/word_times.py): [{"word", "start", "end", ...}]"""
    return json.load(open(path, encoding="utf-8"))
