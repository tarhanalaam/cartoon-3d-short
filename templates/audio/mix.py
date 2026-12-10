"""Final mix: voice (gain only) + score (ducked under speech, levelled per section against the voice) + SFX stem.

usage: python video_N/audio/mix.py
       picture-only test mix: NO_VOICE=1 python video_N/audio/mix.py   (PowerShell: $env:NO_VOICE=1; python video_N/audio/mix.py)
needs: video_N/tmp/export/shots.json (the export) and, unless NO_VOICE, voice/voice.wav + voice/words.json

- Voice:  video_N/voice/voice.wav (48 kHz), gain only: no EQ, compression or pitch.
- Music:  music.py, ducked DUCK_DB while words.json says someone speaks, then each section set MUSIC_UNDER_VOICE
          LU under the voice (18-21 LU under keeps speech clear), plus optional RIDES.
- SFX:    sfx.py, every event levelled against the voice.
- Master: gain to TARGET_LUFS integrated, own 4x-oversampled look-ahead limiter to CEIL_DBTP, exactly the film's
          length (timeline.DUR), 48 kHz stereo 24-bit.
Writes into this folder: mix.wav, stem_voice/music/sfx.wav (at mix gain, before the limiter) and cues.md (every
SFX event, the music map and a loudness report). Rendered stems are cached in _cache/, keyed on a hash of the
sound sources + words.json + the export index, so any timing change re-renders and a crash never costs a full render.
Older stems of the same name are deleted when a new one is written.
In NO_VOICE mode the music is levelled against a nominal VOICE_NOMINAL voice.
"""
import argparse
import hashlib
import json
import os
import subprocess
import time

import numpy as np

if __name__ == "__main__":  # no options, only -h: checked before the setup below loads the export, so asking
    # for help never runs (and overwrites) the mix
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()

from scipy import ndimage, signal

import timeline as T
from dsp import SR, dbg, fades, integrated, lra, momentary, ns, read_wav, short_term, st, true_peak, write_wav

HERE = os.path.dirname(os.path.abspath(__file__))
VIDEO = T.VIDEO
CACHE = os.path.join(HERE, "_cache")
N = ns(T.DUR)

TARGET_LUFS = -15.0
CEIL_DBTP = -1.2          # limiter ceiling: platform spec -1 dBTP, plus a 0.2 dB margin
DUCK_DB = -6.0            # music dip while the voice speaks (keyed on words.json, not on the audio)
NO_VOICE = os.environ.get("NO_VOICE") == "1"
VOICE_NOMINAL = -20.0     # LUFS stand-in for the voice in NO_VOICE mode
MUSIC_REF = -20.0         # LUFS the score is rendered at (music.render ref); part of the music cache key

# music level per music.SECTIONS name, LU relative to the voice in that section (after ducking); others use the default
MUSIC_UNDER_VOICE_DEFAULT = -19.5
MUSIC_UNDER_VOICE = {}    # e.g. {"hook": -18.5, "explain": -21.0}

# music rides (start s, end s, dB): keep quiet sentence-final words on top; the music blooms again in the gap after
RIDES = []                # e.g. [(3.65, 4.30, -3.0)]

SOURCES = ("timeline.py", "music.py", "instruments.py", "sfx.py", "sfx_gen.py", "dsp.py")


def log(*a):
    print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)


# ================================================================ cache
def source_hash(extra=""):
    """hash of every file that shapes the stems, so any timing or sound change invalidates the cache"""
    h = hashlib.sha1(extra.encode())
    for path in [os.path.join(HERE, f) for f in SOURCES] + [T.WORDS, T.EXPORT_INDEX]:
        if os.path.exists(path):
            h.update(open(path, "rb").read())
    return h.hexdigest()[:12]


def cached(name, fn, extra="", meta=None):
    """fn() through the cache: _cache/<name>_<hash>.npy (float32, so a cold and a warm run mix the same numbers).
    `meta` (a dict) is saved next to it as json on a miss and filled back from it on a hit."""
    os.makedirs(CACHE, exist_ok=True)
    key = f"{name}_{source_hash(extra)}"
    path, mpath = os.path.join(CACHE, key + ".npy"), os.path.join(CACHE, key + ".json")
    if os.path.exists(path):
        log("cache hit", name)
        if meta is not None and os.path.exists(mpath):
            meta.update(json.load(open(mpath, encoding="utf-8")))
        return np.load(path).astype(np.float64)
    x = np.asarray(fn(), np.float32)
    for old in os.listdir(CACHE):  # drop the stems of earlier timings
        if old.startswith(name + "_") and not old.startswith(key):
            os.remove(os.path.join(CACHE, old))
    np.save(path, x)
    if meta is not None:
        json.dump(meta, open(mpath, "w", encoding="utf-8"))
    return x.astype(np.float64)


