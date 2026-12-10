// makeGroundAt(ground.json) -> groundAt(x, z): the real top of the walkable Blender surfaces (ground.json is baked by
// templates/blender/build_world.py), bilinear inside each tile, `fallback` outside. Use it wherever a character
// stands or walks, so card soles never sink into the ground. Where tiles overlap, the highest surface wins.
export type GroundTile = { name: string; x0: number; z0: number; step: number; nx: number; nz: number; h: (number | null)[] };
export type Ground = { tiles: GroundTile[] };

export function makeGroundAt(g: Ground, fallback = 0) {
  return (x: number, z: number): number => {
    let best: number | null = null;
    for (const t of g.tiles) {
      const fx = (x - t.x0) / t.step, fz = (z - t.z0) / t.step;
      if (fx < 0 || fz < 0 || fx > t.nx - 1 || fz > t.nz - 1) continue;
      const i = Math.min(Math.floor(fx), t.nx - 2), j = Math.min(Math.floor(fz), t.nz - 2), u = fx - i, v = fz - j;
      const at = (a: number, b: number) => t.h[b * t.nx + a];
      const q = [at(i, j), at(i + 1, j), at(i, j + 1), at(i + 1, j + 1)];
      if (q.some((y) => y === null)) { const k = q.find((y) => y !== null); if (k != null) best = Math.max(best ?? -1e9, k); continue; }
      const [a, b, c, d] = q as number[];
      const y = (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v;
      best = Math.max(best ?? -1e9, y);  // highest surface wins (a deck above the ground)
    }
    return best ?? fallback;
  };
}
