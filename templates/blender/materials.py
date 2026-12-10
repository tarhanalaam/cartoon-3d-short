"""Procedural materials and the HAZE node group every material ends in.

No downloaded textures, ever: every surface is built from noise, voronoi and wave nodes, or from our own
generated images. Blender 5.x has no Musgrave texture: use Noise with detail/roughness/lacunarity.
"""
import bpy

from .geometry import hexcol


# ---------------- HAZE: depth haze (abyss) + distance fog, one shared group, values set per light rig ----------------
def haze_group():
    g = bpy.data.node_groups.get("HAZE")
    if g:
        return g
    g = bpy.data.node_groups.new("HAZE", 'ShaderNodeTree')
    g.interface.new_socket("Shader", in_out='INPUT', socket_type='NodeSocketShader')
    g.interface.new_socket("Shader", in_out='OUTPUT', socket_type='NodeSocketShader')
    N, L = g.nodes, g.links
    gi = N.new('NodeGroupInput'); go = N.new('NodeGroupOutput')

    def val(name, v):
        n = N.new('ShaderNodeValue'); n.name = n.label = name; n.outputs[0].default_value = v; return n

    def rgb(name, c):
        n = N.new('ShaderNodeRGB'); n.name = n.label = name; n.outputs[0].default_value = c; return n

    def op(o, a, b=None):
        n = N.new('ShaderNodeMath'); n.operation = o
        for i, x in enumerate((a, b)):
            if x is None:
                continue
            if isinstance(x, (int, float)):
                n.inputs[i].default_value = x
            else:
                L.new(x, n.inputs[i])
        return n.outputs[0]

    geo = N.new('ShaderNodeNewGeometry')
    sep = N.new('ShaderNodeSeparateXYZ'); L.new(geo.outputs['Position'], sep.inputs[0])
    camd = N.new('ShaderNodeCameraData')
    aTop, aDepth, aK = val("aTop", -8.0), val("aDepth", 420.0), val("aK", 0.9)
    aCol = rgb("aCol", hexcol("#2a4fe0"))
    fNear, fFar, fMax = val("fogNear", 200.0), val("fogFar", 1400.0), val("fogMax", 0.7)
    fCol = rgb("fogCol", hexcol("#b8d0ec"))
    # abyss below aTop (Blender z = world height): k = aK * (1 - exp(-2.6 * clamp((aTop - z) / aDepth)))
    ab = op('MINIMUM', op('MAXIMUM', op('DIVIDE', op('SUBTRACT', aTop.outputs[0], sep.outputs[2]), aDepth.outputs[0]), 0.0), 1.0)
    ka = op('MULTIPLY', op('SUBTRACT', 1.0, op('EXPONENT', op('MULTIPLY', ab, -2.6))), aK.outputs[0])
    # fog over view distance
    fd = op('DIVIDE', op('SUBTRACT', camd.outputs['View Distance'], fNear.outputs[0]), op('SUBTRACT', fFar.outputs[0], fNear.outputs[0]))
    kf = op('MULTIPLY', op('POWER', op('MINIMUM', op('MAXIMUM', fd, 0.0), 1.0), 0.8), fMax.outputs[0])
    ea = N.new('ShaderNodeEmission'); L.new(aCol.outputs[0], ea.inputs['Color'])
    ef = N.new('ShaderNodeEmission'); L.new(fCol.outputs[0], ef.inputs['Color'])
    m1 = N.new('ShaderNodeMixShader'); L.new(ka, m1.inputs[0]); L.new(gi.outputs[0], m1.inputs[1]); L.new(ea.outputs[0], m1.inputs[2])
    m2 = N.new('ShaderNodeMixShader'); L.new(kf, m2.inputs[0]); L.new(m1.outputs[0], m2.inputs[1]); L.new(ef.outputs[0], m2.inputs[2])
    L.new(m2.outputs[0], go.inputs[0])
    return g


def set_haze(**kw):
    """set_haze(aTop=, aDepth=, aK=, aCol='#hex', fogNear=, fogFar=, fogMax=, fogCol='#hex')"""
    g = haze_group()
    for k, v in kw.items():
        n = g.nodes[k]
        n.outputs[0].default_value = (hexcol(v) if isinstance(v, str) else v) if n.type == 'RGB' else v


