// Scene-state exporter page: runs the world's three.js story in a headless page WITHOUT rendering and posts the
// per-frame state to export_server.mjs. Blender (templates/blender) rebuilds the world natively and applies it.
//
// Contract for the world entry ("@world", e.g. models/<world>/exportable.ts):
//   export const SHOTS: { id: number; a: number; b: number; set: string; rig: string; sun?: [number, number, number] }[]
//       frames [a, b); set = Blender collection set_<set>; rig = look.py RIGS key; sun = optional per-shot override
//   export const XFADE: Record<number, number>     frames of crossfade INTO shot id (0/absent = hard cut)
//   export const FLASH_AT?: number | number[]      optional white flash(es): 4 frames 1 / .75 / .45 / .2 (assemble_film.py)
//   export async function init(): Promise<{ scene: THREE.Scene; camera: THREE.PerspectiveCamera }>
//   export function pose(id: number, f: number): { focus: number; cInf: number; extra?: Record<string, unknown> }
//       poses scene + camera for frame f of shot id; focus = metres along the view axis; cInf = blur px at 1920 high
// Tagging in the scene graph:
//   mesh.userData.card = { key, kind: "actor" | "cut" | "soft" }   material.map = CanvasTexture (our own drawing);
//       key must change whenever the drawing changes (pose/expression/frame), it names the PNG once (with the canvas
//       size). material.opacity is exported (fades). Multiply-blended cards (contact-shadow blobs) are skipped:
//       Blender casts real shadows.
//   obj.userData.bl = "name"     -> objs[name] = world matrix (null when hidden) -> Blender object dyn_<name>
//   light.userData.bl = "name"   -> lights[name] = { p, c, i, d } (null when off) -> Blender light L_<name>
import * as THREE from "three";
// @ts-ignore "@world" is an esbuild alias set by export_server.mjs (tsc can't resolve it)
import * as WorldEntry from "@world";

type Shot = { id: number; a: number; b: number; set: string; rig: string; sun?: [number, number, number] };
interface Entry {
  SHOTS: Shot[];
  XFADE: Record<number, number>;
  FLASH_AT?: number | number[];
  init(): Promise<{ scene: THREE.Scene; camera: THREE.PerspectiveCamera }>;
  pose(id: number, f: number): { focus: number; cInf: number; extra?: Record<string, unknown> };
}
const W = WorldEntry as unknown as Entry;

// ---- posting to the server
const post = (url: string, body: BodyInit) => fetch(url, { method: "POST", body }).then((r) => { if (!r.ok) throw new Error(url + " " + r.status); });
const log = (s: string) => post("/log", s);
const r5 = (x: number) => Math.round(x * 1e5) / 1e5;  // 5 decimals keeps the JSON small
const mat = (o: THREE.Object3D) => o.matrixWorld.elements.map(r5);
// 64-bit string hash (cyrb53-style): names each card PNG by its drawing key
const hashStr = (s: string) => {
  let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
  for (let i = 0; i < s.length; i++) { const c = s.charCodeAt(i); h1 = Math.imul(h1 ^ c, 2654435761); h2 = Math.imul(h2 ^ c, 1597334677); }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (h2 >>> 0).toString(16).padStart(8, "0") + (h1 >>> 0).toString(16).padStart(8, "0");
};
// ---- card images: each distinct drawing is sent once
const sent = new Set<string>();
async function sendTex(key: string, tex: THREE.Texture) {
  const cv = tex.image as HTMLCanvasElement;
  const h = hashStr(`${key}@${cv.width}x${cv.height}`);  // same key at another resolution = another PNG
  if (sent.has(h)) return h;
  sent.add(h);
  const blob: Blob = await new Promise((res) => cv.toBlob((b) => res(b!), "image/png"));
  await post(`/tex?h=${h}`, blob);
  return h;
}
// visible only if the object and all its parents are
const shown = (o: THREE.Object3D | null): boolean => { for (; o; o = o.parent) if (!o.visible) return false; return true; };

