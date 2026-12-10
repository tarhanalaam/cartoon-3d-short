"""Merge look-match sandboxes back into the main world, each owner's files only (SKILL.md "Look-match loop").

usage: python scripts/merge_sandboxes.py video_N <world> [cam,world,mat,char]

A sandbox is a copy models/<world>_<owner>/ of models/<world>/ in which one owner changes only its own files:
  cam    shots*.ts
  world  bl/world.py, bl/look.py, bl/set_*.py
  mat    bl/materials.py
  char   figure.ts, pen.ts
Shared plumbing (bl/geometry.py, bl/frame_state.py, bl/render_shot.py, bl/build_world.py, export/) belongs to no
owner and is never merged: change it in the main world only.
The main world is first backed up to video_N/tmp/backup/<world>_<time>/ (temp files live in the video's tmp).
Then each listed sandbox's owned files are copied over; missing or unchanged ones are reported.
Afterwards: re-sync every sandbox from main, rebuild the .blend and re-export before the next round.
"""
import argparse
import filecmp
import glob
import os
import shutil
import sys
import time

from common import ROOT

OWNED = {  # file patterns relative to models/<world>/
    "cam": ["shots*.ts"],
    "world": ["bl/world.py", "bl/look.py", "bl/set_*.py"],
    "mat": ["bl/materials.py"],
    "char": ["figure.ts", "pen.ts"],
}


def backup(main_dir, video, world):
    dst = ROOT / video / "tmp" / "backup" / time.strftime(f"{world}_%Y%m%d_%H%M%S")
    shutil.copytree(main_dir, dst, ignore=shutil.ignore_patterns("_pylib", "__pycache__"))
    print("backup ->", dst)


def merge(owner, sandbox, main_dir):
    for pattern in OWNED[owner]:
        hits = glob.glob(os.path.join(sandbox, pattern))
        if not hits:
            print(f"  {owner}: {pattern} not in sandbox (skipped)")
        for src in hits:
            rel = os.path.relpath(src, sandbox)
            dst = os.path.join(main_dir, rel)
            if os.path.exists(dst) and filecmp.cmp(src, dst, shallow=False):
                print(f"  {owner}: {rel} unchanged")
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            print(f"  {owner}: {rel} -> main")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", help="video_N (the backup goes to its tmp/)")
    ap.add_argument("world", help="the main world's folder name under models/")
    ap.add_argument("owners", nargs="?", default=",".join(OWNED), help="comma-separated owners to merge")
    args = ap.parse_args()

    owners = args.owners.split(",")
    unknown = [o for o in owners if o not in OWNED]
    if unknown:
        sys.exit(f"unknown owner(s) {unknown} (have {list(OWNED)})")
    main_dir = ROOT / "models" / args.world
    if not main_dir.is_dir():
        sys.exit(f"no main world at {main_dir}")

    backup(main_dir, args.video, args.world)
    for owner in owners:
        sandbox = ROOT / "models" / f"{args.world}_{owner}"
        if not sandbox.is_dir():
            print(f"  {owner}: no sandbox at {sandbox} (skipped)")
            continue
        merge(owner, str(sandbox), str(main_dir))


if __name__ == "__main__":
    main()
