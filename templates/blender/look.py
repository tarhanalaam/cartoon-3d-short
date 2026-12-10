"""Render look: EEVEE settings, colour management, painted sky (gradient + procedural clouds), the sun and
haze of each light rig, and the compositor (bloom, grade, vignette). Values tuned on Blender 5.3 with an
RTX 3050 Ti 4 GB; see SKILL.md "Blender render values".
API: setup() once, apply_rig(name) per shot (RIGS = one dict per light rig), set_camera() per exported frame.
"""
import math

import bpy
from mathutils import Vector

from .geometry import C, hexcol
from . import materials as MT
from . import toon

# One rig per set/mood. sun = direction TOWARD the sun in three.js space (y up). sky = 5 stops for elevation e[] deg.
# aCol/aTop/aDepth/aK = depth haze (needs ~90 % at full depth or lit rock turns lavender); fog* = distance fog.
# amb/ambK = the TOON ambient floor (toon.py: shadow = surface x amb x ambK); cardK = the character cards' emission floor.
RIGS = {
    "day": dict(sun=(-0.55, 0.55, 0.63), sunCol="#ffe6c4", sunI=4.6, env=0.55,
                sky=["#b8d0ec", "#9cbfea", "#6a9fe0", "#4f8cdb", "#3373cc"], e=[0, 3, 8, 16, 40],
                cloud=("#fbf8f1", "#c3cbe9"), fog="#b8d0ec", aCol="#2a4fe0", aTop=-8, aDepth=170, aK=0.9,
                fogNear=200, fogFar=1500, fogMax=0.7, amb="#9aa6e0", ambK=0.32, cardK=0.42),
    "golden": dict(sun=(-0.12, 0.16, -1.0), sunCol="#ffa060", sunI=6.0, env=0.6,
                   sky=["#ffc47c", "#f7ae78", "#e8967c", "#c4848e", "#8a6f8a"], e=[0, 4, 10, 20, 40],
                   cloud=("#ffd2a8", "#a98fc4"), fog="#efb489", aCol="#5a2a7a", aTop=-10, aDepth=170, aK=0.9,
                   fogNear=260, fogFar=1300, fogMax=0.75, amb="#8a7ab8", ambK=0.3, cardK=0.4),
    "interior": dict(sun=(0.35, 0.82, -0.45), sunCol="#fff0d4", sunI=3.6, env=0.75,
                     sky=["#c8daf0", "#9cbfea", "#6a9fe0", "#4f8cdb", "#3373cc"], e=[0, 3, 8, 16, 40],
                     cloud=("#fbf8f1", "#c3cbe9"), fog="#e8d8c0", aCol="#2a4fe0", aTop=-30, aDepth=170, aK=0.0,
                     fogNear=40, fogFar=420, fogMax=0.35, amb="#e8c9a0", ambK=0.6, cardK=0.7),
}


def setup(res_scale=1.0, samples=32):
    """EEVEE, output and colour settings, then the camera, sun, sky and compositor. 1440x2560 at res_scale."""
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE'
    e = sc.eevee
    e.taa_render_samples = samples
    for k, v in (("use_raytracing", True), ("use_shadows", True), ("shadow_ray_count", 2), ("shadow_step_count", 8),
                 ("fast_gi_resolution", '2'), ("use_fast_gi", True),  # 5.3: AO comes from fast GI (no use_gtao)
                 ("volumetric_tile_size", '4'), ("clamp_surface_indirect", 10.0), ("shadow_pool_size", '512')):  # 512 MB: 1024 filled the 4 GB card
        try:
            setattr(e, k, v)
        except Exception as ex:
            print("eevee setting skipped", k, ex)
    try:
        e.ray_tracing_method = 'SCREEN'
        e.ray_tracing_options.resolution_scale = '2'
        e.fast_gi_method = 'GLOBAL_ILLUMINATION'
    except Exception:
        pass
    sc.render.resolution_x = 1440; sc.render.resolution_y = 2560
    sc.render.resolution_percentage = int(round(res_scale * 100))
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGB'
    sc.view_settings.view_transform = 'Khronos PBR Neutral'  # AgX (even Punchy) washes the saturated look out
    sc.view_settings.look = 'None'
    sc.view_settings.exposure = 0.0
    sc.render.fps = 30
    camera(); sun(); world(); compositor(res_scale=res_scale)


