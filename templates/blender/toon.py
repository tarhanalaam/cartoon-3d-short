"""Toon + ink kit for a Blender world (SKILL.md "Toon + ink world").

  toon_mat(name, color, ...)   flat painted surface: the TOON group (lit diffuse + an ambient floor in the rig's colour,
                               scaled by AO, so shadows go to the rig colour, never black), optional vertex colour `Col`,
                               optional painted lines from metre UVs (planks, mortar, panels), then HAZE
  set_ambient(col, k)          the ambient floor of the current rig (look.apply_rig calls it from RIGS amb / ambK)
  ink_mat()                    near-black plum ink (emission, hazed, casts no shadow)
  ink_edges(ob, r, angle)      ink as real geometry: four-sided tubes on boundary edges and convex creases sharper than
                               `angle` (concave junctions such as wall/floor get none), so the ink blurs with DOF
  ink_hull(ob, thickness)      inverted-hull outline for round meshes (cylinders, spheres, lathes): a flipped Solidify
                               shell in ink with backface culling

Everything is authored in three.js coordinates under geometry.root(), like the rest of the package.
"""
import math

import bmesh
import bpy
import numpy as np

from . import materials as MT
from .geometry import hexcol, mesh_obj

INK = "#241726"  # plum near-black (never pure black), the cards' ink colour


# ---------------- TOON group ----------------
def toon_group():
    """Shader group: Color, Rough -> lit Principled (no specular unless rough < 0.5) + Emission(Color x amb x ambK x AO)."""
    g = bpy.data.node_groups.get("TOON")
    if g:
        return g
    g = bpy.data.node_groups.new("TOON", 'ShaderNodeTree')
    g.interface.new_socket("Color", in_out='INPUT', socket_type='NodeSocketColor')
    g.interface.new_socket("Rough", in_out='INPUT', socket_type='NodeSocketFloat')
    g.interface.new_socket("Shader", in_out='OUTPUT', socket_type='NodeSocketShader')
    N, L = g.nodes, g.links
    gi = N.new('NodeGroupInput'); go = N.new('NodeGroupOutput')
    b = N.new('ShaderNodeBsdfPrincipled')
    L.new(gi.outputs['Color'], b.inputs['Base Color']); L.new(gi.outputs['Rough'], b.inputs['Roughness'])
    b.inputs['Specular IOR Level'].default_value = 0.15
    amb = N.new('ShaderNodeRGB'); amb.name = amb.label = "ambCol"; amb.outputs[0].default_value = hexcol("#9aa6e0")
    k = N.new('ShaderNodeValue'); k.name = k.label = "ambK"; k.outputs[0].default_value = 0.3
    ao = N.new('ShaderNodeAmbientOcclusion'); ao.inputs['Distance'].default_value = 0.6
    m1 = N.new('ShaderNodeMix'); m1.data_type = 'RGBA'; m1.blend_type = 'MULTIPLY'; m1.inputs['Factor'].default_value = 1
    L.new(gi.outputs['Color'], m1.inputs[6]); L.new(amb.outputs[0], m1.inputs[7])
    kao = N.new('ShaderNodeMath'); kao.operation = 'MULTIPLY'
    L.new(k.outputs[0], kao.inputs[0]); L.new(ao.outputs['AO'], kao.inputs[1])
    em = N.new('ShaderNodeEmission'); L.new(m1.outputs[2], em.inputs['Color']); L.new(kao.outputs[0], em.inputs['Strength'])
    add = N.new('ShaderNodeAddShader'); L.new(b.outputs[0], add.inputs[0]); L.new(em.outputs[0], add.inputs[1])
    L.new(add.outputs[0], go.inputs[0])
    return g


def set_ambient(col="#9aa6e0", k=0.3):
    """The ambient floor of every TOON material: shadow colour = surface colour x col x k (per rig)."""
    g = toon_group()
    g.nodes["ambCol"].outputs[0].default_value = hexcol(col) if isinstance(col, str) else col
    g.nodes["ambK"].outputs[0].default_value = k


def _uv_lines(nt, col, lines):
    """darken col along painted lines from metre UVs. lines = [(axis 0|1, spacing m, width m, darkness), ...]"""
    N, L = nt.nodes, nt.links
    uv = N.new('ShaderNodeUVMap')
    sep = N.new('ShaderNodeSeparateXYZ'); L.new(uv.outputs[0], sep.inputs[0])
    keep = None
    for axis, spacing, width, dark in lines:
        d = N.new('ShaderNodeMath'); d.operation = 'DIVIDE'; d.inputs[1].default_value = spacing
        L.new(sep.outputs[axis], d.inputs[0])
        fr = N.new('ShaderNodeMath'); fr.operation = 'FRACT'; L.new(d.outputs[0], fr.inputs[0])
        lt = N.new('ShaderNodeMath'); lt.operation = 'LESS_THAN'; lt.inputs[1].default_value = width / spacing
        L.new(fr.outputs[0], lt.inputs[0])
        f = N.new('ShaderNodeMath'); f.operation = 'MULTIPLY_ADD'  # 1 - line * (1 - dark)
        f.inputs[1].default_value = -(1 - dark); f.inputs[2].default_value = 1.0
        L.new(lt.outputs[0], f.inputs[0])
        if keep is None:
            keep = f.outputs[0]
        else:
            mn = N.new('ShaderNodeMath'); mn.operation = 'MINIMUM'; L.new(keep, mn.inputs[0]); L.new(f.outputs[0], mn.inputs[1])
            keep = mn.outputs[0]
    m = N.new('ShaderNodeMix'); m.data_type = 'RGBA'; m.blend_type = 'MULTIPLY'; m.inputs['Factor'].default_value = 1
    L.new(col, m.inputs[6])
    cv = N.new('ShaderNodeCombineColor'); L.new(keep, cv.inputs[0]); L.new(keep, cv.inputs[1]); L.new(keep, cv.inputs[2])
    L.new(cv.outputs[0], m.inputs[7])
    return m.outputs[2]


