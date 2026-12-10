// Render a whole Remotion composition (three.js final) in chunks, with a fresh browser and GPU context per chunk.
//
// usage: node scripts/remotion_render.mjs <CompositionId> <video_N> <cut,cut,...> [scale=1.3333]
//   cuts  = the first frame of every chunk after the first; put them where a crossfade starts,
//           so each chunk opens fresh
//   MAX=<frames>  longest chunk (default 300); longer ones are split evenly
//   ENTRY=<file>  render another entry instead of scripts/remotion/index.ts
//
// Why chunks: a long continuous render can lose its WebGL context, at a crossfade or silently partway through
// a long chunk (the GPU context dies without an error and the rest comes out white).
// Writes <video_N>/tmp/chunks/chunk_<first>_<last>.mp4 (chunks already there are skipped, so it resumes)
// and list.txt for `ffmpeg -f concat`. Temp files go to <video_N>/tmp/remotion.
// Always run scan_frames.py on the joined result: a dead GPU context shows up as blank frames.
import fs from "node:fs";
import path from "node:path";

const [comp, video, cutsArg, scale = "1.3333"] = process.argv.slice(2);
if (!comp || !video || cutsArg === undefined) {
  console.error("usage: node scripts/remotion_render.mjs <CompositionId> <video_N> <cut,cut,...> [scale]");
  process.exit(1);
}
const MAX = Number(process.env.MAX || 300);

// temp folder set BEFORE Remotion loads so its bundler picks it up
const TMP = path.resolve(video, "tmp", "remotion").replace(/\\/g, "/");
fs.mkdirSync(TMP, { recursive: true });
process.env.TEMP = process.env.TMP = TMP;
const outDir = path.resolve(video, "tmp", "chunks");
fs.mkdirSync(outDir, { recursive: true });

const { bundle } = await import("@remotion/bundler");
const { renderMedia, selectComposition, ensureBrowser } = await import("@remotion/renderer");
await ensureBrowser();

const chromiumOptions = { gl: "angle" };
const serveUrl = await bundle({
  entryPoint: path.resolve(process.env.ENTRY || "scripts/remotion/index.ts"),
  publicDir: path.resolve("models/assets"),
});
const composition = await selectComposition({ serveUrl, id: comp, chromiumOptions });

/** [first, last] frame pairs: the user's cuts, then any part longer than MAX split into equal chunks. */
function chunks() {
  const cuts = cutsArg.split(",").filter(Boolean).map(Number);
  // a cut that is not an integer, out of range or out of order would give empty or overlapping chunks
  const total = composition.durationInFrames;
  cuts.forEach((c, i) => {
    if (!Number.isInteger(c) || c <= 0 || c >= total || (i > 0 && c <= cuts[i - 1])) {
      console.error(`bad cuts "${cutsArg}": need increasing whole frames between 1 and ${total - 1}`);
      process.exit(1);
    }
  });
  const starts = [0, ...cuts];
  const ends = [...cuts.map((c) => c - 1), composition.durationInFrames - 1];
  const out = [];
  starts.forEach((s, i) => {
    const frames = ends[i] - s + 1;
    const n = Math.ceil(frames / MAX), len = Math.ceil(frames / n);
    for (let k = 0; k < n; k++) out.push([s + k * len, Math.min(ends[i], s + (k + 1) * len - 1)]);
  });
  return out;
}

const pad = (n) => String(n).padStart(4, "0");
const list = [];
for (const [i, [first, last]] of chunks().entries()) {
  const file = path.join(outDir, `chunk_${pad(first)}_${pad(last)}.mp4`);
  list.push(`file '${file.replace(/\\/g, "/")}'`);
  if (fs.existsSync(file)) { console.log("skip", file); continue; }
  const t0 = Date.now();
  await renderMedia({
    composition, serveUrl, chromiumOptions,
    codec: "h264", crf: 16, scale: Number(scale), concurrency: 1, frameRange: [first, last],
    outputLocation: file + ".part.mp4",  // renamed when complete, so a killed chunk is never "done"
    timeoutInMilliseconds: 240000,
    onProgress: ({ renderedFrames }) => {
      if (renderedFrames % 50 === 0) console.log(`chunk ${i} ${first}-${last}: ${renderedFrames}`);
    },
  });
  fs.renameSync(file + ".part.mp4", file);
  console.log(`chunk ${i} done ${first}-${last} in ${((Date.now() - t0) / 1000).toFixed(0)} s`);
}
fs.writeFileSync(path.join(outDir, "list.txt"), list.join("\n") + "\n");
console.log("all chunks done");
