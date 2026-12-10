"""Render every exported shot with Blender, in film order, one Blender at a time; resumes and self-heals.

usage: python scripts/render_shots.py video_N <world> [--out DIR] [--scale 1.0] [--samples 32] [--shots 3,4] [--max-min 9]

Runs models/<world>/bl/render_shot.py on video_N/tmp/world.blend for each shot of video_N/tmp/export
(OpenGL backend; Metal on macOS), writing DIR/<shot>/<f:05d>.png (default DIR = video_N/tmp/frames).
  - Existing PNGs are skipped, so a killed or crashed run just resumes.
  - A Blender that crashes mid-shot is relaunched until every frame exists (up to 40 launches a shot).
  - Frames that render_shot.py reports as "STILL <BLANK|STALE> after 3 renders" are deleted and redone
    (up to 12 a shot).
  - --max-min N (or env MAXMIN=N) stops after N minutes and prints the progress; run it again to continue. Run it in the
    foreground in such chunks: background jobs die when the session closes.
Each shot's Blender log goes to DIR.log.<shot>.txt. Ends with "ALL_DONE <done>/<total> frames missing in [...]".
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

from common import BLENDER, GPU_BACKEND, ROOT

MAX_LAUNCHES = 40  # per shot
MAX_REDOS = 12  # deleted STILL frames per shot
STILL_RE = re.compile(r"STILL \w+ after 3 renders: shot \d+ frame (\d+)")


class TimeLimit(Exception):
    pass


def shot_frames(export, sid):
    return [fr["f"] for fr in json.load(open(os.path.join(export, "shots", f"{sid}.json")))]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", help="video_N")
    ap.add_argument("world", help="the world's folder name under models/")
    ap.add_argument("--out", help="frames folder (default video_N/tmp/frames)")
    ap.add_argument("--scale", default="1.0", help="resolution scale (1.0 = 1440x2560)")
    ap.add_argument("--samples", default="32", help="EEVEE samples")
    ap.add_argument("--shots", default="", help="comma-separated shot ids (default: all, in film order)")
    ap.add_argument("--max-min", type=float, default=float(os.environ.get("MAXMIN", "0")),
                    help="stop after this many minutes (0 = no limit)")
    args = ap.parse_args()

    user_out = os.path.abspath(args.out) if args.out else None  # before chdir: relative to where you ran it
    os.chdir(ROOT)
    tmp = f"{args.video}/tmp"
    export, blend = f"{tmp}/export", f"{tmp}/world.blend"
    script = f"models/{args.world}/bl/render_shot.py"
    out = (user_out or f"{tmp}/frames").replace("\\", "/")
    os.makedirs(out, exist_ok=True)  # the per-shot logs are opened next to it before Blender creates it
    index = json.load(open(f"{export}/shots.json"))["shots"]
    ids = [int(x) for x in args.shots.split(",") if x] or [s["id"] for s in index]
    missing = [i for i in ids if not os.path.exists(f"{export}/shots/{i}.json")]
    if missing:  # render_stills.py exports only the shots it renders
        sys.exit(f"shots {missing} are not exported: run the full export first (SKILL.md Pipeline step 7)")
    t_start = time.time()
    limit = args.max_min * 60

    def progress():
        done = total = 0
        for s in index:
            want = shot_frames(export, s["id"])
            total += len(want)
            done += sum(os.path.exists(f"{out}/{s['id']}/{f:05d}.png") for f in want)
        return f"{done}/{total} frames"

    def run_blender(cmd, log):
        """Run cmd with output appended to log; returns the new part of the log."""
        start = os.path.getsize(log) if os.path.exists(log) else 0
        with open(log, "a", encoding="utf-8", errors="replace") as fh:
            proc = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT)
            while proc.poll() is None:
                time.sleep(0.5)
                if limit and time.time() - t_start > limit:
                    proc.kill()
                    proc.wait()
                    raise TimeLimit
        with open(log, encoding="utf-8", errors="replace") as fh:
            fh.seek(start)
            return fh.read()

    failed = []
    try:
        for sid in ids:
            want = shot_frames(export, sid)
            folder = f"{out}/{sid}"
            have = lambda: [f for f in want if os.path.exists(f"{folder}/{f:05d}.png")]
            t0, launches, redos = time.time(), 0, 0
            while len(have()) < len(want) and launches < MAX_LAUNCHES:
                launches += 1
                log = run_blender([BLENDER, "-b", "--gpu-backend", GPU_BACKEND, blend, "-P", script, "--",
                                   export, str(sid), out, "all", args.scale, args.samples],
                                  f"{out}.log.{sid}.txt")
                for m in STILL_RE.finditer(log):  # blank/stale after 3 tries: delete so the relaunch redoes it
                    png = f"{folder}/{int(m.group(1)):05d}.png"
                    if redos < MAX_REDOS and os.path.exists(png):
                        os.remove(png)
                        redos += 1
                if "Traceback" in log and not have():  # a script error, not a crash: relaunching won't help
                    print("TRACEBACK", sid, log[-900:], flush=True)
                    break
            missing = len(want) - len(have())
            if missing:
                failed.append(sid)
            if launches:
                print(f"shot {sid}: {len(have())}/{len(want)} frames, launches {launches}, "
                      f"{time.time() - t0:.0f}s (total {(time.time() - t_start) / 60:.1f} min)", flush=True)
    except TimeLimit:
        print("TIME LIMIT", progress(), flush=True)
        sys.exit(0)
    print("ALL_DONE", progress(), "missing in", failed)


if __name__ == "__main__":
    main()
