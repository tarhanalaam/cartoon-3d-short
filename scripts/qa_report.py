"""Frame-by-frame QA of a finished vertical short (every frame at 30 fps).

usage: python scripts/qa_report.py <video.mp4> <out_dir> [shots.json]

Reports (printed and written to out_dir/report.md):
  SPECS      size, frame rate, frame count, duration, audio streams
  LOUDNESS   integrated loudness, loudness range and true peak (EBU R128)
  SILENCES   gaps quieter than -45 dB for 0.3 s or more
  FRAMES     black frames, unplanned white frames, frozen spans of 12+ frames
  POPS       unplanned frame-difference spikes (> 3x the local median)
  MOTION     mean frame difference and the share of held frames
  PER SHOT   median luma mean / std / p2 / p98 and saturation of each shot
It also saves out_dir/perframe.npz (the per-frame numbers) and 2 s contact sheets
out_dir/sheet_NNNN.jpg (10x6 frames, frame numbers burned in for the reviewer only).

shots.json (optional; story_shots.py writes it) tells planned events apart from faults:
  {"shots": [{"id", "a", "b"}], "xfade": [[a, b]], "flash": [a, b], "planned": [[a, b]]}
The export index (video_N/tmp/export/shots.json) works too: its crossfades and flashes are derived.
"""
import argparse
import json
import os
import subprocess

import numpy as np
from PIL import Image, ImageDraw

from common import read_frames

W, H = 180, 320  # analysis size
SHEET_W, SHEET_H, SHEET_COLS, SHEET_ROWS = 108, 192, 10, 6  # one sheet = 60 frames = 2 s
REC709 = np.array([0.2126, 0.7152, 0.0722], np.float32)


