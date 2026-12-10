"""Apply one exported frame (templates/export) to the Blender scene: camera, cards, named objects, named lights.

Frame state (one entry of video_N/tmp/export/shots/<id>.json):
  {f, shot, set, rig, sun, cam: {m, fov}, focus, cInf,
   cards: [{t: png hash, m: matrix16, g: [x0,y0,x1,y1] quad bounds, kind: actor|cut|soft, a: opacity 0..1}],
   objs: {name: matrix16 | null (hidden)}, lights: {name: {p, c, i, d} | null}, extra: {...world-specific...}}
Blender objects named "dyn_<name>" receive objs[name]; lights "L_<name>" receive lights[name].
Cards are pooled quads per kind: actor (lit, casts shadows), cut (unlit, hard edge), soft (unlit, blended).
"""
import os

import bpy
from mathutils import Matrix

from . import look, materials as MT
from .geometry import C, coll, m3

CARDS = None  # set by render_shot.py: <export>/cards/
_pool = {"actor": [], "cut": [], "soft": []}
EXTRA = []    # world-specific hooks fr -> None (wheel spin, flags, steam...), appended by world.register_hooks()
_warned = set()


def warn_once(msg):
    if msg not in _warned:
        _warned.add(msg)
        print("FRAME_STATE WARNING:", msg, flush=True)


def _quad():
    me = bpy.data.meshes.get("cardQuad")
    if me is None:
        me = bpy.data.meshes.new("cardQuad")
        me.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
        uv = me.uv_layers.new(name="UVMap")
        for i, c in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
            uv.data[i].uv = c
    return me


def _card_mat(kind, i):
    m = bpy.data.materials.new(f"card_{kind}{i}"); m.use_nodes = True
    nt = m.node_tree; N, L = nt.nodes, nt.links
    for n in list(N):
        if n.type != 'OUTPUT_MATERIAL':
            N.remove(n)
    out = N["Material Output"]
    tex = N.new('ShaderNodeTexImage'); tex.name = "img"; tex.interpolation = 'Linear'
    uv = N.new('ShaderNodeUVMap'); L.new(uv.outputs[0], tex.inputs[0])
    op = N.new('ShaderNodeValue'); op.name = "op"; op.outputs[0].default_value = 1.0   # three.js material.opacity
    if kind == "actor":
        # lit flat character: diffuse (sun, shadows, bounce) + an emission floor so faces never go muddy
        df = N.new('ShaderNodeBsdfDiffuse'); L.new(tex.outputs['Color'], df.inputs['Color'])
        em = N.new('ShaderNodeEmission'); em.name = "floor"; L.new(tex.outputs['Color'], em.inputs['Color'])
        em.inputs['Strength'].default_value = 0.42
        add = N.new('ShaderNodeAddShader'); L.new(df.outputs[0], add.inputs[0]); L.new(em.outputs[0], add.inputs[1])
        shader = add.outputs[0]
    else:  # effect cards: unlit
        em = N.new('ShaderNodeEmission'); L.new(tex.outputs['Color'], em.inputs['Color']); em.inputs['Strength'].default_value = 1.0
        shader = em.outputs[0]
    if kind == "soft":  # blended (smoke puffs, glows): alpha * opacity
        a = N.new('ShaderNodeMath'); a.operation = 'MULTIPLY'
        L.new(tex.outputs['Alpha'], a.inputs[0]); L.new(op.outputs[0], a.inputs[1])
        m.surface_render_method = 'BLENDED'
    else:               # actor / cut: hard alpha edge (drawn outlines stay crisp) * opacity (dithered fade)
        gt = N.new('ShaderNodeMath'); gt.operation = 'GREATER_THAN'; gt.inputs[1].default_value = 0.5
        L.new(tex.outputs['Alpha'], gt.inputs[0])
        a = N.new('ShaderNodeMath'); a.operation = 'MULTIPLY'
        L.new(gt.outputs[0], a.inputs[0]); L.new(op.outputs[0], a.inputs[1])
        m.surface_render_method = 'DITHERED'
    # haze only the opaque part, then cut out by alpha (far crowds and smoke fade into the fog like the world)
    L.new(MT.cutout(nt, a.outputs[0], MT.hazed(nt, shader)), out.inputs['Surface'])
    try:
        m.use_transparent_shadow = True
    except Exception:
        pass
    return m