# ================================================================ voice
def load_voice():
    if NO_VOICE:
        return np.zeros((2, N))
    x, sr = read_wav(os.path.join(VIDEO, "voice", "voice.wav"))
    assert sr == SR, f"voice.wav must be {SR} Hz, not {sr}"
    mono = x[0] if x.shape[0] == 1 else x.mean(0)
    if abs(len(mono) / SR - T.DUR) > 0.1:
        log(f"WARNING: voice.wav is {len(mono) / SR:.2f} s, the film {T.DUR:.2f} s: the voice is {'cut' if len(mono) / SR > T.DUR else 'padded'}")
    out = np.zeros(N)
    out[: min(N, len(mono))] = mono[:N]
    return st(out)


def word_span(w):
    """(start, end) of a words.json entry"""
    return float(w["start"]), float(w["end"])


def speech_spans(words, merge=0.3):
    """words merged into spans of continuous speech (gaps under `merge` s are bridged)"""
    spans = []
    for w in words:
        s, e = word_span(w)
        if spans and s - spans[-1][1] < merge:
            spans[-1][1] = max(spans[-1][1], e)
        else:
            spans.append([s, e])
    return spans


def duck_db(spans, depth=DUCK_DB, pre=0.08, post=0.12, att=0.07, rel=0.45):
    """per-sample music gain in dB: `depth` while speaking (from pre before to post after), attack/release smoothed"""
    ctrl = 1000  # control rate (Hz)
    nc = int(T.DUR * ctrl) + 2
    speaking = np.zeros(nc)
    for s, e in spans:
        speaking[max(0, int((s - pre) * ctrl)): int((e + post) * ctrl)] = 1.0
    ka, kr = 1 - np.exp(-1 / (att * ctrl)), 1 - np.exp(-1 / (rel * ctrl))
    env, e = np.zeros(nc), 0.0
    for i in range(nc):
        e += (speaking[i] - e) * (ka if speaking[i] > e else kr)
        env[i] = e
    return np.interp(np.arange(N) / SR, np.arange(nc) / ctrl, depth * env)


# ================================================================ music level automation
def section_db(m_ducked, v, sections, silent):
    """per-sample music gain (dB) that puts each section MUSIC_UNDER_VOICE LU under the voice, + the RIDES.
    Steps are smoothed over 0.4 s, except at flashes (a hard switch while the music is cut).
    `sections` are (name, start s, end s), sorted, the first starting at 0."""
    assert sections and sections[0][1] == 0.0, "music.SECTIONS must start at 0.0"
    assert all(a <= b for (_, a, _), (_, b, _) in zip(sections, sections[1:])), "music.SECTIONS must be sorted by start"
    gains, last = {}, 0.0
    for name, a, b in sections:
        if name in silent:  # no music here: hold the previous level so its tail decays naturally
            gains[name] = last
            continue
        seg = slice(ns(a), ns(b))
        lm = integrated(m_ducked[:, seg])
        lv = VOICE_NOMINAL if NO_VOICE else integrated(v[:, seg])
        if not np.isfinite(lv):  # no speech in this section: level against the whole voice
            lv = VOICE_NOMINAL if NO_VOICE else integrated(v)
        gains[name] = (lv + MUSIC_UNDER_VOICE.get(name, MUSIC_UNDER_VOICE_DEFAULT) - lm) if np.isfinite(lm) else last
        last = gains[name]
    t = np.arange(N) / SR
    curve = np.zeros(N)
    for name, a, _b in sections:
        curve[t >= a] = gains[name]
    smooth = ndimage.uniform_filter1d(curve, ns(0.4), mode="nearest")
    hard = np.zeros(N, bool)
    for tf in T.FLASHES:
        hard[max(0, ns(tf - 0.25)): ns(tf + 0.25)] = True
    curve = np.where(hard, curve, smooth)
    for a, b, db in RIDES:
        d = np.zeros(N)
        d[ns(a): ns(b)] = db
        curve += ndimage.uniform_filter1d(d, ns(0.06), mode="nearest")
    return curve, gains


