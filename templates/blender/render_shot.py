"""Render one shot's exported frames to <outdir>/<shot>/<f:05d>.png.

usage: blender -b --gpu-backend opengl <world.blend> -P models/<world>/bl/render_shot.py --
           <export_dir> <shot> <outdir> [frames=all|a,b,c] [scale=1.0] [samples=32]

- Renders the shot's full range, crossfade margins included. Usually driven by scripts/render_shots.py
  (all frames) or scripts/render_stills.py (a few frames).
- "all" skips PNGs that already exist, so a killed render resumes. Each PNG is written to a temp name and
  renamed, so a kill never leaves a truncated frame that a resume would trust.
- Each frame is checked: a blank or stale (identical to the previous) render is retried up to 3 times, then
  reported as "STILL <BLANK|STALE> after 3 renders" (render_shots.py deletes and redoes those).
- Run ONE Blender at a time (4 GB VRAM).
"""
import glob
import importlib
import importlib.util
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "_pylib"))  # Pillow etc. for Blender's own Python
import bpy
bl = importlib.import_module(os.path.basename(HERE))
look = importlib.import_module(bl.__name__ + ".look")
frame_state = importlib.import_module(bl.__name__ + ".frame_state")
if importlib.util.find_spec(bl.__name__ + ".world"):  # errors inside world.py / register_hooks must surface
    world = importlib.import_module(bl.__name__ + ".world")
    if hasattr(world, "register_hooks"):
        world.register_hooks()

argv = sys.argv[sys.argv.index('--') + 1:]
# absolute paths: bpy.data.images.load() does not resolve a plain relative path against the working directory
# (render_stills.py / render_shots.py pass video_N/tmp/... relative to the root, and every card image failed to load)
exp, shot, outdir = os.path.abspath(argv[0]), int(argv[1]), os.path.abspath(argv[2])
sel = argv[3] if len(argv) > 3 else "all"
scale = float(argv[4]) if len(argv) > 4 else 1.0
samples = int(argv[5]) if len(argv) > 5 else 32
frame_state.CARDS = os.path.join(exp, "cards")
frames = json.load(open(os.path.join(exp, "shots", f"{shot}.json")))
if sel != "all":
    want = set(int(x) for x in sel.split(","))
    frames = [fr for fr in frames if fr["f"] in want]
    if not frames:
        sys.exit(f"none of frames {sel} are in shot {shot}")
look.setup(scale, samples)
look.apply_rig(frames[0]["rig"], frames[0].get("sun"))
# one set visible per shot: hides the other sets' geometry AND their lights (shadow pool, wrong-set light)
sets = bpy.data.collections.get("sets")
if sets:
    names = [c.name for c in sets.children]
    if "set_" + frames[0]["set"] not in names:  # a typo would hide every set: sky + cards only, passes the blank scan
        sys.exit(f"shot {shot}: set {frames[0]['set']!r} has no collection set_{frames[0]['set']} (have {names})")
    for c in sets.children:
        c.hide_render = c.name != "set_" + frames[0]["set"]
sd = os.path.join(outdir, str(shot))
os.makedirs(sd, exist_ok=True)
for stale in glob.glob(os.path.join(sd, "*_tmp.png")):  # left by a killed render
    os.remove(stale)
sc = bpy.context.scene


def check(path, prev_digest):
    """'blank' (near-uniform: the GPU dropped the frame, seen as pure black after shader compiles and 'shadow buffer
    full'), 'stale' (byte-identical to the previous frame although the scene changed:
    the caller passes prev_digest=None on a static hold), or None. Cheap: one image load, every 4th pixel row."""
    import hashlib
    import numpy as np
    digest = hashlib.md5(open(path, "rb").read()).hexdigest()
    if digest == prev_digest:
        return "stale", digest
    im = bpy.data.images.load(path)
    try:
        w, h = im.size
        px = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(px)
        lum = px.reshape(h, w, 4)[::4, ::4, :3].mean(2)
    finally:
        bpy.data.images.remove(im)
    return ("blank" if lum.std() < 0.004 else None), digest


def state_of(fr):
    """the frame's exported scene state without its frame number (equal states = a static hold)"""
    return json.dumps({k: v for k, v in fr.items() if k != "f"}, sort_keys=True)


t0 = time.time()
prev = prev_state = None
for fr in frames:
    out = os.path.join(sd, "%05d.png" % fr["f"])
    if sel == "all" and os.path.exists(out):
        prev = prev_state = None
        continue
    sc.frame_set(fr["f"])  # time-driven Blender animation (geo-nodes wind, #frame drivers, animated noise) follows
    frame_state.apply(fr)
    tmp = out[:-4] + "_tmp.png"
    sc.render.filepath = tmp
    t = time.time()
    state = state_of(fr)
    for attempt in range(3):  # GPU hiccups are intermittent: a re-render of the same state comes out clean
        bpy.ops.render.render(write_still=True)
        bad, digest = check(tmp, prev if state != prev_state else None)
        if not bad:
            break
        print(f"RETRY shot {shot} frame {fr['f']}: {bad} render (attempt {attempt + 1})", flush=True)
    else:
        print(f"STILL {bad.upper()} after 3 renders: shot {shot} frame {fr['f']} (check the scene / re-run this frame)", flush=True)
    os.replace(tmp, out)
    prev, prev_state = digest, state
    print("FRAME", shot, fr["f"], round(time.time() - t, 1), flush=True)
    frame_state.purge_images()
print("SHOT_DONE", shot, len(frames), round(time.time() - t0, 1), flush=True)