def _card(kind, i):
    pool = _pool[kind]
    while len(pool) <= i:
        k = len(pool)
        o = bpy.data.objects.new(f"card_{kind}{k}", _quad().copy()); coll("cards").objects.link(o)
        o.data.materials.append(_card_mat(kind, k))
        o.visible_shadow = kind == "actor"  # actors cast shadows, effect cards don't
        try:
            o.visible_volume_scatter = False
        except Exception:
            pass
        pool.append(o)
    return pool[i]


def _img(h):
    im = bpy.data.images.get(h)
    if im is None:
        im = bpy.data.images.load(os.path.join(CARDS, h + ".png")); im.name = h
        im.alpha_mode = 'STRAIGHT'
    return im


def cards(fr):
    """Show one pooled quad per exported card (matrix, image, opacity); hide the unused ones."""
    used = {"actor": 0, "cut": 0, "soft": 0}
    for a in fr.get("cards", []):
        k = a.get("kind", "actor")
        if k not in used:
            warn_once(f"unknown card kind {k!r} (expected actor/cut/soft): skipped")
            continue
        o = _card(k, used[k]); used[k] += 1
        g = a["g"]
        S = Matrix.Translation((g[0], g[1], 0)) @ Matrix.Diagonal((g[2] - g[0], g[3] - g[1], 1, 1))
        o.matrix_world = C @ m3(a["m"]) @ S
        nodes = o.active_material.node_tree.nodes
        nodes["img"].image = _img(a["t"])
        nodes["op"].outputs[0].default_value = float(a.get("a", 1.0))
        if k == "actor":  # the emission floor belongs to the rig (look.RIGS cardK): night and interiors need other values
            nodes["floor"].inputs['Strength'].default_value = look.RIGS.get(fr.get("rig"), {}).get("cardK", 0.42)
        o.hide_render = False
    for k, pool in _pool.items():
        for o in pool[used[k]:]:
            o.hide_render = True
            o.active_material.node_tree.nodes["img"].image = None  # release the texture so purge can free it


def purge_images():
    """card images are named by their 16-char hash; drop the unused ones. Called EVERY frame: walk cycles and blinks
    load new 2K textures per frame, and 4 GB of VRAM fills fast."""
    for im in list(bpy.data.images):
        if im.users == 0 and len(im.name) == 16:
            bpy.data.images.remove(im)


def place(name, m):
    """Move dyn_<name> to an exported matrix, or hide it (and its children) when the export says null."""
    o = bpy.data.objects.get("dyn_" + name)
    if o is None:
        warn_once(f"export names object {name!r} but the world has no dyn_{name}: ignored")
        return
    hide = m is None
    o.hide_render = hide
    for c in o.children_recursive:
        c.hide_render = hide
    if not hide:
        o.matrix_world = C @ m3(m)


def lights(L):
    """named practical lights exported from three.js (p = world position in three.js space, i = three.js intensity).
    A world-built L_<name> keeps its collection (hidden with its set); missing ones are created in 'cards'."""
    for nm, d in (L or {}).items():
        o = bpy.data.objects.get("L_" + nm)
        if o is None:
            ld = bpy.data.lights.new("L_" + nm, 'POINT'); o = bpy.data.objects.new("L_" + nm, ld)
            coll("cards").objects.link(o); ld.shadow_soft_size = 0.25
        if not d:
            o.hide_render = True; continue
        o.hide_render = False
        o.matrix_world = C @ Matrix.Translation(d["p"])  # independent of the light's parent
        o.data.color = d["c"]
        o.data.energy = min(d["i"] * 14.0, 2.0e5)  # three.js intensity -> Blender W: 14x is a demo-tuned constant, retune per world
        try:
            o.data.use_custom_distance = True; o.data.cutoff_distance = d["d"] * 1.5 if d.get("d") else 1000
        except Exception:
            pass


def apply(fr):
    """Pose everything for one frame state, then run the world hooks."""
    look.set_camera(C @ m3(fr["cam"]["m"]), fr["cam"]["fov"], fr["focus"], fr["cInf"])
    cards(fr)
    for n, m in fr.get("objs", {}).items():
        place(n, m)
    lights(fr.get("lights"))
    for hook in EXTRA:
        hook(fr)
