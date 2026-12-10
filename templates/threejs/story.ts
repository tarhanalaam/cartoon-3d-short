// The story timeline of a three.js short: shots, crossfades, the flash, the camera and the depth of field.
// Everything is a pure function of the frame, so any frame renders (or exports) on its own.
//
// This template is a small demo (8 s): a walker crosses a little square, a kid reacts with shock on the punch beat,
// then the camera pulls back and up at golden hour. Replace SHOTS, CAMS and DOF per video, timed to words.json
// (every reaction lands 0-3 frames before its word).
//
// Camera grammar (SKILL.md "Picture"): every move is a symmetric smootherstep glide (~10 f in, ~10 f out); a reframe
// too big to glide is a cut; holds keep creeping in (0.15-0.35 %/f, more on punch words); impacts are 7-frame kicks
// that flip sign every frame; no hand-held float.
export const FPS = 30;
export const TOTAL = 240;
export type V3 = [number, number, number];

export const clamp01 = (x: number) => Math.max(0, Math.min(1, x));
export const smooth = (x: number) => { const u = clamp01(x); return u * u * (3 - 2 * u); };
export const easeOut = (u: number) => 1 - (1 - clamp01(u)) ** 4;
/** symmetric smootherstep: the reference camera ease (attack = release) */
export const glide = (u: number) => { const x = clamp01(u); return x * x * x * (x * (6 * x - 15) + 10); };

// ---------------- shots ----------------
import type { Light } from "./lights";
export type { Light };
/** a shot: frames [a, b), its light preset (lights.ts) and the Blender set / rig names used by the export */
export type ShotDef = { id: number; a: number; b: number; light: Light; set: string; rig: string };
export const SHOTS: ShotDef[] = [
  { id: 1, a: 0, b: 60, light: "day", set: "square", rig: "day" },     // establishing wide, push in
  { id: 2, a: 60, b: 120, light: "day", set: "square", rig: "day" },   // the walker, glide to the kid
  { id: 3, a: 120, b: 172, light: "day", set: "square", rig: "day" },  // CU of the kid: shock on the punch (kick + flash)
  { id: 4, a: 172, b: TOTAL, light: "golden", set: "square", rig: "golden" }, // golden pull-back
];
/** crossfade length in frames INTO a shot (place or light changes); absent = hard cut */
export const XFADE: Record<number, number> = { 4: 8 };
/** white 4-frame flash (1 / .75 / .45 / .2) as an accent */
export const FLASH_AT = 150;

export const shotAt = (f: number) => SHOTS.find((s) => f >= s.a && f < s.b) ?? SHOTS[SHOTS.length - 1];
/** layers to draw at frame f: the base shot, plus the next shot fading in during a crossfade */
export const layersAt = (f: number): { id: number; alpha: number }[] => {
  // the outgoing shot is the previous entry in SHOTS (ids need not be consecutive), as in export_page.ts
  for (let i = 1; i < SHOTS.length; i++) {
    const s = SHOTS[i], x = XFADE[s.id];
    if (x && f >= s.a - x / 2 && f < s.a + x / 2) return [{ id: SHOTS[i - 1].id, alpha: 1 }, { id: s.id, alpha: (f - (s.a - x / 2) + 1) / (x + 1) }];
  }
  return [{ id: shotAt(f).id, alpha: 1 }];
};

// ---------------- story positions (metres; y up, the square is centred on the origin) ----------------
/** the walker crosses the square from left to right at 1.2 m/s */
export const walkerAt = (t: number): V3 => [-4 + 1.2 * t, 0, -3.5]; // behind the kid, clear of the CU camera
export const KID_POS: V3 = [2.2, 0, -1.2];
/** the punch beat: the kid's shock, the camera kick and the flash */
export const PUNCH = FLASH_AT / FPS;

// ---------------- camera ----------------
export type Cam = { pos: V3; look: V3; fov: number; roll: number };
type Framing = Partial<Cam> & { pos: V3; look: V3 };
/** a camera key: from frame f, glide over `dur` frames (default 24) to this framing, or cut to it */
type Key = { f: number; dur?: number; cut?: boolean; s: (f: number) => Framing };
const full = (c: Framing): Cam => ({ fov: 40, roll: 0, ...c });
const mix = (a: Cam, b: Cam, k: number): Cam => ({
  pos: a.pos.map((v, i) => v + (b.pos[i] - v) * k) as V3, look: a.look.map((v, i) => v + (b.look[i] - v) * k) as V3,
  fov: a.fov + (b.fov - a.fov) * k, roll: a.roll + (b.roll - a.roll) * k,
});
const run = (keys: Key[], f: number) => {
  let cur = full(keys[0].s(f));
  for (let i = 1; i < keys.length; i++) {
    const k = keys[i];
    if (f < k.f) break;
    cur = k.cut ? full(k.s(f)) : mix(cur, full(k.s(f)), glide((f - k.f) / (k.dur ?? 24)));
  }
  return cur;
};
/** push-in factor since f0: the subject grows ~rate per frame (0.0015-0.0035 creep, ~0.006 on a punch word) */
const pushK = (f: number, f0: number, rate: number) => Math.exp(-rate * Math.max(0, f - f0));
/** dolly push: the camera slides toward the look point by factor k */
const dolly = (pos: V3, look: V3, k: number, rest: Partial<Cam> = {}): Framing =>
  ({ pos: [look[0] + (pos[0] - look[0]) * k, look[1] + (pos[1] - look[1]) * k, look[2] + (pos[2] - look[2]) * k], look, ...rest });