def camera():
    cam = bpy.data.objects.get("CAM")
    if cam is None:
        cd = bpy.data.cameras.new("CAM"); cam = bpy.data.objects.new("CAM", cd); bpy.context.scene.collection.objects.link(cam)
    cam.data.sensor_fit = 'VERTICAL'; cam.data.sensor_height = 24.0; cam.data.sensor_width = 13.5
    cam.data.clip_start = 0.1; cam.data.clip_end = 4000  # constant: never change per shot
    bpy.context.scene.camera = cam
    return cam


def set_camera(mw, fov, focus, cInf):
    """mw = Blender world matrix; fov = vertical degrees (three.js); cInf = blur RADIUS in px at 1920 high for a point at
    infinity (the lensblur.ts / story.ts dofAt meaning; 0 = sharp). Blender's f-stop needs the circle-of-confusion
    DIAMETER, hence 2 * cInf (with cInf alone Blender blurs half as much as the three.js animatic)."""
    cam = bpy.data.objects["CAM"]
    cam.matrix_world = mw
    f = 12.0 / math.tan(math.radians(fov) / 2)
    cam.data.lens = f
    d = cam.data.dof
    if cInf and cInf > 0.2:
        c = 2.0 * cInf * 24.0 / 1920.0
        s = max(focus * 1000.0, f * 1.5)
        d.use_dof = True; d.focus_distance = focus; d.aperture_fstop = max(0.35, f * f / (c * (s - f)))
    else:
        d.use_dof = False


def sun():
    s = bpy.data.objects.get("SUN")
    if s is None:
        ld = bpy.data.lights.new("SUN", 'SUN'); s = bpy.data.objects.new("SUN", ld); bpy.context.scene.collection.objects.link(s)
    s.data.angle = math.radians(1.2)
    for k, v in (("shadow_maximum_resolution", 0.002), ("use_shadow_jitter", True)):
        try:
            setattr(s.data, k, v)
        except Exception:
            pass
    return s


