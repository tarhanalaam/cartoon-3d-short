"""Blender world package: copy templates/blender/ to models/<world>/bl/ (SKILL.md "Pipeline" steps 6-9).

  geometry.py     three.js <-> Blender coordinates, collections, numpy mesh builders (box, heightfield)
  materials.py    procedural materials + the HAZE group every material ends in
  toon.py         the toon + ink kit: TOON painted materials (ambient floor per rig), ink tubes, inverted hulls
  look.py         EEVEE settings, light rigs (sun, painted sky, haze), compositor
  frame_state.py  applies one exported frame: camera, character cards, dyn_ objects, L_ lights, world hooks
  world.py        the sets of this world (replace the demo)
  build_world.py  builds the .blend once and bakes ground.json
  render_shot.py  renders one shot's frames (resumable, with blank/stale checks)
"""