# ================================================================ limiter
def limiter(x, ceil_db=CEIL_DBTP, look=0.003, rel=0.08):
    """True-peak limiter: 4x-oversampled peak detection, look-ahead minimum, one-pole release, centred smoothing.
    Returns (limited signal, gain curve)."""
    c = dbg(ceil_db)
    n = x.shape[1]
    up = np.abs(signal.resample_poly(x, 4, 1, axis=-1)).max(0)
    pk = np.pad(up, (0, max(0, 4 * n - len(up))))[: 4 * n].reshape(n, 4).max(1)
    gr = np.minimum(1.0, c / np.maximum(pk, 1e-12))
    la = max(1, ns(look))
    g1 = ndimage.minimum_filter1d(gr, 2 * la + 1, mode="nearest")
    g2 = g1.copy()
    idx = np.flatnonzero(g1 < 1.0)
    if len(idx):  # the release runs only over clusters of reduced samples (elsewhere the gain is 1)
        kr = 1 - np.exp(-1 / (rel * SR))
        gap = ns(rel * 8)
        brk = np.flatnonzero(np.diff(idx) > gap)
        starts = np.concatenate([[idx[0]], idx[brk + 1]])
        ends = np.concatenate([idx[brk], [idx[-1]]])
        for a, b in zip(starts, ends):
            e = min(n, b + gap)
            seg = g1[a:e]
            out = np.empty(len(seg))
            g = 1.0
            for k in range(len(seg)):
                g = min(seg[k], g + (1 - g) * kr)
                out[k] = g
            g2[a:e] = out
    g3 = np.minimum(ndimage.uniform_filter1d(g2, 2 * la + 1, mode="nearest"), 1.0)
    return x * g3[None, :], g3


# ================================================================ report
def lufs(x):
    v = integrated(x)
    return v if np.isfinite(v) else -99.0


def section_table(v, m, s, words):
    """per shot: integrated voice / music / sfx / bed, the margin voice - bed, and the median and 10th percentile
    of the 400 ms momentary margin over windows centred on spoken words"""
    mv, mb = momentary(v), momentary(m + s)
    tc = np.arange(len(mv)) * 0.01 + 0.2  # centre of each 400 ms window
    speaking = np.zeros(len(tc), bool)
    for w in words:
        s_, e_ = word_span(w)
        speaking |= (tc >= s_ + 0.03) & (tc <= e_ - 0.03)
    speaking &= mv > lufs(v) - 10
    rows = []
    for shot_id in T.SHOTS:
        a, b = T.shot_t(shot_id)
        seg = slice(ns(a), ns(b))
        lv, lm, ls, lb = lufs(v[:, seg]), lufs(m[:, seg]), lufs(s[:, seg]), lufs(m[:, seg] + s[:, seg])
        k = speaking & (tc >= a) & (tc < b) & np.isfinite(mb) & (mb > -70)
        p10 = float(np.percentile(mv[k] - mb[k], 10)) if k.sum() > 5 else float("nan")
        med = float(np.median(mv[k] - mb[k])) if k.sum() > 5 else float("nan")
        rows.append((f"shot {shot_id}", a, b, lv, lm, ls, lb, lv - lb, p10, med))
    return rows


def ffmpeg_ebur(path):
    """ffmpeg's EBU R128 summary of a file, as a cross-check of our own meter"""
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=300)
        txt = r.stderr
        i = txt.rfind("Summary:")
        if i < 0:
            return txt[-1500:]
        out = []
        for line in txt[i:].splitlines():
            if line.strip():
                out.append(line.rstrip())
            if line.strip().startswith("Peak:"):
                break
        return "\n".join(out)
    except Exception as e:
        return f"ffmpeg check failed: {e}"


