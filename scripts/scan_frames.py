"""Find the bad frames a viewer would notice, in a frames folder or a finished video.

usage: python scripts/scan_frames.py <video.mp4 | frames_dir> [--allow 120,121] [--expect N]

Checks every frame on a 36x64 grey copy:
  BLANK   luma std-dev < 6: a black, white or flat frame;
  STALE   (PNG folders) byte-identical to the previous PNG of the same shot folder: Blender's
          "shadow buffer full" re-emits the previous frame without any error;
  FROZEN  (videos) identical to the previous frame.
--allow   frame numbers to ignore (planned flashes, intended holds).
--expect  the frame count the video must have (the story's TOTAL). For a frames folder it counts every
          PNG, crossfade margins included, so use it on videos.

Exit code 1 when anything outside --allow is found; "SCAN FAILED" when nothing could be scanned,
so a wrong folder or an empty render never reads as "0 issues".
"""
import argparse
import glob
import hashlib
import os
import subprocess
import sys
import threading

import numpy as np

W, H = 36, 64  # the grey copy every check runs on
BLANK_STD = 6  # luma std-dev (0-255) below which a frame counts as blank


def scan_pngs(folder, allow):
    """Return (frame count, issues) for every PNG under folder (temp files of a running render skipped)."""
    from PIL import Image
    files = sorted(p for p in glob.glob(os.path.join(folder, "**", "*.png"), recursive=True)
                   if os.path.splitext(os.path.basename(p))[0].isdigit())  # frames only: no _tmp, cards or debug PNGs
    issues = []
    prev_hash = prev_dir = None
    for path in files:
        digest = hashlib.md5(open(path, "rb").read()).hexdigest()
        folder_of = os.path.dirname(path)
        f = int(os.path.splitext(os.path.basename(path))[0])
        grey = np.asarray(Image.open(path).convert("L").resize((W, H)), np.float32)
        if f not in allow:
            if grey.std() < BLANK_STD:
                issues.append(("BLANK", path, round(float(grey.std()), 2)))
            if digest == prev_hash and folder_of == prev_dir:
                issues.append(("STALE", path, "identical to previous"))
        prev_hash, prev_dir = digest, folder_of
    return len(files), issues


def scan_video(src, allow):
    """Return (frame count, issues) for a video, streamed frame by frame through ffmpeg."""
    proc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", src, "-vf", f"scale={W}:{H},format=gray",
                             "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    # drain stderr on a thread: a corrupt video can fill the pipe and deadlock ffmpeg while we read stdout
    err_chunks = []
    drain = threading.Thread(target=lambda: err_chunks.append(proc.stderr.read()), daemon=True)
    drain.start()
    issues, prev, f = [], None, 0
    while True:
        buf = proc.stdout.read(W * H)
        if len(buf) < W * H:
            break
        grey = np.frombuffer(buf, np.uint8).astype(np.float32)
        if f not in allow:
            if grey.std() < BLANK_STD:
                issues.append(("BLANK", f, round(float(grey.std()), 2)))
            if prev is not None and np.array_equal(grey, prev):
                issues.append(("FROZEN", f, "identical to previous"))
        prev, f = grey, f + 1
    drain.join()
    err = b"".join(err_chunks).decode(errors="replace").strip()
    if proc.wait() != 0:
        sys.exit(f"SCAN FAILED: ffmpeg could not decode {src}: {err[-400:]}")
    return f, issues


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", help="a video file or a folder of frame PNGs")
    ap.add_argument("--allow", default="", help="comma-separated frame numbers to ignore")
    ap.add_argument("--expect", type=int, help="the frame count the video must have")
    args = ap.parse_args()
    allow = {int(x) for x in args.allow.split(",") if x}

    if not os.path.exists(args.src):
        sys.exit(f"SCAN FAILED: {args.src} does not exist")
    scan = scan_pngs if os.path.isdir(args.src) else scan_video
    count, issues = scan(args.src, allow)
    if count == 0:
        sys.exit(f"SCAN FAILED: no frames found in {args.src}")

    for issue in issues:
        print(*issue)
    print(f"{count} frames scanned, {len(issues)} issues")
    if args.expect is not None and count != args.expect:
        print(f"FRAME COUNT {count} != expected {args.expect}")
        issues.append(("COUNT",))
    sys.exit(1 if issues else 0)


if __name__ == "__main__":
    main()
