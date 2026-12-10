"""Read the shot plan out of a world's .ts source and write the shots.json that qa_report.py uses.

usage: python scripts/story_shots.py models/<world>/exportable.ts video_N/tmp/shots.json
  (any .ts file that defines SHOTS and XFADE: exportable.ts in a world, story.ts in templates/threejs)

What it looks for in the .ts source (plain text patterns, no TypeScript needed):
  { id: 3, a: 283, b: 444, ...         shots; b may be TOTAL (from `TOTAL = 2025`)
  XFADE ... = { 9: 6, 11: 8 }          crossfade length INTO a shot, in frames
  FLASH_AT = 130  or  = [130, 900]     optional white flash(es), 4 frames each
  { f: 512, cut: true                  optional planned hard cuts inside a shot
  const KICKS ... = [[SNAP, 1], ...]   optional impact kicks (time in s, or a SNAP/DROP0/DROP1 constant);
                                       each is planned motion over 8 frames
Writes {"shots", "xfade", "flash", "planned"}: everything planned that the QA should not flag.
The export index (video_N/tmp/export/shots.json) can be passed to qa_report.py directly instead.
"""
import argparse
import json
import os
import re

FPS = 30
KICK_FRAMES = 8


def parse(src):
    total = re.search(r"TOTAL = (\d+)", src)
    shots = [{"id": int(i), "a": int(a), "b": int(total.group(1)) if b == "TOTAL" else int(b)}
             for i, a, b in re.findall(r"\{ id: (\d+), a: (\d+), b: (\w+),", src)]

    xfade_src = re.search(r"XFADE[^=]*= \{([^}]*)\}", src)
    xf = {int(k): int(v) for k, v in re.findall(r"(\d+): (\d+)", xfade_src.group(1))} if xfade_src else {}
    xfade = [[s["a"] - xf[s["id"]] // 2, s["a"] + xf[s["id"]] // 2] for s in shots if xf.get(s["id"])]

    flash_src = re.search(r"FLASH_AT = (\[[^\]]*\]|\d+)", src)
    flashes = [int(f) for f in re.findall(r"\d+", flash_src.group(1))] if flash_src else []

    cuts = [[int(f), int(f)] for f in re.findall(r"\{ f: (\d+), cut: true", src)]
    consts = {k: float(v) for k, v in re.findall(r"(SNAP|DROP0|DROP1) = ([\d.]+)", src)}
    kicks = []
    kicks_src = re.search(r"const KICKS[^=]*= \[(.*?)\];", src, re.S)
    if kicks_src:
        for t0, _ in re.findall(r"\[([\w.]+), ([\d.]+)\]", kicks_src.group(1)):
            f0 = round((consts[t0] if t0 in consts else float(t0)) * FPS)
            kicks.append([f0, f0 + KICK_FRAMES])

    # the first flash keeps the old single-span "flash" key; any further ones count as planned spans
    flash_spans = [[f, f + 4] for f in flashes]
    out = {"shots": shots, "xfade": xfade, "planned": cuts + kicks + flash_spans[1:]}
    if flash_spans:
        out["flash"] = flash_spans[0]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("story", help="the .ts file that defines SHOTS and XFADE")
    ap.add_argument("out", help="where to write shots.json (inside video_N/tmp/)")
    args = ap.parse_args()

    plan = parse(open(args.story, encoding="utf-8").read())
    if not plan["shots"]:
        ap.error(f"no '{{ id: N, a: N, b: N,' shot entries found in {args.story}")
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    json.dump(plan, open(args.out, "w"), indent=1)
    print(len(plan["shots"]), "shots; crossfades", plan["xfade"], "; flash", plan.get("flash"),
          "; planned", plan["planned"])


if __name__ == "__main__":
    main()
