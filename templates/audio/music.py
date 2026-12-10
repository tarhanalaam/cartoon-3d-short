"""The video's original score, composed in code and synthesized with instruments.py (no samples, no downloads).

Interface used by mix.py:
  SECTIONS          [(name, start s, end s)], sorted, the first at 0.0: music sections that follow the picture
                    (the level automation and the cue sheet use them)
  SILENT            optional set of section names with no music (they hold the previous level, e.g. a dropout)
  build() -> Band   every note placed on named tracks; Band.cues = [(time s, description)] for the cue sheet
  render(band, ref) the stereo music stem: per-track balance (TARGET), reverb sends, high-pass (the band is not changed)
This template is a small working example: a pad, a plucked bass, a glockenspiel motif and a light snare on a beat
grid whose bar count fits the film exactly, so the loop point lands on a bar line. Replace the score per video:
lock the beat grid to rhythmic on-screen action (footsteps, hammer blows) and follow the sections of the story.
"""
import numpy as np

import instruments as I
import timeline as T
from dsp import convolve_st, dbg, hp, integrated, make_ir, ns, pan, place, rng

N = ns(T.DUR)
BARS = max(1, round(T.DUR / 2.0))  # ~2 s bars (120 bpm in 4/4) ...
Q = T.DUR / (BARS * 4)             # ... stretched so the whole film is a whole number of bars (seamless loop)
F = I.m2f                          # midi note -> Hz

# where each section of the music sits; split it at the story's turns (hook, build-up, twist, payoff)
SECTIONS = [("main", 0.0, T.DUR)]
SILENT = set()  # sections with no music (their level holds the previous section's)

# chord name -> (bass midi, pad midis)
CHORDS = {"I": (46, [58, 62, 65]), "IV": (51, [58, 63, 67]), "V": (53, [57, 60, 65]), "vi": (55, [58, 62, 67])}
PROGRESSION = ["I", "V", "vi", "IV"]  # one chord per bar, repeating
MOTIF = [(0, 1, 70), (1, 0.5, 74), (1.5, 0.5, 77), (2, 2, 74)]  # (beat, length in beats, midi) in a bar

R = rng(7)  # reset by build(), so every build() places the same notes


def _r():
    """a fresh, reproducible random generator per note (drawn from R in build order)"""
    return rng(int(R.integers(1 << 30)))


class Band:
    """Named stereo tracks of the whole film, each with a reverb send, plus the cue list."""

    def __init__(self):
        self.tr = {}
        self.send = {}
        self.cues = []

    def track(self, name, send):
        if name not in self.tr:
            self.tr[name] = np.zeros((2, N))
            self.send[name] = send
        return self.tr[name]

    def add(self, name, x, t, p=0.0, g=1.0, send=0.15):
        """place sound x (mono, panned to p; or stereo) on track `name` at time t, gain g.
        `send` (reverb) is used only when this call creates the track."""
        buf = self.track(name, send)
        place(buf, pan(x, p) if np.ndim(x) == 1 else x, t, g)


def build():
    global R
    R = rng(7)
    b = Band()
    for name, send in [("pad", 0.25), ("bass", 0.10), ("glock", 0.22), ("snare", 0.13)]:
        b.track(name, send)
    for bar in range(BARS):
        t_bar = bar * 4 * Q
        bass, pad = CHORDS[PROGRESSION[bar % len(PROGRESSION)]]
        b.add("pad", I.pad([F(m) for m in pad], 4 * Q, 0.4, _r()), t_bar, 0.0)
        for beat in range(4):
            b.add("bass", I.pluck(F(bass if beat % 2 == 0 else bass + 7), 0.7, _r(), dur=Q * 0.9), t_bar + beat * Q, -0.1)
        if bar % 2 == 0:  # the motif every other bar leaves room for the voice
            for beat, length, m in MOTIF:
                b.add("glock", I.glock(F(m), 0.5, _r(), dur=length * Q * 2), t_bar + beat * Q, 0.25)
        for beat in (1, 3):
            b.add("snare", I.snare(0.35, _r()), t_bar + beat * Q, 0.05)
    b.cues.append((0.0, f"example score: {BARS} bars of {4 * Q:.2f} s, {PROGRESSION} looping"))
    return b


TARGET = {  # balance inside the band: each track's gated integrated loudness, LU relative to `ref`
    "pad": -4.0, "bass": -2.0, "glock": -5.0, "snare": -9.0,
}


def render(b, ref=-20.0):
    """Mix the tracks: each to ref + TARGET LUFS, dry + a shared hall reverb, 30 Hz high-pass.
    Returns (stereo stem, {track: (measured LUFS, target LUFS)})."""
    hall = make_ir(1.5, 7, pre=0.018, hf=1.4)
    dry = np.zeros((2, N))
    wet = np.zeros((2, N))
    levels = {}
    for name, x in b.tr.items():
        if not np.any(x):
            continue
        loud = integrated(x)
        target = ref + TARGET.get(name, -6)
        x = x * dbg(target - loud)
        levels[name] = (round(loud, 1), round(target, 1))
        dry += x
        wet += b.send[name] * x
    out = dry + 0.7 * convolve_st(wet.mean(0), hall)
    return hp(out, 30, 2), levels
