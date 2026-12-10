"""Join the Blender shot PNGs into one film: crossfades, white flashes, one h264 encode.

usage: python scripts/assemble_film.py <export_dir> <frames_dir> <out.h264> [--patch shot:frame=from,to,t ...]

Inputs:
  <export_dir>/shots.json   the export index: {"total", "shots": [{"id", "a", "b", "xf"}], "flash": [frames]}
  <frames_dir>/<shot>/<f:05d>.png   the frames render_shot.py wrote

Crossfades follow the export's rule: shot n is rendered over [a - xf(n)/2, b + xf(n+1)/2), and inside the
overlap of a crossfade INTO shot n the new shot fades in linearly. Each flash frame F is followed by
a 4-frame white fade (1, .75, .45, .2).

The output is raw Annex-B h264 (crf 15, 30 fps) with the BT.709 matrix and tags: untagged BT.601 made
players shift the reds. Composite the captions and mux the sound with the command in SKILL.md "Captions and final encode".

--patch replaces a bad frame with a dissolve of two good frames of the same shot, e.g. when the lens
passed inside a wall:  --patch 16:893=892,895,0.333
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image

FLASH_WEIGHTS = [1.0, 0.75, 0.45, 0.2]  # white mix of the flash frame and the 3 after it
PROGRESS_EVERY = 150  # frames


def parse_patch(spec):
    """'16:893=892,895,0.333' -> ((16, 893), (892, 895, 0.333))"""
    key, value = spec.split("=")
    shot, frame = key.split(":")
    a, b, t = value.split(",")
    return (int(shot), int(frame)), (int(a), int(b), float(t))


def shot_ranges(shots):
    """[(shot, first, end)]: the frames each shot covers, crossfade margins included (end exclusive)."""
    ranges = []
    for k, s in enumerate(shots):
        nxt = shots[k + 1] if k + 1 < len(shots) else None
        tail = (nxt["xf"] + 1) // 2 if nxt else 0
        ranges.append((s, s["a"] - s["xf"] // 2, s["b"] + tail))
    return ranges


def layers(f, ranges):
    """[(shot id, weight)] that make up output frame f."""
    active = [(s, f0, f1) for s, f0, f1 in ranges if f0 <= f < f1]
    if not active:
        sys.exit(f"frame {f}: no shot covers it (gap between shots?)")
    if len(active) > 2:
        sys.exit(f"frame {f}: {len(active)} shots overlap: a shot is shorter than its crossfades "
                 f"({[s['id'] for s, _, _ in active]}); shorten XFADE or lengthen the shot")
    if len(active) == 1:
        return [(active[0][0]["id"], 1.0)]
    (old, _, _), (new, _, _) = active  # a crossfade into `new`
    x = new["xf"]
    t = (f - (new["a"] - x // 2) + 0.5) / x  # sample at the frame's centre: never exactly 0 or 1
    return [(old["id"], 1 - t), (new["id"], t)]


def flash_map(flash_frames):
    """{frame: white weight} for every flash; overlapping flashes keep the stronger weight."""
    out = {}
    for start in flash_frames:
        for k, w in enumerate(FLASH_WEIGHTS):
            out[start + k] = max(out.get(start + k, 0.0), w)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("export_dir")
    ap.add_argument("frames_dir")
    ap.add_argument("out")
    ap.add_argument("--patch", action="append", default=[], metavar="SHOT:F=A,B,T")
    args = ap.parse_args()

    patches = dict(parse_patch(p) for p in args.patch)
    index = json.load(open(os.path.join(args.export_dir, "shots.json")))
    shots, total = index["shots"], index["total"]
    flash = flash_map(index.get("flash", []))
    ranges = shot_ranges(shots)

    def png(shot, f):
        path = os.path.join(args.frames_dir, str(shot), "%05d.png" % f)
        if not os.path.exists(path):
            sys.exit(f"missing frame: shot {shot} frame {f} ({path})")
        return np.asarray(Image.open(path).convert("RGB"), np.float32)

    def frame(shot, f):
        if (shot, f) in patches:
            a, b, t = patches[(shot, f)]
            return png(shot, a) * (1 - t) + png(shot, b) * t
        return png(shot, f)

    # every PNG the film needs, checked up front: a gap found mid-encode would leave a truncated .h264
    need = set()
    for f in range(total):
        for shot, _ in layers(f, ranges):
            a, b, _t = patches.get((shot, f), (f, f, 0))
            need |= {(shot, a), (shot, b)}
    gaps = sorted(k for k in need if not os.path.exists(os.path.join(args.frames_dir, str(k[0]), "%05d.png" % k[1])))
    if gaps:
        sys.exit(f"{len(gaps)} missing frames (shot, frame), first: {gaps[:12]}")

    h, w = png(shots[0]["id"], shots[0]["a"]).shape[:2]
    ffmpeg = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "30", "-i", "-",
        # the matrix in the scaler AND the tags in setparams: the -color_* flags alone left trc/primaries unknown
        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,"
               "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv",
        "-c:v", "libx264", "-crf", "15", "-r", "30", "-f", "h264", args.out,
    ], stdin=subprocess.PIPE)

    try:
        for f in range(total):
            acc = sum(frame(shot, f) * weight for shot, weight in layers(f, ranges))
            if f in flash:
                acc = acc + (255.0 - acc) * flash[f]
            ffmpeg.stdin.write(np.clip(acc + 0.5, 0, 255).astype(np.uint8).tobytes())
            if f % PROGRESS_EVERY == 0:
                print("frame", f, "/", total, flush=True)
    except BaseException:  # an unreadable PNG, Ctrl+C, ...: stop ffmpeg and delete the partial file
        ffmpeg.kill()
        ffmpeg.wait()
        if os.path.exists(args.out):
            os.remove(args.out)
        raise

    ffmpeg.stdin.close()
    if ffmpeg.wait() != 0:  # never leave a truncated file that looks finished
        if os.path.exists(args.out):
            os.remove(args.out)
        sys.exit("ffmpeg failed")
    print("WROTE", args.out, total, "frames")


if __name__ == "__main__":
    main()