def run(*cmd):
    # ffmpeg prints paths as UTF-8; Windows' default cp1252 decoding would crash on names like ş or ğ
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def load_plan(path):
    """(shots, planned frame set) from a QA shots.json or an export index."""
    if not path:
        return [], set()
    meta = json.load(open(path))
    shots = meta.get("shots", [])
    if shots and "xf" in shots[0]:  # export index: derive the crossfade windows and flashes
        xfade = [[s["a"] - s["xf"] // 2, s["a"] + s["xf"] // 2] for s in shots if s["xf"]]
        spans = xfade + [[f, f + 4] for f in meta.get("flash", [])]
    else:
        spans = meta.get("xfade", []) + meta.get("planned", []) + ([meta["flash"]] if "flash" in meta else [])
    planned = set()
    for a, b in spans:
        planned.update(range(a - 1, b + 1))
    for s in shots:  # every cut is a planned jump
        planned.update((s["a"] - 1, s["a"]))
    return shots, planned


def specs_and_sound(video):
    """Report lines for the stream specs, loudness and silences."""
    probe = json.loads(run("ffprobe", "-v", "error", "-show_entries",
                           "stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames,sample_rate,channels"
                           ":format=duration", "-of", "json", video).stdout)
    v = next(s for s in probe["streams"] if s["codec_type"] == "video")
    audio = [s for s in probe["streams"] if s["codec_type"] == "audio"]
    lines = [f"SPECS {v['width']}x{v['height']} {v['r_frame_rate']} fps, {v.get('nb_frames')} frames, "
             f"{float(probe['format']['duration']):.3f} s; audio: "
             + (", ".join(f"{s['codec_name']} {s['sample_rate']} Hz {s['channels']}ch" for s in audio)
                if audio else "NONE")]
    if audio:
        log = run("ffmpeg", "-i", video, "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-").stderr
        summary = log[log.rfind("Summary:"):]
        values = [l.strip() for l in summary.splitlines() if l.strip().startswith(("I:", "LRA:", "Peak:"))]
        lines.append("LOUDNESS " + " | ".join(values))
        log = run("ffmpeg", "-i", video, "-map", "0:a:0", "-af", "silencedetect=n=-45dB:d=0.3",
                  "-f", "null", "-").stderr
        lines.append("SILENCES " + ("; ".join(l.split("] ")[-1] for l in log.splitlines() if "silence_" in l)
                                    or "none"))
    return lines


def frame_stats(frames):
    """Per-frame luma mean/std/p2/p98 and mean saturation (pixels darker than 6 % count as grey)."""
    n = len(frames)
    f32 = frames.astype(np.float32) / 255
    luma = (f32 @ REC709).reshape(n, -1)
    mx, mn = f32.max(-1), f32.min(-1)
    sat = np.where(mx > 0.06, (mx - mn) / np.maximum(mx, 1e-6), 0)
    return {"mean": luma.mean(1), "std": luma.std(1), "p2": np.percentile(luma, 2, 1),
            "p98": np.percentile(luma, 98, 1), "sat": sat.reshape(n, -1).mean(1)}


def frame_faults(frames, stats, planned):
    """Report lines for black/white/frozen frames, pops and overall motion. Returns (lines, diff)."""
    n = len(frames)
    diff = np.abs(np.diff(frames.astype(np.int16), axis=0)).mean(axis=(1, 2, 3))  # diff[i] = frame i -> i+1
    local = np.array([np.median(diff[max(0, i - 8):i + 9]) for i in range(len(diff))])
    pops = [i + 1 for i in range(len(diff)) if diff[i] > 3 * local[i] + 1.0 and (i + 1) not in planned]
    black = [i for i in range(n) if stats["mean"][i] < 0.04]
    white = [i for i in range(n) if stats["mean"][i] > 0.93 and i not in planned]
    frozen, start = [], None
    for i in range(len(diff)):
        if diff[i] < 0.02:
            start = i if start is None else start
        else:
            if start is not None and i - start >= 12:
                frozen.append((start, i))
            start = None
    if start is not None and len(diff) - start >= 12:  # a freeze that runs to the last frame
        frozen.append((start, len(diff)))
    held = diff < 0.3
    return [
        f"FRAMES {n}; black {black[:20]}; unplanned white {white[:20]}; frozen spans >=12f {frozen[:20]}",
        f"POPS (unplanned frame-diff spikes > 3x local median): {pops[:40]}",
        f"MOTION mean diff {diff.mean():.2f}; frames with diff<0.3 (held): {int(held.sum())} ({held.mean() * 100:.0f}%)",
    ], diff


def per_shot(stats, shots, n):
    lines = ["\nPER SHOT  (luma mean / std / p2 / p98 / saturation mean, medians over the shot)"]
    for s in shots or [{"id": 0, "a": 0, "b": n}]:
        a, b = s["a"], min(s["b"], n)
        if a < b:
            lines.append(f"  shot {s['id']:>2} f{a}-{b - 1}: "
                         + " / ".join(f"{np.median(stats[k][a:b]):.3f}" for k in ("mean", "std", "p2", "p98", "sat")))
    return lines


def contact_sheets(frames, out):
    per = SHEET_COLS * SHEET_ROWS
    for k in range(0, len(frames), per):
        sheet = Image.new("RGB", (SHEET_W * SHEET_COLS, SHEET_H * SHEET_ROWS), "black")
        draw = ImageDraw.Draw(sheet)
        for j in range(min(per, len(frames) - k)):
            x, y = (j % SHEET_COLS) * SHEET_W, (j // SHEET_COLS) * SHEET_H
            sheet.paste(Image.fromarray(frames[k + j]).resize((SHEET_W, SHEET_H)), (x, y))
            draw.rectangle([x, y, x + 34, y + 12], fill="black")
            draw.text((x + 2, y + 1), str(k + j), fill="yellow")
        sheet.save(os.path.join(out, f"sheet_{k:04d}.jpg"), quality=85)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("out")
    ap.add_argument("shots", nargs="?", help="shots.json with the planned cuts, crossfades and flashes")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    shots, planned = load_plan(args.shots)
    report = specs_and_sound(args.video)
    frames = read_frames(args.video, W, H, scale_flags="area")
    stats = frame_stats(frames)
    lines, diff = frame_faults(frames, stats, planned)
    report += lines + per_shot(stats, shots, len(frames))
    np.savez(os.path.join(args.out, "perframe.npz"), diff=diff, **stats)
    contact_sheets(frames, args.out)

    text = "\n".join(report)
    open(os.path.join(args.out, "report.md"), "w", encoding="utf-8").write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
