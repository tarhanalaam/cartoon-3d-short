"""Study a reference short: word-timed transcript, camera motion, dissolves and labelled frame sheets.

usage: python scripts/study_reference.py <ref.mp4> <out_dir> [--step 5] [--no-words]

Writes into out_dir:
  transcript.json    [{"word", "start", "end"}] (faster-whisper medium.en, pieces of <= 10 s cut at quiet frames)
  motion.csv         every --step frames: zoom %, dx, dy (px of a 108x192 copy), mean abs diff, mean RGB
  dissolves.csv      first/last frame of each dissolve (a frame that is a blend of its neighbours)
  sheets/s_NNNN.jpg  a frame every --step (6 per second at 5), 6x4 per sheet, labelled "f<frame> <t>"
The caption band (70-83 % of the height) is masked out of the motion and dissolve maths.
Reference material is private study: keep the output in the video's tmp, never publish it.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

from common import FPS, SR, frame_rms, read_audio, read_frames, transcribe_pieces

W, H = 108, 192  # motion / dissolve analysis size
CAPTION_BAND = (0.70, 0.83)  # fraction of the height covered by burned-in captions
ZOOMS = [0.94, 0.96, 0.97, 0.98, 0.99, 0.995, 1.0, 1.005, 1.01, 1.02, 1.03, 1.04, 1.06]  # scales tried per step
DISSOLVE_K = 4  # compare a frame with the frames 4 before and 4 after
SHEET_TW, SHEET_TH, SHEET_COLS, SHEET_ROWS = 180, 320, 6, 4


# ---------------------------------------------------------------- transcript

def transcript(ref, out):
    """Write transcript.json: pieces of <= 10 s, each cut at the quietest 25 ms between +6 s and +10 s."""
    audio = read_audio(ref)
    win = 400
    rms = frame_rms(audio, win)
    cuts = [0]
    while len(audio) - cuts[-1] > 10 * SR:
        s = cuts[-1] // win + int(6 * SR / win)
        e = cuts[-1] // win + int(10 * SR / win)
        cuts.append((s + int(np.argmin(rms[s:e]))) * win)
    cuts.append(len(audio))
    words = [{k: w[k] for k in ("word", "start", "end")} for w in transcribe_pieces(audio, cuts)]
    (out / "transcript.json").write_text(json.dumps(words, indent=0))
    print("transcript:", len(words), "words")


# ---------------------------------------------------------------- motion and dissolves

def caption_mask():
    mask = np.ones((H, W), bool)
    mask[int(CAPTION_BAND[0] * H):int(CAPTION_BAND[1] * H)] = False
    return mask


def estimate_motion(x, y, err):
    """Best (error, zoom, dx, dy) that maps frame x onto frame y: each zoom tried, shift by phase correlation."""
    best = (1e9, 1, 0, 0)
    for s in ZOOMS:
        z = ndimage.affine_transform(x, np.eye(2) / s, offset=(np.array(x.shape) / 2) * (1 - 1 / s),
                                     order=1, mode="nearest")
        cross = np.fft.fft2(z - z.mean()).conj() * np.fft.fft2(y - y.mean())
        cross /= np.abs(cross) + 1e-6
        corr = np.real(np.fft.ifft2(cross))
        dy, dx = np.unravel_index(np.argmax(corr), corr.shape)
        dy -= H if dy > H // 2 else 0  # wrap to signed shifts
        dx -= W if dx > W // 2 else 0
        e = err(ndimage.shift(z, (dy, dx), order=1, mode="nearest"), y)
        if e < best[0]:
            best = (e, s, dx, dy)
    return best


def find_dissolves(grey, mask, err):
    """[(first, last)] runs of >= 2 frames that are blends of the frames K before and after."""
    runs, cur = [], None
    for i in range(DISSOLVE_K, len(grey) - DISSOLVE_K):
        a, b, c = grey[i - DISSOLVE_K], grey[i], grey[i + DISSOLVE_K]
        # best blend weight t for b = a + (c - a) * t (least squares), clamped to 0..1
        t = np.clip(((b - a) * (c - a))[mask].sum() / max(((c - a) ** 2)[mask].sum(), 1e-6), 0, 1)
        blend = err(a, c) > 10 and err(a + (c - a) * t, b) < 0.6 * min(err(a, b), err(c, b))
        if blend and cur is None:
            cur = i
        if not blend and cur is not None:
            if i - cur >= 2:
                runs.append((cur, i - 1))
            cur = None
    if cur is not None and len(grey) - DISSOLVE_K - cur >= 2:  # still dissolving at the end of the clip
        runs.append((cur, len(grey) - DISSOLVE_K - 1))
    return runs


def motion_and_dissolves(ref, out, step):
    grey = read_frames(ref, W, H, "gray").astype(np.float32)
    rgb = read_frames(ref, 36, 64).astype(np.float32)
    mask = caption_mask()
    err = lambda x, y: np.abs(x - y)[mask].mean()

    with open(out / "motion.csv", "w", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(["frame", "t", "zoom_pct", "dx", "dy", "diff", "R", "G", "B"])
        for i in range(0, len(grey) - step, step):
            _, s, dx, dy = estimate_motion(grey[i], grey[i + step], err)
            colour = rgb[i].mean((0, 1))
            wr.writerow([i, round(i / FPS, 2), round((s - 1) * 100, 1), dx, dy,
                         round(err(grey[i], grey[i + step]), 1), *[int(v) for v in colour]])

    runs = find_dissolves(grey, mask, err)
    with open(out / "dissolves.csv", "w", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(["first", "last", "t0", "t1"])
        for f0, f1 in runs:
            wr.writerow([f0, f1, round(f0 / FPS, 2), round(f1 / FPS, 2)])
    print("dissolves:", runs)


# ---------------------------------------------------------------- sheets

def frame_sheets(ref, out, step):
    frames = read_frames(ref, SHEET_TW, SHEET_TH)
    try:
        font = ImageFont.truetype("arialbd.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    picks = list(range(0, len(frames), step))
    per = SHEET_COLS * SHEET_ROWS
    for k in range(0, len(picks), per):
        sheet = Image.new("RGB", (SHEET_TW * SHEET_COLS, SHEET_TH * SHEET_ROWS), "black")
        draw = ImageDraw.Draw(sheet)
        for j, f in enumerate(picks[k:k + per]):
            x, y = (j % SHEET_COLS) * SHEET_TW, (j // SHEET_COLS) * SHEET_TH
            sheet.paste(Image.fromarray(frames[f]), (x, y))
            draw.rectangle([x, y, x + 112, y + 22], fill=(0, 0, 0))
            draw.text((x + 3, y + 1), f"f{f} {f / FPS:.2f}", fill=(255, 255, 0), font=font)
        sheet.save(out / "sheets" / f"s_{picks[k]:04d}.jpg", quality=85)
    print("sheets:", (len(picks) + per - 1) // per)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref")
    ap.add_argument("out")
    ap.add_argument("--step", type=int, default=5, help="frames between motion samples and sheet frames")
    ap.add_argument("--no-words", action="store_true", help="skip the transcript")
    args = ap.parse_args()
    out = Path(args.out)
    (out / "sheets").mkdir(parents=True, exist_ok=True)

    if not args.no_words:
        transcript(args.ref, out)
    motion_and_dissolves(args.ref, out, args.step)
    frame_sheets(args.ref, out, args.step)


if __name__ == "__main__":
    main()