def write_cues(cue_list, band, sections, stats, rows, ebur, v_ref, gain, SFX_DB):
    """cues.md: files, master loudness, voice-on-top table, music map, every SFX event"""
    v_mix = v_ref + gain
    L = []
    w = L.append
    w(f"# {os.path.basename(VIDEO)} - soundtrack cue sheet")
    w("")
    w("All sound is original: synthesized in numpy/scipy by `sfx_gen.py` / `instruments.py`, placed by `sfx.py` / "
      "`music.py`, mixed by `mix.py`. Voice = `voice/voice.wav`, gain only.")
    w("")
    w("## Files")
    w("| file | content |")
    w("|---|---|")
    w(f"| `mix.wav` | final mix, 48 kHz, stereo, 24-bit, {N:,} samples = {T.DUR:.3f} s |")
    w("| `stem_voice.wav` / `stem_music.wav` / `stem_sfx.wav` | stems at mix gain (they sum to the mix before the limiter) |")
    w("")
    w("## Master loudness (own BS.1770-4 meter)")
    w(f"- Integrated **{stats['I']:.1f} LUFS**, true peak **{stats['TP']:.1f} dBTP**, LRA {stats['LRA']:.1f} LU, "
      f"max momentary {stats['Mmax']:.1f} LUFS, max short-term {stats['Smax']:.1f} LUFS")
    w(f"- Stems: voice {stats['voice_I']:.1f} LUFS, music {stats['music_I']:.1f} LUFS, sfx {stats['sfx_I']:.1f} LUFS "
      f"(master gain {gain:+.2f} dB on every stem)")
    gr = stats["gr"]
    w(f"- Limiter (4x oversampled look-ahead, ceiling {CEIL_DBTP} dBTP): max gain reduction {gr['max']:.2f} dB, "
      f"active (>0.1 dB) on {gr['pct_over_0_1']:.2f} % of samples, >0.5 dB on {gr['pct_over_0_5']:.2f} %")
    w("")
    w("ffmpeg ebur128 cross-check:")
    w("```")
    w(ebur)
    w("```")
    w("")
    w("## Voice on top: per-shot loudness (LUFS, integrated per stem, at mix gain)")
    w("bed = music + sfx. margin = voice - bed over the shot. speech median / p10 = median and 10th percentile of the "
      "400 ms momentary margin over windows centred on spoken words.")
    w("")
    w("| shot | time s | voice | music | sfx | bed | margin LU | speech median LU | speech p10 LU |")
    w("|---|---|---|---|---|---|---|---|---|")
    f = lambda x: "-" if x <= -98 else f"{x:.1f}"
    for r in rows:
        w(f"| {r[0]} | {r[1]:.2f}-{r[2]:.2f} | {f(r[3])} | {f(r[4])} | {f(r[5])} | {f(r[6])} | {r[7]:.1f} | {r[9]:.1f} | {r[8]:.1f} |")
    w("")
    w("## Music map")
    w("Sections: " + ", ".join(f"{n} {a:.2f}-{b:.2f} s" for n, a, b in sections) +
      f". Each sits {MUSIC_UNDER_VOICE_DEFAULT:+.1f} LU (or its MUSIC_UNDER_VOICE value) under the voice after a "
      f"{DUCK_DB:+.0f} dB speech duck. Applied section gains (dB): " +
      ", ".join(f"{k} {v:+.1f}" for k, v in stats["sec_gains"].items()) + ".")
    if RIDES:
        w("Rides (music only, dB): " + ", ".join(f"{a:.2f}-{b:.2f} s {db:+.1f}" for a, b, db in RIDES) + ".")
    w("")
    w("| time s | frame | music |")
    w("|---|---|---|")
    for t, d in sorted(band.cues):
        w(f"| {t:.2f} | {int(round(t * T.FPS))} | {d} |")
    w("")
    w("## SFX events")
    w(f"Every EVENT has a naive level (LU vs the voice stem, as its max momentary loudness); applied = naive {SFX_DB:+.0f} dB + "
      f"offsets. BEDS are integrated loudness, not reduced. 'mix LUFS' = the event's level in the final mix "
      f"(voice stem = {v_mix:.1f} LUFS integrated).")
    w("")
    w("| # | time s | frame | cue | what | naive LU | applied LU | mix LUFS | pan |")
    w("|---|---|---|---|---|---|---|---|---|")
    for i, c in enumerate(sorted(cue_list, key=lambda c: (c.t, c.name))):
        kind = " (bed, integrated)" if c.kind == "bed" else ""
        meas = c.measured if c.measured is not None else c.applied
        w(f"| {i + 1} | {c.t:.3f} | {c.t * T.FPS:.1f} | {c.name}{kind} | {c.desc} | {c.naive:+.0f} | {c.applied:+.1f} | "
          f"{v_mix + meas:.1f} | {c.p:+.2f} |")
    w("")
    open(os.path.join(HERE, "cues.md"), "w", encoding="utf-8").write("\n".join(L))