def toon_mat(name, color="#ffffff", vcol=False, rough=0.9, lines=None, emit=0.0, haze=True):
    """A painted surface. color '#hex'; vcol multiplies by the mesh 'Col' attribute (palette, baked occlusion);
    lines = painted lines from metre UVs [(axis, spacing, width, darkness)]; emit adds a self-lit share (signs, glass)."""
    m, nt = MT.new(name); N, L = nt.nodes, nt.links
    rgb = N.new('ShaderNodeRGB'); rgb.outputs[0].default_value = hexcol(color) if isinstance(color, str) else color
    col = rgb.outputs[0]
    if vcol:
        at = N.new('ShaderNodeAttribute'); at.attribute_name = "Col"
        mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs['Factor'].default_value = 1
        L.new(col, mx.inputs[6]); L.new(at.outputs['Color'], mx.inputs[7]); col = mx.outputs[2]
    if lines:
        col = _uv_lines(nt, col, lines)
    t = N.new('ShaderNodeGroup'); t.node_tree = toon_group()
    L.new(col, t.inputs['Color']); t.inputs['Rough'].default_value = rough
    sh = t.outputs[0]
    if emit:
        em = N.new('ShaderNodeEmission'); L.new(col, em.inputs['Color']); em.inputs['Strength'].default_value = emit
        add = N.new('ShaderNodeAddShader'); L.new(sh, add.inputs[0]); L.new(em.outputs[0], add.inputs[1]); sh = add.outputs[0]
    return MT.finish(m, sh, haze)


# ---------------- ink ----------------
def ink_mat(name="ink", hull=False):
    """Plum ink: emission (lighting never greys it), hazed so far lines fade with the world. hull=True culls front faces
    of the flipped shell (backface culling on the inverted normals)."""
    key = name + ("_hull" if hull else "")
    m = bpy.data.materials.get(key)
    if m:
        return m
    m, nt = MT.new(key)
    e = nt.nodes.new('ShaderNodeEmission'); e.inputs['Color'].default_value = hexcol(INK); e.inputs['Strength'].default_value = 1.0
    m.use_backface_culling = hull
    return MT.finish(m, e.outputs[0], True)


def _feature_edges(ob, angle):
    """[(p0, p1)] in the object's local space: boundary edges and convex creases sharper than `angle` degrees."""
    bm = bmesh.new(); bm.from_mesh(ob.data)
    out = []
    lim = math.radians(angle)
    for e in bm.edges:
        lf = e.link_faces
        if len(lf) == 1:
            out.append((tuple(e.verts[0].co), tuple(e.verts[1].co)))
        elif len(lf) == 2:
            a = e.calc_face_angle_signed(0.0)
            if a > lim:  # positive = convex
                out.append((tuple(e.verts[0].co), tuple(e.verts[1].co)))
    bm.free()
    return np.array(out, np.float64).reshape(-1, 2, 3)


def ink_edges(ob, r=0.006, angle=30.0, name=None, collection=None, extend=0.5):
    """Tubes (4-sided prisms of half-width r) along ob's feature edges, as one ink object in the same space.
    extend: each tube overshoots its ends by extend*r so corners close. Returns the ink object (or None)."""
    E = _feature_edges(ob, angle)
    if not len(E):
        return None
    # the parent-relative transform from its parts: matrix_local derives from matrix_world, which is stale until the
    # depsgraph updates (right after mesh_obj parents an object it is identity, and the ink landed un-rotated)
    M = np.array(ob.matrix_parent_inverse @ ob.matrix_basis)
    P = np.concatenate([E.reshape(-1, 3), np.ones((len(E) * 2, 1))], 1) @ M.T
    a, b = P[0::2, :3], P[1::2, :3]
    d = b - a; ln = np.linalg.norm(d, axis=1, keepdims=True) + 1e-12; d = d / ln
    a = a - d * extend * r; b = b + d * extend * r
    up = np.where(np.abs(d[:, 1:2]) < 0.9, [[0, 1, 0]], [[1, 0, 0]])
    u = np.cross(d, up); u /= np.linalg.norm(u, axis=1, keepdims=True); v = np.cross(d, u)
    offs = [(+1, +1), (-1, +1), (-1, -1), (+1, -1)]
    V = []
    for end in (a, b):
        for su, sv in offs:
            V.append(end + r * (su * u + sv * v))
    V = np.stack(V, 1).reshape(-1, 3)  # per edge: 4 corners at a, then 4 at b
    n = len(E); base = (np.arange(n) * 8)[:, None]
    F = []
    for k in range(4):
        k2 = (k + 1) % 4
        F.append(np.concatenate([base + k, base + k2, base + 4 + k2, base + 4 + k], 1))
    F = np.concatenate(F, 0)
    ink = mesh_obj(name or (ob.name + "_ink"), V, F, [ink_mat()], smooth=False,
                   collection=collection or ob.users_collection[0], parent=ob.parent, shadow=False)
    return ink


def ink_hull(ob, thickness=0.01):
    """Inverted-hull outline on a round mesh: a flipped Solidify shell drawn in ink with backface culling."""
    ob.data.materials.append(ink_mat(hull=True))
    sm = ob.modifiers.new("ink_hull", 'SOLIDIFY')
    sm.thickness = thickness; sm.offset = 1.0; sm.use_flip_normals = True; sm.use_rim = False
    sm.material_offset = len(ob.data.materials) - 1
    return sm