# ---------------- building blocks ----------------
def new(name):
    """always a fresh material; a taken name gets Blender's .001 suffix. (Removing the old one emptied the slots of
    every object already using it, e.g. two sets both calling procedural("rock").) Keep the returned object."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != 'OUTPUT_MATERIAL':
            nt.nodes.remove(n)
    return m, nt


def hazed(nt, shader_out):
    """route a shader through the HAZE group (returns the hazed output socket)"""
    h = nt.nodes.new('ShaderNodeGroup'); h.node_tree = haze_group()
    nt.links.new(shader_out, h.inputs[0])
    return h.outputs[0]


def cutout(nt, alpha_out, shader_out):
    """transparent where alpha is 0: haze only the opaque part, then mix with Transparent BY ALPHA (haze mixes in
    opaque emission, so hazing after the alpha mix painted fog-coloured rectangles round signs and cards)"""
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    mx = nt.nodes.new('ShaderNodeMixShader')
    nt.links.new(alpha_out, mx.inputs[0]); nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(shader_out, mx.inputs[2])
    return mx.outputs[0]


def finish(m, shader_out, haze=True):
    nt = m.node_tree
    out = nt.nodes.get('Material Output') or nt.nodes.new('ShaderNodeOutputMaterial')
    if haze:
        shader_out = hazed(nt, shader_out)
    nt.links.new(shader_out, out.inputs['Surface'])
    return m


def bsdf(nt, rough=0.85, metal=0.0):
    b = nt.nodes.new('ShaderNodeBsdfPrincipled')
    b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    return b


def std(name, color, rough=0.85, metal=0.0, emit=None, emit_k=0.0, haze=True):
    """plain PBR colour"""
    m, nt = new(name)
    b = bsdf(nt, rough, metal); b.inputs['Base Color'].default_value = hexcol(color) if isinstance(color, str) else color
    if emit:
        b.inputs['Emission Color'].default_value = hexcol(emit) if isinstance(emit, str) else emit
        b.inputs['Emission Strength'].default_value = emit_k
    return finish(m, b.outputs[0], haze)


def glow(name, color, k, haze=False):
    """pure emission (bulbs, sparks, neon); blooms in the compositor"""
    m, nt = new(name)
    e = nt.nodes.new('ShaderNodeEmission')
    e.inputs['Color'].default_value = hexcol(color) if isinstance(color, str) else color
    e.inputs['Strength'].default_value = k
    return finish(m, e.outputs[0], haze)


# ---------------- procedural surfaces ----------------
# Each preset = colour ramp stops (dark -> light), noise scale/detail, voronoi mix (cells: stones, cracks, planks),
# wave (grain, strata), roughness range, metal, bump strength. Tune per world; add presets as needed.
PRESETS = {
    "rock":    dict(cols=["#5e4434", "#9a6a4c", "#c99a72"], scale=0.35, detail=9, vor=0.35, vor_scale=1.2, wave=0.25, wave_scale=0.6, rough=(0.75, 0.95), metal=0, bump=0.6),
    "soil":    dict(cols=["#5a4330", "#8a6a4a", "#a88660"], scale=1.5, detail=8, vor=0.2, vor_scale=6, wave=0, wave_scale=1, rough=(0.85, 1.0), metal=0, bump=0.35),
    "wood":    dict(cols=["#4a3020", "#7a5236", "#a07048"], scale=2.0, detail=4, vor=0, vor_scale=1, wave=0.7, wave_scale=3.5, rough=(0.6, 0.85), metal=0, bump=0.25),
    "metal":   dict(cols=["#3a3a40", "#6a6a72", "#9a9aa4"], scale=3.0, detail=6, vor=0.15, vor_scale=10, wave=0, wave_scale=1, rough=(0.3, 0.6), metal=1, bump=0.08),
    "plaster": dict(cols=["#b8a890", "#d8c8a8", "#efe2c6"], scale=1.0, detail=6, vor=0.1, vor_scale=4, wave=0, wave_scale=1, rough=(0.8, 0.95), metal=0, bump=0.15),
    "brick":   dict(cols=["#6e3424", "#9c4c34", "#c06a4a"], scale=1.2, detail=5, vor=0.6, vor_scale=3.5, wave=0, wave_scale=1, rough=(0.8, 0.95), metal=0, bump=0.5),
}


def procedural(name, preset, vcol=False, tint=None, scale_k=1.0, haze=True, **over):
    """procedural PBR from a preset. vcol=True multiplies by the mesh 'Col' attribute (palette / baked occlusion).
    Object-space coordinates, so it never stretches with UVs."""
    p = dict(PRESETS[preset]); p.update(over)
    m, nt = new(name); N, L = nt.nodes, nt.links
    tc = N.new('ShaderNodeTexCoord')
    mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (scale_k,) * 3
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = p["scale"]; nz.inputs['Detail'].default_value = p["detail"]
    nz.inputs['Roughness'].default_value = 0.6; L.new(mp.outputs[0], nz.inputs['Vector'])
    fac = nz.outputs['Fac']
    if p["vor"]:
        vr = N.new('ShaderNodeTexVoronoi'); vr.feature = 'DISTANCE_TO_EDGE'; vr.inputs['Scale'].default_value = p["vor_scale"]
        L.new(mp.outputs[0], vr.inputs['Vector'])
        mx = N.new('ShaderNodeMix'); mx.data_type = 'FLOAT'; mx.inputs['Factor'].default_value = p["vor"]
        L.new(fac, mx.inputs[2]); L.new(vr.outputs['Distance'], mx.inputs[3]); fac = mx.outputs[0]
    if p["wave"]:
        wv = N.new('ShaderNodeTexWave'); wv.inputs['Scale'].default_value = p["wave_scale"]; wv.inputs['Distortion'].default_value = 4
        wv.inputs['Detail'].default_value = 3; L.new(mp.outputs[0], wv.inputs['Vector'])
        mx = N.new('ShaderNodeMix'); mx.data_type = 'FLOAT'; mx.inputs['Factor'].default_value = p["wave"]
        L.new(fac, mx.inputs[2]); L.new(wv.outputs['Fac'], mx.inputs[3]); fac = mx.outputs[0]
    ramp = N.new('ShaderNodeValToRGB'); cr = ramp.color_ramp
    cols = p["cols"]
    cr.elements[0].position = 0.25; cr.elements[0].color = hexcol(cols[0])
    cr.elements[1].position = 0.75; cr.elements[1].color = hexcol(cols[-1])
    for i, c in enumerate(cols[1:-1]):
        e = cr.elements.new(0.25 + 0.5 * (i + 1) / (len(cols) - 1)); e.color = hexcol(c)
    L.new(fac, ramp.inputs[0])
    col = ramp.outputs['Color']
    if tint:
        t = N.new('ShaderNodeMix'); t.data_type = 'RGBA'; t.blend_type = 'MULTIPLY'; t.inputs['Factor'].default_value = 1
        L.new(col, t.inputs[6]); t.inputs[7].default_value = hexcol(tint) if isinstance(tint, str) else tint; col = t.outputs[2]
    if vcol:
        at = N.new('ShaderNodeAttribute'); at.attribute_name = "Col"
        t = N.new('ShaderNodeMix'); t.data_type = 'RGBA'; t.blend_type = 'MULTIPLY'; t.inputs['Factor'].default_value = 1
        L.new(col, t.inputs[6]); L.new(at.outputs['Color'], t.inputs[7]); col = t.outputs[2]
    b = bsdf(nt, p["rough"][1], p["metal"]); L.new(col, b.inputs['Base Color'])
    rr = N.new('ShaderNodeMapRange'); rr.inputs[3].default_value = p["rough"][1]; rr.inputs[4].default_value = p["rough"][0]
    L.new(fac, rr.inputs[0]); L.new(rr.outputs[0], b.inputs['Roughness'])
    bp = N.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = p["bump"]; bp.inputs['Distance'].default_value = 0.05
    L.new(fac, bp.inputs['Height']); L.new(bp.outputs[0], b.inputs['Normal'])
    return finish(m, b.outputs[0], haze)


def image_mat(name, path, rough=0.6, emit_k=0.0, alpha=False, haze=True):
    """OUR OWN generated images only (signs, posters, stamps drawn with Pillow/canvas). Emission for lit callouts."""
    m, nt = new(name); N, L = nt.nodes, nt.links
    t = N.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(path, check_existing=True); t.interpolation = 'Linear'
    b = bsdf(nt, rough); L.new(t.outputs['Color'], b.inputs['Base Color'])
    if emit_k:
        L.new(t.outputs['Color'], b.inputs['Emission Color']); b.inputs['Emission Strength'].default_value = emit_k
    if not alpha:
        return finish(m, b.outputs[0], haze)
    m.surface_render_method = 'DITHERED'
    sh = hazed(nt, b.outputs[0]) if haze else b.outputs[0]
    return finish(m, cutout(nt, t.outputs['Alpha'], sh), haze=False)