const T = (f: number) => f / FPS;

const CAMS: Record<number, Key[]> = {
  // 1: establishing wide over the square, slow push
  1: [{ f: 0, s: (f) => dolly([9, 6.5, 14], [0, 1.2, 0], pushK(f, 0, 0.0025), { fov: 42 }) }],
  // 2: eye-level MS tracking the walker, then a glide over to the kid
  2: [
    { f: 60, cut: true, s: (f) => { const w = walkerAt(T(f)); return dolly([w[0] - 1.2, 1.5, w[2] + 4.2], [w[0], 1.25, w[2]], pushK(f, 60, 0.002)); } },
    { f: 96, dur: 22, s: (f) => dolly([KID_POS[0] - 1.5, 1.3, KID_POS[2] + 4.5], [KID_POS[0], 1.0, KID_POS[2]], pushK(f, 96, 0.003)) },
  ],
  // 3: CU of the kid, hard push on the punch word, a small roll
  3: [
    { f: 120, cut: true, s: (f) => dolly([KID_POS[0] - 0.4, 1.0, KID_POS[2] + 2.2], [KID_POS[0], 0.95, KID_POS[2]], pushK(f, 120, 0.0025)) },
    // the punch push: glide from the creep into a faster push (rate 0.006 from the punch) plus a small roll
    { f: FLASH_AT - 2, dur: 12, s: (f) => dolly([KID_POS[0] - 0.4, 1.0, KID_POS[2] + 2.2], [KID_POS[0], 0.95, KID_POS[2]],
      pushK(f, 120, 0.0025) * pushK(f, FLASH_AT - 2, 0.0035), { roll: 0.07 }) },
  ],
  // 4: golden pull-back from the kid to the whole square
  4: [
    { f: 168, s: () => ({ pos: [KID_POS[0] + 2, 1.6, KID_POS[2] + 5], look: [KID_POS[0], 1.0, KID_POS[2]], fov: 40 }) },
    { f: 176, dur: 56, s: () => ({ pos: [6, 11, 18], look: [0, 1.5, 0], fov: 44 }) },
  ],
};

/** impact kicks [time s, gain]: the image offset flips sign every frame and decays to 0 in 7 frames */
const KICKS: [number, number][] = [[PUNCH, 1]];
export const kickAt = (t: number) => {
  let a = 0;
  for (const [t0, g] of KICKS) {
    const n = Math.floor((t - t0) * FPS + 1e-6);
    if (n >= 0 && n < 7) a += g * (n % 2 ? -1 : 1) * (1 - n / 7) ** 1.5;
  }
  return a;
};
/** the camera of shot `id` at frame f (kicks included) */
export const camAt = (id: number, f: number): Cam => {
  const c = run(CAMS[id], f), a = kickAt(T(f));
  if (!a) return c;
  const d: V3 = [c.look[0] - c.pos[0], c.look[1] - c.pos[1], c.look[2] - c.pos[2]];
  const L = Math.hypot(...d), h = Math.hypot(d[0], d[2]) || 1;
  const m = (3 / 640) * Math.tan((c.fov * Math.PI) / 360) * L * a; // metres at the look distance for ~3 px x a
  return { ...c, look: [c.look[0] - (d[2] / h) * m, c.look[1] + 0.6 * m, c.look[2] + (d[0] / h) * m], roll: c.roll + a * 0.004 };
};

// ---------------- depth of field ----------------
// cInf = blur radius in px (at 1920 high) of a point at infinity; 0 = sharp. DOF on ~1/3 of shots (CU/MS beats);
// establishing and wide shots stay sharp. No focus pulls inside a shot: change it at cuts or ramp it with a move.
type Dof = { f: number; dur?: number; cInf: number; focus?: (f: number) => V3 };
const DOF: Dof[] = [
  { f: 0, cInf: 0 },                                                                   // wide: sharp
  { f: 60, cInf: 12, focus: (f) => { const w = walkerAt(T(f)); return [w[0], 1.55, w[2]]; } }, // MS: the walker's eyes
  { f: 96, dur: 22, cInf: 12, focus: () => [KID_POS[0], 1.0, KID_POS[2]] },                    // glide to the kid
  { f: 120, cInf: 16, focus: () => [KID_POS[0], 1.0, KID_POS[2]] },                            // CU: background ~16 px
  { f: 172, cInf: 0 },                                                                 // pull-back: sharp
];
/** the DOF at frame f; with a shot id the table is read inside that shot's frames, so during a crossfade the outgoing
 *  shot keeps its own DOF and the incoming one starts with its own (focus(f) still gets the real frame) */
export const dofAt = (f: number, id?: number) => {
  const s = id === undefined ? undefined : SHOTS.find((x) => x.id === id);
  if (s) f = Math.min(Math.max(f, s.a), s.b - 1);
  let i = 0; while (i + 1 < DOF.length && f >= DOF[i + 1].f) i++;
  const d = DOF[i], p = DOF[Math.max(0, i - 1)];
  const k = d.dur ? Math.min(1, (f - d.f) / d.dur) : 1;
  return { cInf: p.cInf + (d.cInf - p.cInf) * k, focus: d.focus };
};
/** what the lens focuses on: the DOF table's focus point, else the camera's look point */
export const focusAt = (id: number, f: number): V3 => {
  const d = dofAt(f, id);
  return d.focus ? d.focus(f) : camAt(id, f).look;
};
