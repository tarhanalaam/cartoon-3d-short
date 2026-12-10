"""Geometry helpers for a Blender world: coordinates, collections and numpy mesh builders.

The world is authored in three.js coordinates (y up, the same numbers the three.js story uses) under one root
empty rotated +90 deg about X: (x, y, z)_three -> (x, -z, y)_blender. Exported three.js matrices apply as C @ M.
"""
import math

import bpy
import numpy as np
from mathutils import Matrix

C = Matrix.Rotation(math.radians(90), 4, 'X')  # three.js space -> Blender space
ROOT_NAME = "WORLD_ROOT"


def root():
    """The root empty every world object is parented to (created on first use)."""
    o = bpy.data.objects.get(ROOT_NAME)
    if o is None:
        o = bpy.data.objects.new(ROOT_NAME, None)
        bpy.context.scene.collection.objects.link(o)
        o.matrix_world = C
    return o


def coll(name, parent=None):
    """Get or create a collection. Sets live in sets/set_<name>; render_shot.py shows one set per shot."""
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c


def set_coll(name):
    """The collection of set <name> (sets/set_<name>)."""
    return coll("set_" + name, coll("sets"))


def m3(e):
    """three.js column-major matrix elements (16) -> mathutils Matrix"""
    return Matrix(((e[0], e[4], e[8], e[12]), (e[1], e[5], e[9], e[13]), (e[2], e[6], e[10], e[14]), (e[3], e[7], e[11], e[15])))


def hexcol(h, a=1.0):
    """'#rrggbb' (sRGB) -> linear RGBA"""
    h = h.lstrip('#')
    s = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in s]
    return (lin[0], lin[1], lin[2], a)


def hsh(n):
    """stable hash in [0,1) per index (numpy), for per-instance variation"""
    s = np.sin(np.asarray(n, dtype=np.float64) * 127.1 + 311.7) * 43758.5453
    return s - np.floor(s)


def grid_faces(nu, nv, flip=False):
    """quad faces for an nv x nu vertex grid (row-major, u fastest)"""
    I, J = np.meshgrid(np.arange(nu - 1), np.arange(nv - 1))
    a = (J * nu + I).ravel(); b = a + 1; c = a + nu; d = c + 1
    return np.stack([a, b, d, c], 1) if not flip else np.stack([a, c, d, b], 1)


def mesh_obj(name, V, F, mats, uv=None, col=None, fmat=None, smooth=True, collection=None, parent=None, shadow=True):
    """one object from numpy arrays in three.js space.
    V (n,3) verts; F list/array of faces (equal or mixed sizes); mats list of materials; uv per-loop (m,2);
    col per-vertex (n,3) linear colours (-> 'Col' attribute, read it with an Attribute node); fmat per-face mat index."""
    V = np.asarray(V, np.float32).reshape(-1, 3)
    F = [np.asarray(f, np.int64) for f in F]
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(V)); me.vertices.foreach_set("co", V.ravel())
    sizes = np.array([len(f) for f in F], np.int64)
    loops = np.concatenate(F)
    me.loops.add(len(loops)); me.loops.foreach_set("vertex_index", loops)
    me.polygons.add(len(F))
    me.polygons.foreach_set("loop_start", np.concatenate([[0], np.cumsum(sizes)[:-1]]))
    me.polygons.foreach_set("loop_total", sizes)
    me.polygons.foreach_set("material_index", np.zeros(len(F), np.int64) if fmat is None else np.asarray(fmat, np.int64))
    me.polygons.foreach_set("use_smooth", np.full(len(F), smooth))
    if uv is not None:
        me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.asarray(uv, np.float32).ravel())
    if col is not None:
        c = np.asarray(col, np.float32).reshape(-1, 3)
        ca = me.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT')
        ca.data.foreach_set("color", np.concatenate([c, np.ones((len(c), 1), np.float32)], 1).ravel())
    me.update(calc_edges=True); me.validate(clean_customdata=False)
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    (collection or bpy.context.scene.collection).objects.link(ob)
    ob.parent = parent or root()
    ob.visible_shadow = shadow
    return ob


def box(name, x0, y0, z0, x1, y1, z1, mat, collection=None, parent=None):
    """axis-aligned box in three.js space, flat-shaded, box-mapped UVs in metres"""
    xa, xb = sorted((x0, x1)); ya, yb = sorted((y0, y1)); za, zb = sorted((z0, z1))
    P = [(xa, ya, za), (xb, ya, za), (xb, yb, za), (xa, yb, za), (xa, ya, zb), (xb, ya, zb), (xb, yb, zb), (xa, yb, zb)]
    Fs = [(4, 5, 6, 7), (1, 0, 3, 2), (0, 4, 7, 3), (5, 1, 2, 6), (7, 6, 2, 3), (0, 1, 5, 4)]
    V, F, U = [], [], []
    for i, f in enumerate(Fs):
        for k in f:
            p = P[k]; V.append(p)
            U.append((p[0] + p[2], p[1]) if i < 4 else (p[0], p[2]))
        F.append([4 * i + j for j in range(4)])
    return mesh_obj(name, V, F, [mat], U, smooth=False, collection=collection, parent=parent)


def heightfield(name, x0, z0, x1, z1, step, hfn, mat, colfn=None, collection=None, parent=None):
    """terrain grid in three.js space: y = hfn(X, Z) (numpy arrays); optional colfn(X, Z, Y) -> (n,3) vertex colours"""
    xs = np.arange(x0, x1 + 1e-6, step); zs = np.arange(z0, z1 + 1e-6, step)
    X, Z = np.meshgrid(xs, zs); Y = hfn(X, Z)
    V = np.stack([X, Y, Z], -1).reshape(-1, 3)
    F = grid_faces(len(xs), len(zs), flip=True)
    U = V[F.ravel()][:, [0, 2]]
    col = None if colfn is None else colfn(X.ravel(), Z.ravel(), Y.ravel())
    ob = mesh_obj(name, V, F, [mat], U, col, collection=collection, parent=parent)
    ob["walkable"] = True  # build_world.py bakes walkable surfaces into ground.json
    return ob
