// Export a world's three.js story as per-frame scene state for Blender.
//
// usage (from the project root): node models/<world>/export/export_server.mjs models/<world>/exportable.ts video_N/tmp/export [shots]
//   shots: optional comma-separated ids, e.g. 1,2,3 (default all)
//
// 1. Bundles export_page.ts with esbuild ("@world" = your entry, "remotion" = a tiny staticFile shim).
// 2. Serves it plus models/assets on a free local port and opens it in Remotion's chrome-headless-shell
//    (no WebGL needed: the page only walks the scene graph and draws Canvas2D cards).
// 3. Writes what the page posts: <outDir>/shots/<id>.json (frame states), <outDir>/cards/<hash>.png (card images),
//    <outDir>/shots.json (the index scripts/assemble_film.py reads).
// Exits 0 on success, 1 on any page error, a Chrome crash or a timeout (EXPORT_TIMEOUT_MIN, default 45), 2 on bad usage.
// Needs esbuild (installed with Remotion) and Remotion's chrome-headless-shell (downloaded on first use).
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { spawn } from "node:child_process";
import { build } from "esbuild";

const HERE = import.meta.dirname;
const ROOT = path.resolve(process.cwd());
const entry = path.resolve(process.argv[2] ?? "");
const out = path.resolve(process.argv[3] ?? "");
const shots = process.argv[4] ?? "";
if (!fs.existsSync(entry) || !process.argv[3]) { console.error("usage: export_server.mjs <world entry .ts> <outDir> [shots]"); process.exit(2); }
fs.mkdirSync(path.join(out, "shots"), { recursive: true });
fs.mkdirSync(path.join(out, "cards"), { recursive: true });

const shim = path.join(out, "remotion-shim.js");
// everything from the real "remotion" (interpolate, Easing, random, ...), with staticFile pointed at this server
const remotionEsm = path.join(ROOT, "node_modules/remotion/dist/esm/index.mjs").replace(/\\/g, "/");
fs.writeFileSync(shim, `export * from "${remotionEsm}";\nexport const staticFile = (p) => '/assets/' + p;\n`);
await build({
  entryPoints: [path.join(HERE, "export_page.ts")], bundle: true, format: "esm", outfile: path.join(out, "bundle.js"),
  alias: { remotion: shim, "@world": entry }, nodePaths: [path.join(ROOT, "node_modules")], logLevel: "warning", target: "es2022",
});
// The error hooks load BEFORE the bundle, so a world that throws at import time still reports instead of hanging.
const html = `<!doctype html><meta charset="utf-8"><body><script>
const fail = (m) => fetch("/done", { method: "POST", body: "fail " + m });
addEventListener("error", (e) => fail(e.message + " @ " + e.filename + ":" + e.lineno));
addEventListener("unhandledrejection", (e) => fail(String(e.reason && (e.reason.stack || e.reason))));
</script><script type="module" src="/bundle.js"></script>`;
const TIMEOUT_MIN = Number(process.env.EXPORT_TIMEOUT_MIN ?? 45);
const ASSETS = path.join(ROOT, "models/assets");
const mime = { ".js": "text/javascript", ".png": "image/png", ".jpg": "image/jpeg", ".ttf": "font/ttf", ".json": "application/json" };
let chrome, failed = false;
// a path from a request, resolved inside dir; null if it would escape it
const inside = (dir, name) => {
  if (!name) return null;
  const p = path.resolve(dir, name);
  return p.startsWith(path.resolve(dir) + path.sep) ? p : null;
};
const body = (req) => new Promise((res) => { const c = []; req.on("data", (d) => c.push(d)); req.on("end", () => res(Buffer.concat(c))); });
// POST = data from the page (written to outDir); GET = the page, its bundle and models/assets
const srv = http.createServer(async (req, res) => {
  const u = new URL(req.url, "http://x");
  if (req.method === "POST") {
    const b = await body(req);
    const save = (dir, name, ext) => {
      const p = name && inside(path.join(out, dir), name + ext);
      if (!p) { res.statusCode = 400; res.end(); return false; }
      fs.writeFileSync(p, b); return true;
    };
    if (u.pathname === "/tex") { if (!save("cards", u.searchParams.get("h"), ".png")) return; }
    else if (u.pathname === "/shot") { if (!save("shots", u.searchParams.get("id"), ".json")) return; }
    else if (u.pathname === "/index") fs.writeFileSync(path.join(out, "shots.json"), b);
    else if (u.pathname === "/log") console.log(b.toString());
    else if (u.pathname === "/done") {
      failed = b.toString() !== "ok"; console.log("DONE", b.toString()); res.end("ok");
      chrome?.removeAllListeners("exit"); chrome?.kill(); srv.close(); setTimeout(() => process.exit(failed ? 1 : 0), 200); return;
    }
    res.end("ok"); return;
  }
  let file = null;
  if (u.pathname === "/") { res.setHeader("content-type", "text/html"); res.end(html); return; }
  if (u.pathname === "/bundle.js") file = path.join(out, "bundle.js");
  else if (u.pathname.startsWith("/assets/")) {
    try { file = inside(ASSETS, decodeURIComponent(u.pathname.slice(8))); } catch { file = null; }
  }
  if (!file || !fs.existsSync(file) || !fs.statSync(file).isFile()) { res.statusCode = 404; res.end(); return; }
  res.setHeader("content-type", mime[path.extname(file)] ?? "application/octet-stream");
  fs.createReadStream(file).pipe(res);
});
// the Chrome profile is scratch: remove it however the export ends (Windows may still lock a file: best effort)
process.on("exit", () => { try { fs.rmSync(path.join(out, "chrome-profile"), { recursive: true, force: true, maxRetries: 10, retryDelay: 100 }); } catch {} });
// Remotion's chrome-headless-shell for this platform: downloaded into node_modules/.remotion on a fresh install
const { ensureBrowser } = await import("@remotion/renderer");
const browser = await ensureBrowser();
if (!("path" in browser)) { console.error("could not get Remotion's chrome-headless-shell"); process.exit(1); }
const exe = browser.path;
srv.listen(0, "127.0.0.1", () => {
  const port = srv.address().port;
  const prof = path.join(out, "chrome-profile");
  chrome = spawn(exe, [`--user-data-dir=${prof}`, "--no-first-run", "--disable-gpu", "--js-flags=--max-old-space-size=6000",
    "--remote-debugging-port=0", `http://127.0.0.1:${port}/${shots ? "?shots=" + shots : ""}`], { stdio: "ignore" });
  chrome.on("exit", (code) => { console.error(`chrome exited (code ${code}) before the export finished`); process.exit(1); });
  chrome.on("error", (e) => { console.error("chrome failed to start:", e.message); process.exit(1); });
  setTimeout(() => {
    console.error(`export timed out after ${TIMEOUT_MIN} min (EXPORT_TIMEOUT_MIN)`);
    chrome?.removeAllListeners("exit"); chrome?.kill(); process.exit(1); // without the "chrome exited" message
  }, TIMEOUT_MIN * 60000).unref();
  console.log("exporting on port", port);
});
