"""The world's sets: replace this demo with the video's sets.

build() runs once in build_world.py and makes everything static. Per-frame motion comes from the export
(objects named dyn_<name>, lights L_<name>) plus the optional hooks in register_hooks().
Author in three.js coordinates (y up) under root(); every set lives in its own collection set_<name>.
"""
import numpy as np

from . import frame_state, materials as MT
from .geometry import box, heightfield, hsh, root, set_coll


def build():
    """Build every set (demo: one rolling ground with baked occlusion and a crate the export moves)."""
    root()
    demo = set_coll("demo")
    rock = MT.procedural("rock_demo", "rock", vcol=True)
    wood = MT.procedural("wood_demo", "wood")

    # terrain: real relief + baked occlusion in vertex colours (darker in the dips)
    def hfn(X, Z):
        return 0.35 * np.sin(X * 0.4) * np.cos(Z * 0.3) + 0.12 * np.sin(X * 1.7 + Z * 1.1)

    def colfn(X, Z, Y):
        ao = np.clip(0.75 + Y * 0.6, 0.45, 1.0)
        v = 0.9 + 0.1 * hsh(np.round(X * 3) * 31 + np.round(Z * 3))
        return np.stack([ao * v] * 3, 1)

    heightfield("ground_demo", -20, -20, 20, 20, 0.25, hfn, rock, colfn, collection=demo)
    crate = box("dyn_crate", -0.5, 0, -0.5, 0.5, 1, 0.5, wood, collection=demo)  # moved by the export (objs.crate)
    crate["walkable"] = False


def register_hooks():
    """World-specific per-frame updates (wheel spin, flags, steam...) that read fr["extra"]."""
    def demo_hook(fr):
        pass
    frame_state.EXTRA.append(demo_hook)
