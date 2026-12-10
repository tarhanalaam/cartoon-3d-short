"""Every sound effect and ambience bed of the video as a cue list timed to the picture, rendered into one SFX stem.

Interface used by mix.py:
  cues() -> [Cue]           the cue list (deterministic: same seeds, same sounds)
  render(v_ref) -> (stem, cues)  every cue levelled against the voice, placed, plus a shared room reverb

Levels follow the standard mix: each EVENT has a "naive" level (LU relative to the voice stem, measured as the
event's max momentary loudness) and is placed SFX_DB = -6 dB under it. Ambience BEDS (integrated loudness) are
not reduced. Sounds come from sfx_gen.py (synthesized here, never downloaded).
This template is a small working example: an ambience bed, a whoosh into every crossfade and a hit on every
flash. Replace cues() per video with one cue per on-screen action (an event every second or so).
"""
import numpy as np

import sfx_gen as G
import timeline as T
from dsp import (bp, colored, convolve_st, dbg, fades, hp, integrated, lp, make_ir, momentary_max, ns, pan, place,
                 rng, smooth_noise, st, tt, widen)

N = ns(T.DUR)
SFX_DB = -6.0  # events sit this far under their naive level


class Cue:
    """One sound: gen() -> (samples, anchor s) is placed so its anchor lands on time t.

    naive  level in LU relative to the voice stem (events: max momentary; beds: integrated)
    kind   "event" (gets SFX_DB) or "bed"
    p      pan -1..1 (mono sounds); extra = dB offset (distance, intensity); lpf = low-pass Hz (distance), applied after levelling, so it lowers the level a little
    send   reverb send; cut = time (s) at which the sound is cut off with a short fade
    """

    def __init__(self, t, name, desc, gen, naive, kind="event", p=0.0, extra=0.0, lpf=None, send=0.12, cut=None):
        self.t, self.name, self.desc, self.gen, self.naive = t, name, desc, gen, naive
        self.kind, self.p, self.extra, self.lpf, self.send, self.cut = kind, p, extra, lpf, send, cut
        self.applied = naive + (SFX_DB if kind == "event" else 0.0) + extra
        self.measured = None  # filled by render()


def _ambience(dur, seed):
    """outdoor day bed: breeze, a distant water/traffic wash and a few birds"""
    def gen():
        r = rng(seed)
        n = ns(dur)
        x = G.breeze(dur, r, 1.0, 0.15, 850)
        x += st(bp(colored(n, r, 0.8), 180, 1800, 1) * 0.4 * (0.8 + 0.2 * smooth_noise(n, r, 0.3)))
        x += pan(G.bird_chirps(dur, r, 0.4, "sparrow") * 0.07, 0.5)
        return fades(x, 0.4, 0.6), 0.0
    return gen


def _flash_hit(seed):
    """the white flash: a rising whoosh into a low boom on the flash frame (anchor = the boom)"""
    def gen():
        r = rng(seed)
        dur, at = 0.75, 0.33  # the whoosh peaks at `at` s, where the boom starts: that is the anchor on the flash frame
        y = G.whoosh(dur, r, at, 500, 4200, 0.9, 0.09, 0.4)
        t = tt(dur)
        boom = np.where(t > at,  # a 62 Hz sine thump decaying over 0.12 s
                         np.exp(-(t - at) / 0.12) * np.sin(2 * np.pi * 62 * (t - at)), 0) * 0.8
        return widen(y + boom, r, 12, 0.9), at
    return gen


def _transition(dur, seed):
    """a whoosh that peaks in the middle of a crossfade (anchor = the peak)"""
    def gen():
        d = max(dur, 0.35)
        return G.whoosh(d, rng(seed), d / 2, 350, 2200, 0.8, 0.25, 0.15), d / 2
    return gen


def cues():
    C = [Cue(0.0, "amb", "day ambience bed", _ambience(T.DUR, 1), -30, "bed", send=0.0)]
    for k, (t, xf) in enumerate(T.cut_times()):
        if xf:
            C.append(Cue(t, f"whoosh{k}", "whoosh through the crossfade", _transition(xf + 0.3, 100 + k), -14, p=0.0))
    for k, t in enumerate(T.FLASHES):
        C.append(Cue(t, f"flash{k}", "flash hit", _flash_hit(200 + k), -8))
    return C


def render(v_ref, on_event=None):
    """v_ref = integrated loudness of the voice stem (stereo). Returns (stereo stem, cue list with measured levels).
    on_event(cue, x, t0) is called with every placed (dry) sound, for analysis."""
    C = cues()
    out = np.zeros((2, N))
    send = np.zeros(N)
    for c in C:
        x, anchor = c.gen()
        x = np.asarray(x, float)
        x = pan(x, c.p) if x.ndim == 1 else x
        if c.cut is not None:  # cut the tail at c.cut (film time)
            k = ns(c.cut - (c.t - anchor))
            if 0 < k < x.shape[1]:
                x = fades(x[:, :k], 0.0, 0.02)
        target = v_ref + c.applied
        loud = momentary_max(x) if c.kind == "event" else integrated(x)
        if np.isfinite(loud):
            x = x * dbg(target - loud)
        if c.lpf:
            x = lp(x, c.lpf, 1)
        c.measured = (momentary_max(x) if c.kind == "event" else integrated(x)) - v_ref
        t0 = c.t - anchor
        place(out, x, t0)
        if on_event:
            on_event(c, x, t0)
        if c.send > 0:
            mono = np.zeros((2, N))
            place(mono, c.send * x, t0)
            send += mono.mean(0)
    room = make_ir(1.1, 77, pre=0.01, hf=1.6, early=[(0.09, 0.45, -0.5), (0.14, 0.3, 0.6)])
    out += 0.55 * convolve_st(send, room)
    out = hp(out, 25, 2)
    end = ns(T.DUR - 0.12)  # the stem fades out over the last 0.12 s (loop point)
    out[:, end:] *= np.linspace(1, 0, N - end)[None, :] ** 2
    return out, C
