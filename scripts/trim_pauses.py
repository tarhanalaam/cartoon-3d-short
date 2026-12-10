"""Shorten the long pauses in a voice take (the story style has no transitional pauses).

usage: python scripts/trim_pauses.py in.wav out.wav [--keep T1,T2,...] [--max 0.35] [--to 0.28] [--db -40]

- A pause is a run of 10 ms windows quieter than --db. Every pause of --max seconds or more is
  shortened to --to seconds by cutting out its middle, joined with a 15 ms crossfade (inside silence,
  so it never clicks).
- --keep: times (s, in the input) inside pauses that must stay untouched (a deadpan beat).
- Silence at the very start is left alone; trailing silence is cut to half of --to, so the loop seam
  stays tight.
- Writes 16-bit PCM and prints every cut plus the new length.
"""
import argparse

import numpy as np
from scipy.io import wavfile

WINDOW_S = 0.01  # loudness window
CROSSFADE_S = 0.015  # join at each cut


def to_float(x):
    """Any PCM wav array -> float32 in -1..1 (scipy reads 24-bit as left-aligned int32)."""
    if x.dtype == np.uint8:
        return (x.astype(np.float32) - 128.0) / 128.0
    scale = {np.dtype(np.int16): 32768.0, np.dtype(np.int32): 2147483648.0}.get(x.dtype, 1.0)
    return x.astype(np.float32) / scale


def find_pauses(mono, sr, db):
    """[(start, end)] in samples of every run of quiet windows; a pause at the end runs to the last sample."""
    win = int(sr * WINDOW_S)
    n = len(mono) // win
    rms = np.sqrt((mono[: n * win].reshape(n, win) ** 2).mean(1) + 1e-12)
    quiet = 20 * np.log10(rms) < db
    pauses, start = [], None
    for i, q in enumerate(np.append(quiet, False)):  # the extra False closes a pause that runs to the end
        if q and start is None:
            start = i
        elif not q and start is not None:
            pauses.append((start * win, i * win))
            start = None
    if quiet[-1]:
        pauses[-1] = (pauses[-1][0], len(mono))
    return pauses


def join(segments, xf):
    """Concatenate segments with a linear crossfade of xf samples at each join."""
    out = segments[0]
    for seg in segments[1:]:
        if len(seg) == 0:
            continue
        k = min(xf, len(out), len(seg))
        ramp = np.linspace(0, 1, k, dtype=np.float32)
        if out.ndim > 1:
            ramp = ramp[:, None]
        out = np.concatenate([out[:-k], out[-k:] * (1 - ramp) + seg[:k] * ramp, seg[k:]])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inp")
    ap.add_argument("out")
    ap.add_argument("--keep", default="", help="comma-separated times (s) of pauses to keep")
    ap.add_argument("--max", type=float, default=0.35, help="shorten pauses at least this long (s)")
    ap.add_argument("--to", type=float, default=0.28, help="length a shortened pause keeps (s)")
    ap.add_argument("--db", type=float, default=-40, help="quiet threshold (dBFS)")
    args = ap.parse_args()
    if args.to >= args.max:  # a cut would run backwards and duplicate audio
        ap.error(f"--to ({args.to}) must be shorter than --max ({args.max})")

    sr, raw = wavfile.read(args.inp)
    x = to_float(raw)
    mono = x if x.ndim == 1 else x.mean(1)
    keep = [float(t) for t in args.keep.split(",") if t]
    half = int(args.to * sr / 2)

    segments, pos, removed = [], 0, 0
    for p0, p1 in find_pauses(mono, sr, args.db):
        length = (p1 - p0) / sr
        if p0 == 0 or length < args.max or any(p0 / sr <= t <= p1 / sr for t in keep):
            continue
        cut0 = p0 + half  # keep half of `to` after the speech ...
        cut1 = p1 - half if p1 < len(mono) else len(mono)  # ... and half before the next (none at the end)
        segments.append(x[pos:cut0])
        pos = cut1
        removed += cut1 - cut0
        print(f"pause {p0/sr:6.2f}-{p1/sr:6.2f} ({length:.2f}s) -> {args.to:.2f}s")
    segments.append(x[pos:])

    y = join(segments, int(sr * CROSSFADE_S))
    wavfile.write(args.out, sr, (np.clip(y, -1, 1) * 32767).astype(np.int16))
    print(f"in {len(x)/sr:.2f}s -> out {len(y)/sr:.2f}s (removed {removed/sr:.2f}s)")


if __name__ == "__main__":
    main()
