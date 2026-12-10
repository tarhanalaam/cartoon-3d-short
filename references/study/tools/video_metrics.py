"""Pacing and picture statistics of one video: hard cuts, shot lengths, still spans, and per-5-second
motion, brightness, contrast and saturation.

Usage:  python video_metrics.py <video>

How it works (on frames shrunk to 72x128, luma 0..255):
  - motion  = mean absolute luma change from the previous frame;
  - hard cut = motion above 18 and above 3x the local median (+-8 frames). Dissolves and whips are
    not found here: use scene_changes.py for those;
  - still span = 6 or more frames in a row with motion under 0.6 (a frozen camera and cast).
Per 5 s bin it prints: start (s), median motion, cuts, mean luma, contrast (luma std), saturation (0..1),
and the share of dark (luma < 40) and bright (luma > 215) pixels.
"""
import argparse

import numpy as np

from video_io import FPS, luma, read_frames

W, H = 72, 128        # analysis size
CUT_MIN = 18          # motion that can be a cut ...
CUT_RATIO = 3         # ... if it is also this many times the local median
CUT_WINDOW = 8        # local median over +-this many frames
STILL_MAX = 0.6       # motion under this = a still frame
STILL_RUN = 6         # report still spans at least this long (frames)
BIN_SECONDS = 5       # size of the time bins
DARK, BRIGHT = 40, 215


def still_runs(still):
    """(first frame, length) of every run of True at least STILL_RUN long."""
    runs, length = [], 0
    for i, s in enumerate(list(still) + [False]):  # the extra False closes a run that reaches the end
        if s:
            length += 1
        else:
            if length >= STILL_RUN:
                runs.append((i - length, length))
            length = 0
    return runs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    args = ap.parse_args()

    frames = read_frames(args.video, W, H, fps=FPS).astype(np.float32)  # resample so frame numbers / FPS are seconds
    n = len(frames)
    g = luma(frames)

    # motion[i] = change from frame i to frame i + 1
    motion = np.abs(np.diff(g, axis=0)).mean((1, 2))
    cuts = [i + 1 for i in range(len(motion))
            if motion[i] > CUT_MIN and motion[i] > CUT_RATIO * np.median(motion[max(0, i - CUT_WINDOW):i + CUT_WINDOW])]
    shots = np.diff([0] + cuts + [n]) / FPS

    # saturation per pixel: (max - min) / max of R, G, B
    hi, lo = frames.max(3), frames.min(3)
    sat = np.where(hi > 0, (hi - lo) / np.maximum(hi, 1), 0)

    print(f"{n} f = {n / FPS:.1f}s, cuts {len(cuts)}, shots {len(shots)}, mean shot {shots.mean():.2f}s, "
          f"median {np.median(shots):.2f}s, longest {shots.max():.2f}s, median motion {np.median(motion):.2f}")
    print("cut times:", " ".join(f"{c / FPS:.1f}" for c in cuts))
    runs = still_runs(motion < STILL_MAX)
    print(f"still runs >={STILL_RUN}f (start s, frames):", " ".join(f"{s / FPS:.1f}:{l}" for s, l in runs) or "none")

    print("5s bins: t  motion  cuts  luma  contrast  sat  dark%  bright%")
    step = BIN_SECONDS * FPS
    for start in range(0, n, step):
        part = slice(start, min(n, start + step))
        gg = g[part]
        n_cuts = sum(1 for c in cuts if start <= c < start + step)
        print(f" {start / FPS:4.0f}  {np.median(motion[start:start + step]):5.2f}  {n_cuts:3d}  {gg.mean():5.1f}  "
              f"{gg.std((1, 2)).mean():5.1f}  {sat[part].mean():.2f}  {(gg < DARK).mean() * 100:4.1f}  "
              f"{(gg > BRIGHT).mean() * 100:4.1f}")


if __name__ == "__main__":
    main()
