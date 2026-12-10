"""Find scene changes, including dissolves and whip pans that a plain cut detector misses, and motion-blurred frames.

Usage:  python scene_changes.py <video>

How it works (on frames shrunk to 72x128):
  - Each frame's colours are counted in a 64-bin histogram (4 levels per channel).
  - A frame is compared with the frame 8 steps earlier, so a dissolve or whip spread over several
    frames still adds up to one big difference. A scene change is a local peak above 0.28 (0 = same
    colours, 1 = no colour in common) within +-12 frames.
  - A frame is "motion blurred" when its sharpness (mean absolute Laplacian) is under 45 % of the
    video's median: whip pans and fast moves.
Prints the shot lengths, the change times, the blurred share, and the changes per 10 s.
"""
import argparse

import numpy as np

from video_io import FPS, luma, read_frames

W, H = 72, 128        # analysis size
LAG = 8               # compare frame i with frame i - LAG
PEAK_MIN = 0.28       # histogram distance that counts as a scene change
PEAK_WINDOW = 12      # a peak must be the largest within +-this many frames
BLUR_RATIO = 0.45     # sharper than this x the median = not blurred
BIN_SECONDS = 10      # size of the time bins in the summary


def colour_histograms(frames):
    """64-bin colour histogram per frame (4 levels per R, G, B), normalised to sum 1."""
    q = (frames // 64).astype(np.int32)                  # 0..3 per channel
    bins = q[..., 0] * 16 + q[..., 1] * 4 + q[..., 2]     # 0..63
    hist = np.stack([np.bincount(b.ravel(), minlength=64) for b in bins]).astype(np.float32)
    return hist / hist.sum(1, keepdims=True)


def sharpness(frames):
    """Mean absolute Laplacian of the luma per frame: low = blurred."""
    g = luma(frames)
    lap = 4 * g[:, 1:-1, 1:-1] - g[:, :-2, 1:-1] - g[:, 2:, 1:-1] - g[:, 1:-1, :-2] - g[:, 1:-1, 2:]
    return np.abs(lap).mean((1, 2))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    args = ap.parse_args()

    frames = read_frames(args.video, W, H, fps=FPS)  # resample so frame numbers / FPS are seconds
    n = len(frames)

    # distance between frame i and frame i - LAG (half the L1 distance of the histograms: 0..1)
    hist = colour_histograms(frames)
    dist = np.zeros(n)
    dist[LAG:] = 0.5 * np.abs(hist[LAG:] - hist[:-LAG]).sum(1)
    peaks = []
    for i in range(LAG, n):
        window = dist[max(0, i - PEAK_WINDOW):i + PEAK_WINDOW + 1]
        is_peak = dist[i] > PEAK_MIN and dist[i] == window.max()
        if is_peak and (not peaks or i - peaks[-1] > PEAK_WINDOW):  # a flat-topped peak counts once
            peaks.append(i)

    lap = sharpness(frames)
    blurred = lap < BLUR_RATIO * np.median(lap)

    times = [p / FPS for p in peaks]
    shots = np.diff([0] + times + [n / FPS])  # shot lengths in seconds
    print(f"scene changes {len(peaks)} in {n / FPS:.1f}s -> mean shot {shots.mean():.2f}s, "
          f"median {np.median(shots):.2f}s, longest {shots.max():.2f}s")
    print("times:", " ".join(f"{t:.1f}" for t in times))
    print(f"motion-blurred frames (whips/fast moves): {blurred.sum()} = {100 * blurred.mean():.1f}%")

    step = BIN_SECONDS * FPS
    for start in range(0, n, step):
        count = sum(1 for p in peaks if start <= p < start + step)
        print(f"  {start / FPS:4.0f}-{min(n, start + step) / FPS:4.0f}s: {count} changes")


if __name__ == "__main__":
    main()
