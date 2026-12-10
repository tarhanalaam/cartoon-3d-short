// Render single frames of a Remotion composition as JPEGs (three.js story checks, cards, animatic stills).
//
// usage: node scripts/remotion_stills.mjs <CompositionId> <outPrefix> <frame,frame,...> [scale=0.5]
//   writes <outPrefix><frame>.jpg for each frame, e.g. video_1/tmp/stills/x_ -> video_1/tmp/stills/x_240.jpg
//   ENTRY=<file>        render another entry (e.g. a look-match sandbox) instead of scripts/remotion/index.ts
//   REMOTION_TMP=<dir>  override the temp folder
//
// The project is bundled once and every still reuses it; WebGL runs on the GPU through ANGLE.
// No browserExecutable: Remotion uses its own chrome-headless-shell (the installed Chrome trips the
// Cold Turkey blocker on this machine).
// Temp files (each bundle copies the public dir) go to <video_N>/tmp/remotion, taken from the output prefix,
// because every temp file of a video lives under its video_N folder.
import fs from "node:fs";
import path from "node:path";

const [comp, prefix, framesArg, scale = "0.5"] = process.argv.slice(2);
if (!comp || !prefix || !framesArg) {
  console.error("usage: node scripts/remotion_stills.mjs <CompositionId> <outPrefix> <frame,frame,...> [scale]");
  process.exit(1);
}

// temp folder: <video_N>/tmp/remotion, set BEFORE Remotion loads so its bundler picks it up
const outAbs = path.resolve(prefix).replace(/\\/g, "/");
const video = outAbs.match(/^(.*\/video_\d+)\//);
if (!process.env.REMOTION_TMP && !video) {
  console.error("the output prefix must be inside a video_N folder, e.g. video_1/tmp/stills/x_");
  process.exit(1);
}
const TMP = process.env.REMOTION_TMP || `${video[1]}/tmp/remotion`;
fs.mkdirSync(TMP, { recursive: true });
process.env.TEMP = process.env.TMP = TMP;
fs.mkdirSync(path.dirname(path.resolve(prefix)), { recursive: true });

const { bundle } = await import("@remotion/bundler");
const { renderStill, selectComposition, ensureBrowser } = await import("@remotion/renderer");
await ensureBrowser();

const chromiumOptions = { gl: "angle" };
const serveUrl = await bundle({
  entryPoint: path.resolve(process.env.ENTRY || "scripts/remotion/index.ts"),
  publicDir: path.resolve("models/assets"),
});
const composition = await selectComposition({ serveUrl, id: comp, chromiumOptions });
const onBrowserLog = (log) => {
  if (log.type === "error" || log.type === "warning") console.log(`[${log.type}]`, log.text.slice(0, 300));
};

for (const frame of framesArg.split(",").map(Number)) {
  const t0 = Date.now();
  await renderStill({
    composition, serveUrl, frame, chromiumOptions, onBrowserLog,
    output: `${prefix}${frame}.jpg`, imageFormat: "jpeg", jpegQuality: 88, scale: Number(scale),
    timeoutInMilliseconds: 180000,
  });
  console.log("still", frame, ((Date.now() - t0) / 1000).toFixed(1) + "s");
}