async function main() {
  try {  // the caption/sign font for canvas text
    const face = new FontFace("CaptionFont", "url(/assets/fonts/Nunito.ttf)", { weight: "200 1000" });
    (document.fonts as unknown as { add: (x: FontFace) => void }).add(await face.load());
  } catch { await log("font not loaded"); }
  const { scene, camera } = await W.init();
  const q = new URLSearchParams(location.search);
  const ids = (q.get("shots") ?? W.SHOTS.map((s) => s.id).join(",")).split(",").map(Number);
  const index = W.SHOTS.map((s) => ({ id: s.id, a: s.a, b: s.b, set: s.set, rig: s.rig, xf: W.XFADE[s.id] ?? 0 }));
  const flash = W.FLASH_AT == null ? [] : ([] as number[]).concat(W.FLASH_AT);
  await post("/index", JSON.stringify({ total: Math.max(...W.SHOTS.map((s) => s.b)), shots: index, flash }));
  const wp = new THREE.Vector3();
  // per shot: pose every frame, collect cards / named objects / named lights, post the shot's frame list
  for (const id of ids) {
    const k = W.SHOTS.findIndex((s) => s.id === id), s = W.SHOTS[k], next = W.SHOTS[k + 1];
    const f0 = Math.max(0, s.a - Math.floor((W.XFADE[id] ?? 0) / 2));
    const f1 = s.b + (next ? Math.ceil((W.XFADE[next.id] ?? 0) / 2) : 0);  // frames [f0, f1) incl. crossfade margins
    const frames: unknown[] = [];
    for (let f = f0; f < f1; f++) {
      const p = W.pose(id, f);
      scene.updateMatrixWorld(true); camera.updateMatrixWorld(true);
      const cards: unknown[] = [], objs: Record<string, unknown> = {}, lights: Record<string, unknown> = {};
      const todo: Promise<void>[] = [];
      scene.traverse((o) => {
        const u = o.userData;
        if (u.card && (o as THREE.Mesh).isMesh) {
          const m = o as THREE.Mesh, mt = m.material as THREE.MeshBasicMaterial, tex = mt.map;
          if (!shown(o) || !tex || mt.blending === THREE.MultiplyBlending) return;
          const a = mt.transparent ? r5(mt.opacity) : 1;
          if (a <= 0) return;
          m.geometry.computeBoundingBox(); const bb = m.geometry.boundingBox!;
          todo.push(sendTex(u.card.key, tex).then((h) => { cards.push({ t: h, m: mat(o), g: [bb.min.x, bb.min.y, bb.max.x, bb.max.y].map(r5), kind: u.card.kind ?? "actor", a }); }));
        }
        if (typeof u.bl === "string") {
          const l = o as THREE.PointLight;
          if (l.isLight) {
            o.getWorldPosition(wp);
            lights[u.bl] = shown(o) && l.intensity > 0 ? { p: [r5(wp.x), r5(wp.y), r5(wp.z)], c: [l.color.r, l.color.g, l.color.b].map(r5), i: l.intensity, d: l.distance } : null;
          } else objs[u.bl] = shown(o) ? mat(o) : null;
        }
      });
      await Promise.all(todo);
      frames.push({ f, shot: id, set: s.set, rig: s.rig, sun: s.sun ?? null, cam: { m: mat(camera), fov: camera.fov },
        focus: r5(Math.max(0.3, p.focus)), cInf: p.cInf, cards, objs, lights, extra: p.extra ?? {} });
    }
    await post(`/shot?id=${id}`, JSON.stringify(frames));
    await log(`shot ${id} frames ${f0}-${f1 - 1}, cards so far ${sent.size}`);
  }
  await post("/done", "ok");
}
main().catch((e) => log("ERROR " + (e?.stack ?? e)).then(() => post("/done", "fail")));