# ================================================================ main
def main():
    import music
    import sfx

    t_start = time.time()
    words = [] if NO_VOICE else T.words()
    v = load_voice()
    v_ref = VOICE_NOMINAL if NO_VOICE else integrated(v)
    if NO_VOICE:
        log("NO_VOICE mode: picture-only test mix")
    log(f"voice: {v_ref:.2f} LUFS (as stereo), TP {true_peak(v):.2f} dBTP")

    # ---- music: render, duck under speech, level per section, fade the last 30 ms
    band = music.build()
    m_raw = cached("music_raw", lambda: music.render(band, ref=MUSIC_REF)[0], extra=f"{MUSIC_REF}")
    log("music rendered", f"{lufs(m_raw):.2f} LUFS raw")
    m_ducked = m_raw * dbg(duck_db(speech_spans(words)))[None, :]
    curve, sec_gains = section_db(m_ducked, v, music.SECTIONS, getattr(music, "SILENT", set()))
    m = m_ducked * dbg(curve)[None, :]
    end = ns(T.DUR - 0.03)
    m[:, end:] *= np.linspace(1, 0, N - end)[None, :]

    # ---- sfx (on a cache hit the cue list is rebuilt, it is deterministic, and its measured levels come from the cache)
    holder, measured = {}, {}

    def render_sfx():
        out, cue_list = sfx.render(v_ref)
        holder["cues"] = cue_list
        measured.update({str(i): c.measured for i, c in enumerate(cue_list)})
        return out
    s = cached("sfx", render_sfx, extra=f"{v_ref:.2f}", meta=measured)
    cue_list = holder.get("cues")
    if cue_list is None:
        cue_list = sfx.cues()
        for i, c in enumerate(cue_list):
            c.measured = measured.get(str(i))
    log("sfx rendered", f"{lufs(s):.2f} LUFS")

    # ---- master: find the gain that lands TARGET_LUFS after the limiter
    mix0 = v + m + s
    gain = TARGET_LUFS - lufs(mix0)
    for it in range(5):
        y, g3 = limiter(mix0 * dbg(gain))
        loud = lufs(y)
        log(f"master iter {it}: gain {gain:+.2f} dB -> {loud:.2f} LUFS, TP {true_peak(y):.2f} dBTP, "
            f"max GR {-20 * np.log10(g3.min()):.2f} dB")
        if abs(loud - TARGET_LUFS) < 0.02:
            break
        gain += TARGET_LUFS - loud
    y = fades(y, 0.0, 0.03)
    assert y.shape == (2, N)
    gv, gm, gs = v * dbg(gain), m * dbg(gain), s * dbg(gain)
    write_wav(os.path.join(HERE, "mix.wav"), y)
    write_wav(os.path.join(HERE, "stem_voice.wav"), gv)
    write_wav(os.path.join(HERE, "stem_music.wav"), gm)
    write_wav(os.path.join(HERE, "stem_sfx.wav"), gs)
    log("wrote mix + stems")

    # ---- measure and report
    grdb = -20 * np.log10(g3)
    stats = dict(I=lufs(y), TP=true_peak(y), LRA=lra(y), Mmax=float(np.max(momentary(y))),
                 Smax=float(np.max(short_term(y))), voice_I=lufs(gv), music_I=lufs(gm), sfx_I=lufs(gs),
                 gr=dict(max=float(grdb.max()), pct_over_0_5=float((grdb > 0.5).mean() * 100),
                         pct_over_0_1=float((grdb > 0.1).mean() * 100)),
                 sec_gains=sec_gains)
    rows = section_table(gv, gm, gs, words)
    ebur = ffmpeg_ebur(os.path.join(HERE, "mix.wav"))
    log(json.dumps({k: round(x, 2) for k, x in stats.items() if isinstance(x, float)}))
    for r in rows:
        log(f"{r[0]:<9} voice {r[3]:6.1f}  music {r[4]:6.1f}  sfx {r[5]:6.1f}  bed {r[6]:6.1f}  "
            f"margin {r[7]:5.1f}  speech med {r[9]:5.1f} p10 {r[8]:5.1f}")
    print(ebur)
    write_cues(cue_list, band, music.SECTIONS, stats, rows, ebur, v_ref, gain, sfx.SFX_DB)
    log(f"done in {time.time() - t_start:.0f} s")


if __name__ == "__main__":
    main()