def world():
    w = bpy.data.worlds.get("SKY") or bpy.data.worlds.new("SKY")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree; N, L = nt.nodes, nt.links
    for n in list(N):
        N.remove(n)
    out = N.new('ShaderNodeOutputWorld')
    tc = N.new('ShaderNodeTexCoord')
    nrm = N.new('ShaderNodeVectorMath'); nrm.operation = 'NORMALIZE'; L.new(tc.outputs['Generated'], nrm.inputs[0])
    sep = N.new('ShaderNodeSeparateXYZ'); L.new(nrm.outputs[0], sep.inputs[0])
    el = N.new('ShaderNodeMath'); el.operation = 'ARCSINE'; L.new(sep.outputs[2], el.inputs[0])
    deg = N.new('ShaderNodeMath'); deg.operation = 'MULTIPLY'; deg.inputs[1].default_value = 180 / math.pi / 40.0; deg.use_clamp = True
    L.new(el.outputs[0], deg.inputs[0])
    ramp = N.new('ShaderNodeValToRGB'); ramp.name = "skyRamp"; ramp.color_ramp.interpolation = 'EASE'; L.new(deg.outputs[0], ramp.inputs[0])
    # clouds: a plane projection above the horizon, faded at the horizon and zenith, lit top -> shaded belly
    zc = N.new('ShaderNodeMath'); zc.operation = 'MAXIMUM'; zc.inputs[1].default_value = 0.03; L.new(sep.outputs[2], zc.inputs[0])
    px = N.new('ShaderNodeMath'); px.operation = 'DIVIDE'; L.new(sep.outputs[0], px.inputs[0]); L.new(zc.outputs[0], px.inputs[1])
    py = N.new('ShaderNodeMath'); py.operation = 'DIVIDE'; L.new(sep.outputs[1], py.inputs[0]); L.new(zc.outputs[0], py.inputs[1])
    cmb = N.new('ShaderNodeCombineXYZ'); L.new(px.outputs[0], cmb.inputs[0]); L.new(py.outputs[0], cmb.inputs[1])
    noise = N.new('ShaderNodeTexNoise'); noise.name = "cloudNoise"
    noise.inputs['Scale'].default_value = 0.9; noise.inputs['Detail'].default_value = 7; noise.inputs['Roughness'].default_value = 0.58
    L.new(cmb.outputs[0], noise.inputs['Vector'])
    cr = N.new('ShaderNodeValToRGB'); cr.color_ramp.elements[0].position = 0.54; cr.color_ramp.elements[1].position = 0.66
    L.new(noise.outputs['Fac'], cr.inputs[0])
    hz = N.new('ShaderNodeMapRange'); hz.inputs[1].default_value = 0.02; hz.inputs[2].default_value = 0.16; L.new(sep.outputs[2], hz.inputs[0])
    hz2 = N.new('ShaderNodeMapRange'); hz2.inputs[1].default_value = 0.85; hz2.inputs[2].default_value = 0.6; L.new(sep.outputs[2], hz2.inputs[0])
    ca = N.new('ShaderNodeMath'); ca.operation = 'MULTIPLY'; L.new(cr.outputs['Color'], ca.inputs[0]); L.new(hz.outputs[0], ca.inputs[1])
    ca2 = N.new('ShaderNodeMath'); ca2.operation = 'MULTIPLY'; L.new(ca.outputs[0], ca2.inputs[0]); L.new(hz2.outputs[0], ca2.inputs[1])
    sh = N.new('ShaderNodeValToRGB'); sh.name = "cloudCol"; L.new(noise.outputs['Fac'], sh.inputs[0])
    sh.color_ramp.elements[0].position = 0.55; sh.color_ramp.elements[1].position = 0.8
    mixc = N.new('ShaderNodeMix'); mixc.data_type = 'RGBA'
    L.new(ca2.outputs[0], mixc.inputs['Factor']); L.new(ramp.outputs['Color'], mixc.inputs[6]); L.new(sh.outputs['Color'], mixc.inputs[7])
    # below the horizon: fog colour -> abyss colour, so anything seen past the geometry matches the fogged world
    below = N.new('ShaderNodeMapRange'); below.inputs[1].default_value = -0.004; below.inputs[2].default_value = -0.03; L.new(sep.outputs[2], below.inputs[0])
    fogc = N.new('ShaderNodeRGB'); fogc.name = "fogCol"
    deep = N.new('ShaderNodeMapRange'); deep.inputs[1].default_value = -0.02; deep.inputs[2].default_value = -0.4; L.new(sep.outputs[2], deep.inputs[0])
    abc = N.new('ShaderNodeRGB'); abc.name = "abyssCol"
    m2 = N.new('ShaderNodeMix'); m2.data_type = 'RGBA'; L.new(deep.outputs[0], m2.inputs['Factor']); L.new(fogc.outputs[0], m2.inputs[6]); L.new(abc.outputs[0], m2.inputs[7])
    m3 = N.new('ShaderNodeMix'); m3.data_type = 'RGBA'; L.new(below.outputs[0], m3.inputs['Factor']); L.new(mixc.outputs[2], m3.inputs[6]); L.new(m2.outputs[2], m3.inputs[7])
    bg = N.new('ShaderNodeBackground'); L.new(m3.outputs[2], bg.inputs['Color'])
    # the camera sees the sky at strength 1; lighting uses envK
    lp = N.new('ShaderNodeLightPath')
    envk = N.new('ShaderNodeValue'); envk.name = "envK"
    mk = N.new('ShaderNodeMix'); mk.data_type = 'FLOAT'
    L.new(lp.outputs['Is Camera Ray'], mk.inputs['Factor']); L.new(envk.outputs[0], mk.inputs[2]); mk.inputs[3].default_value = 1.0
    L.new(mk.outputs[0], bg.inputs['Strength'])
    L.new(bg.outputs[0], out.inputs['Surface'])


def _sock(node, name, kind=None):
    for s in node.inputs:
        if s.name == name and (kind is None or s.type == kind):
            return s
    raise KeyError(f"{node.bl_idname} has no input {name} {kind or ''}")


def _set(node, name, v, kind=None):
    try:
        _sock(node, name, kind).default_value = v
    except Exception as ex:  # never silent: a failed setting changes the look (e.g. Streaks instead of Bloom)
        print(f"COMPOSITOR SETTING FAILED {node.bl_idname}.{name} = {v!r}: {ex}", flush=True)


