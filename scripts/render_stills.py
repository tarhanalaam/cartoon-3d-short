"""Export some shots and render Blender stills of chosen frames: look checks and quick drafts.

usage: python scripts/render_stills.py video_N <world> 5:240,262,280 6:290,305 ... [--scale 0.35] [--samples 12]
                                   [--out video_N/tmp/stills] [--no-export]

1. Re-exports the listed shots once: node models/<world>/export/export_server.mjs
   models/<world>/exportable.ts video_N/tmp/export <ids>  (skip with --no-export).
2. Renders each shot's frames with models/<world>/bl/render_shot.py on video_N/tmp/world.blend
   (OpenGL backend) into <out>/<shot>/<f:05d>.png.
Only the useful Blender lines are printed (frames, retries, warnings, errors).
A 0.25-0.35 draft takes under 1 s a frame; 0.5 with 16 samples is look-check quality.
"""
import argparse
import os
import re
import subprocess

from common import BLENDER, GPU_BACKEND, ROOT, node_env, node_exe

SHOW = re.compile(r"FRAME|RETRY|STILL|rror|Traceback|WARNING|FAILED|line \d+|skipped|SHOT_DONE")
HIDE = re.compile(r"Glare|exporting on port")


def filtered(proc):
    """Print the lines worth seeing from a running process."""
    for line in proc.stdout:
        line = line.rstrip()
        if SHOW.search(line) and not HIDE.search(line):
            print(line, flush=True)
    return proc.wait()


def parse_spec(spec):
    """'5:240,262' -> (5, '240,262')"""
    shot, frames = spec.split(":")
    return int(shot), frames


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", help="video_N")
    ap.add_argument("world", help="the world's folder name under models/")
    ap.add_argument("specs", nargs="+", help="shot:frame,frame,... (one per shot)")
    ap.add_argument("--scale", default="0.35")
    ap.add_argument("--samples", default="12")
    ap.add_argument("--out", help="stills folder (default video_N/tmp/stills)")
    ap.add_argument("--no-export", action="store_true", help="use the existing export")
    args = ap.parse_args()

    specs = [parse_spec(s) for arg in args.specs for s in arg.split()]  # also accepts one quoted "5:1 6:2" arg
    tmp = f"{args.video}/tmp"
    export = f"{tmp}/export"
    out = os.path.abspath(args.out) if args.out else f"{tmp}/stills"  # Blender runs from the root (cwd=ROOT)
    world = f"models/{args.world}"
    popen = dict(cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                 encoding="utf-8", errors="replace")

    if not args.no_export:
        ids = ",".join(str(shot) for shot, _ in specs)
        proc = subprocess.Popen([node_exe(), f"{world}/export/export_server.mjs", f"{world}/exportable.ts", export, ids],
                                env=node_env(), **popen)
        for line in proc.stdout:  # the exporter's own messages, minus the per-shot noise
            if not HIDE.search(line) and not line.startswith("shot"):
                print(line.rstrip(), flush=True)
        if proc.wait() != 0:
            raise SystemExit("export failed")

    failed = []
    for shot, frames in specs:
        code = filtered(subprocess.Popen([BLENDER, "-b", "--gpu-backend", GPU_BACKEND, f"{tmp}/world.blend",
                                   "-P", f"{world}/bl/render_shot.py", "--",
                                   export, str(shot), out, frames, args.scale, args.samples], **popen))
        if code != 0:
            failed.append(shot)
    if failed:  # a bad set name, frames outside the shot, a traceback: don't report success
        raise SystemExit(f"Blender failed on shots {failed}")


if __name__ == "__main__":
    main()
