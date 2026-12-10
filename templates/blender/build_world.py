"""Build the world's .blend from scratch and bake ground.json.

usage: blender -b --gpu-backend opengl -P models/<world>/bl/build_world.py -- <out.blend> [ground.json] [step=0.25]

1. Runs bl/world.py build() on an empty scene and saves the .blend (a temp file: video_N/tmp/world.blend).
2. Bakes ground.json (default models/<world>/ground.json; code data the three.js story imports, so NOT in tmp):
   a heightmap of every object tagged ["walkable"], in three.js coordinates. export/ground.ts makeGroundAt()
   reads it so card soles stand on the real top of the ground.
"""
import importlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "_pylib"))
import bpy
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:]
out_blend = os.path.abspath(argv[0])
out_ground = argv[1] if len(argv) > 1 else os.path.join(os.path.dirname(HERE), "ground.json")
step = float(argv[2]) if len(argv) > 2 else 0.25

bpy.ops.wm.read_factory_settings(use_empty=True)
bl = importlib.import_module(os.path.basename(HERE))
look = importlib.import_module(bl.__name__ + ".look")
world = importlib.import_module(bl.__name__ + ".world")
look.setup()
world.build()
bpy.context.view_layer.update()


def bake_ground():
    """per walkable object: its three.js x/z bounds, a grid of top heights (ray cast straight down; NaN = no hit)"""
    dg = bpy.context.evaluated_depsgraph_get()
    tiles = []
    for ob in [o for o in bpy.data.objects if o.get("walkable")]:
        bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]       # Blender coords
        xs = [p.x for p in bb]; ys = [p.y for p in bb]; zs = [p.z for p in bb]
        x0, x1 = min(xs), max(xs); z0, z1 = -max(ys), -min(ys)          # three.js z = -Blender y
        # ceil + 1: the grid covers the whole surface (int() dropped the last partial cell and anything narrower than
        # one step). Samples past the edge are clamped to 1 mm inside it (rays exactly on the boundary miss).
        nx = int(np.ceil((x1 - x0) / step - 1e-9)) + 1; nz = int(np.ceil((z1 - z0) / step - 1e-9)) + 1
        e = min(0.001, (x1 - x0) / 4, (z1 - z0) / 4)
        top = max(zs) + 1.0
        h = np.full((nz, nx), np.nan)
        ev = ob.evaluated_get(dg); mw = ob.matrix_world; mi = mw.inverted()
        d = (mi.to_3x3() @ Vector((0, 0, -1))).normalized()
        # object ray casts (scene.ray_cast missed parts of a mesh in 5.3, and props would block the ground below them)
        for j in range(nz):
            for i in range(nx):
                x = min(max(x0 + i * step, x0 + e), x1 - e)
                z = min(max(z0 + j * step, z0 + e), z1 - e)
                hit, loc, _n, _i = ev.ray_cast(mi @ Vector((x, -z, top)), d)
                if hit:
                    h[j, i] = (mw @ loc).z                              # three.js y = Blender z
        tiles.append(dict(name=ob.name, x0=x0, z0=z0, step=step, nx=nx, nz=nz,
                          h=[None if np.isnan(v) else round(float(v), 4) for v in h.ravel()]))
    return tiles


for p in (out_blend, out_ground):
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
json.dump({"tiles": bake_ground()}, open(out_ground, "w"))
bpy.ops.wm.save_as_mainfile(filepath=out_blend)
print("WORLD_SAVED", out_blend, "ground:", out_ground)