def compositor(strength=0.35, vignette=0.32, res_scale=1.0):
    """bloom (Glare, Bloom type) -> mild warm/cool grade (Color Balance) -> soft vignette (blurred ellipse multiply)"""
    sc = bpy.context.scene
    nt = None
    try:
        sc.use_nodes = True; nt = sc.node_tree
    except Exception:
        pass
    if nt is None:  # Blender 5.x: compositor = a node group
        ng = bpy.data.node_groups.get("COMP") or bpy.data.node_groups.new("COMP", 'CompositorNodeTree')
        sc.compositing_node_group = ng; nt = ng
    N, L = nt.nodes, nt.links
    for n in list(N):
        N.remove(n)
    rl = N.new('CompositorNodeRLayers')
    gl = N.new('CompositorNodeGlare')
    if any(s.name == "Type" for s in gl.inputs):  # 5.x: type/quality are menu sockets
        _set(gl, "Type", 'Bloom'); _set(gl, "Quality", 'High')
    else:                                          # 4.x: node properties
        gl.glare_type = 'BLOOM'; gl.quality = 'HIGH'
    for k, v in (("Threshold", 1.0), ("Strength", strength), ("Size", 0.6), ("Saturation", 1.0)):
        _set(gl, k, v)
    L.new(rl.outputs['Image'], _sock(gl, "Image"))
    img = gl.outputs['Image']
    # grade: slightly cool lift (shadows), slightly warm gain (highlights)
    try:
        cb = N.new('CompositorNodeColorBalance')
        L.new(img, _sock(cb, "Image"))
        _set(cb, "Lift", (0.985, 0.99, 1.02, 1), 'RGBA')
        _set(cb, "Gain", (1.025, 1.0, 0.965, 1), 'RGBA')
        img = cb.outputs['Image']
    except Exception as ex:
        print("COMPOSITOR grade skipped:", ex, flush=True)
    # vignette: result = img * (1 - k * (1 - mask)), mask = blurred ellipse (1 centre -> 0 corners)
    try:
        em = N.new('CompositorNodeEllipseMask')
        _set(em, "Size", (1.25, 1.1)); _set(em, "Position", (0.5, 0.5))
        bl = N.new('CompositorNodeBlur')
        _set(bl, "Size", (int(260 * res_scale), int(260 * res_scale)))
        L.new(em.outputs[0], _sock(bl, "Image"))
        mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'
        mx.inputs['Factor'].default_value = vignette
        L.new(img, mx.inputs[6]); L.new(bl.outputs[0], mx.inputs[7])
        img = mx.outputs[2]
    except Exception as ex:
        print("COMPOSITOR vignette skipped:", ex, flush=True)
    out = None
    for t in ('CompositorNodeComposite', 'NodeGroupOutput'):
        try:
            out = N.new(t); break
        except Exception:
            continue
    if out.bl_idname == 'NodeGroupOutput' and not nt.interface.items_tree:
        nt.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
    L.new(img, out.inputs[0])


def apply_rig(name, sun_override=None):
    """sun + sky + clouds + haze for one rig; sun_override = a three.js direction for one shot (e.g. near-overhead)"""
    r = RIGS[name]
    s = bpy.data.objects["SUN"]
    d = C.to_3x3() @ Vector(sun_override or r["sun"]).normalized()
    s.rotation_mode = 'QUATERNION'
    s.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d)
    s.data.color = hexcol(r["sunCol"])[:3]; s.data.energy = r["sunI"]
    w = bpy.context.scene.world.node_tree
    ramp = w.nodes["skyRamp"].color_ramp
    while len(ramp.elements) > 2:
        ramp.elements.remove(ramp.elements[-1])
    for i, (c, e) in enumerate(zip(r["sky"], r["e"])):
        el = ramp.elements[i] if i < 2 else ramp.elements.new(e / 40)
        el.position = e / 40; el.color = hexcol(c)
    cc = w.nodes["cloudCol"].color_ramp
    cc.elements[0].color = hexcol(r["cloud"][1]); cc.elements[1].color = hexcol(r["cloud"][0])
    w.nodes["fogCol"].outputs[0].default_value = hexcol(r["fog"])
    w.nodes["abyssCol"].outputs[0].default_value = hexcol(r["aCol"])
    w.nodes["envK"].outputs[0].default_value = r["env"]
    toon.set_ambient(r.get("amb", "#9aa6e0"), r.get("ambK", 0.3))
    MT.set_haze(aTop=r["aTop"], aDepth=r["aDepth"], aK=r["aK"], aCol=r["aCol"], fogCol=r["fog"],
                fogNear=r["fogNear"], fogFar=r["fogFar"], fogMax=r["fogMax"])
    return d
