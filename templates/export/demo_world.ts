// Minimal "@world" entry for testing the export -> Blender pipeline end to end (two shots, one crate, one card).
// A real world exports the same shape from models/<world>/exportable.ts (contract: the header of export_page.ts).
import * as THREE from "three";

export const SHOTS = [{ id: 1, a: 0, b: 12, set: "demo", rig: "day" }, { id: 2, a: 12, b: 24, set: "demo", rig: "golden" }];
export const XFADE: Record<number, number> = { 2: 4 };  // 4-frame dissolve into shot 2
export const FLASH_AT = 3;

let scene: THREE.Scene, camera: THREE.PerspectiveCamera, crate: THREE.Object3D, card: THREE.Mesh, tex: THREE.CanvasTexture;
let cv: HTMLCanvasElement;

function drawCard(blink: boolean) {  // stand-in for a real cast drawing: a bean head on a 600x1000 canvas, soles at y 975
  const g = cv.getContext("2d")!;
  g.clearRect(0, 0, 600, 1000);
  g.lineWidth = 14; g.strokeStyle = "#241726"; g.fillStyle = "#f6d7b8";
  g.beginPath(); g.ellipse(300, 300, 170, 185, 0, 0, Math.PI * 2); g.fill(); g.stroke();
  g.beginPath(); g.moveTo(300, 485); g.lineTo(300, 760); g.moveTo(300, 760); g.lineTo(230, 975); g.moveTo(300, 760); g.lineTo(370, 975); g.stroke();
  g.fillStyle = "#241726";
  for (const x of [250, 350]) { g.beginPath(); if (blink) g.rect(x - 22, 285, 44, 8); else g.ellipse(x, 290, 18, 26, 0, 0, Math.PI * 2); g.fill(); }
  tex.needsUpdate = true;
}

export async function init() {
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(40, 9 / 16, 0.1, 4000);
  crate = new THREE.Object3D(); crate.userData.bl = "crate"; scene.add(crate);
  cv = document.createElement("canvas"); cv.width = 600; cv.height = 1000;
  tex = new THREE.CanvasTexture(cv);
  const geo = new THREE.PlaneGeometry(0.9, 1.5); geo.translate(0, 0.75 - 0.0375, 0);  // soles at local y 0
  card = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ map: tex, transparent: true }));
  card.userData.card = { key: "demo:open", kind: "actor" };
  scene.add(card);
  return { scene, camera };
}

export function pose(_id: number, f: number) {
  const t = f / 30;
  crate.position.set(1.4, 0, -0.5); crate.rotation.y = t * 1.5;
  card.position.set(-0.6, 0.3, 0);
  const blink = f % 12 > 9;
  card.userData.card.key = blink ? "demo:blink" : "demo:open";
  drawCard(blink);
  camera.position.set(Math.sin(t * 0.6) * 2, 1.6, 5.5 - t);  // push-in
  camera.lookAt(0, 1.0, 0);
  card.quaternion.copy(camera.quaternion);  // billboard (yaw-only in a real cast.ts)
  return { focus: camera.position.distanceTo(card.position), cInf: 8 };
}
