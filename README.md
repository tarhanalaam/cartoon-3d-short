# Claude Animated Shorts

The free Claude skill from the video **"How to Make Viral Animated Shorts Using Claude (Full Workflow)"**.

**Used by YouTubers with MILLIONS OF VIEWS.**

It makes 45-60 s vertical story shorts: flat 2D cartoon characters in a cinematically lit 3D world painted in flat colours with ink outlines, with fast cameras, voice narration, one-word captions, synthesized sound effects and an original score. Everything is made on your own PC, with no AI video generator and no downloaded assets.

**Example output:** [watch a short made with this skill](https://www.youtube.com/shorts/7xS87iActkU)

[![A short made with this skill](https://img.youtube.com/vi/7xS87iActkU/hqdefault.jpg)](https://www.youtube.com/shorts/7xS87iActkU)

**Hybrid engine:**
- **three.js + Remotion** drive the story: timing, cameras, characters, card drawing, quick animatic stills and a per-frame state export.
- **Blender (EEVEE)** builds the detailed procedural world and renders the final frames.
- **Remotion** renders the transparent caption overlay; Python + ffmpeg make the sound and assemble the film.

## What's inside
| Path | What it is |
|---|---|
| `SKILL.md` | The skill itself: rules, engine split, pipeline, captions, Blender look values, gotchas, story formula, camera, lighting and readability rules |
| `templates/threejs/` | The three.js kit (character drawing, cards, set pieces, shading, ink, lens blur, grade) and a small demo short (`story.ts`, `world.ts`, `Short.tsx`) |
| `templates/blender/` | The Blender world package: procedural materials + haze, render look, per-frame posing, world build + ground bake, shot renderer (with a demo set) |
| `templates/export/` | The three.js → Blender exporter (headless, no WebGL), the `groundAt` helper and a demo world entry |
| `templates/audio/` | The synthesized sound: SFX, score and the mix with ducking and loudness |
| `scripts/` | Word timings, pause trim, Blender stills and final-frame drivers, contact and side-by-side sheets, film assembly, frame scan, QA and reference study; `scripts/remotion/` is the Remotion entry |
| `models/` | Shared Remotion assets (the Nunito caption font) and the caption overlay; each new world goes here |

## Requirements
- Windows, macOS or Linux (developed and tested on Windows). The scripts find Blender and Node on your PATH or at their default install locations; set the `BLENDER` or `NODE_DIR` environment variable if yours are elsewhere.
- [Blender](https://www.blender.org/) 5.3 (run with `--gpu-backend opengl`, or `metal` on macOS), a dedicated GPU recommended (EEVEE takes ~2.6-5 s per 2K frame on a 4 GB laptop GPU, so a 45-60 s short renders in ~1-2.5 h).
- Node 20.19+ or 22.12+, and `npm install` in this folder (versions are pinned in `package.json`).
- Python 3 with numpy, scipy, Pillow and faster-whisper, plus ffmpeg on the PATH.

## Install
1. Copy this folder to `~/.claude/skills/cartoon-3d-short/` (clone it there, or download the ZIP) and run `npm install` in it.
2. Run `npx remotion browser ensure` to download Remotion's headless browser. It prints the browser's path: if your PC has two GPUs, set that `.exe` and Blender's to the dedicated GPU (on Windows: Settings → Display → Graphics → High performance). Redo this after every Remotion upgrade, because the path changes.
3. In Claude Code, say: *"Use the cartoon short skill and make a short about …"*.

## How it runs
Claude follows `SKILL.md`:
1. Topic and facts, then the script and the voice; the word timings come from the voice.
2. The story, cameras and characters in three.js, with timing and framing checked on quick Blender draft stills.
3. The world built in Blender and the story exported to it, then look stills checked side by side against your reference.
4. The final Blender frames, assembled with the captions and the sound mix into a 1440x2560 mp4.

Each video lives in its own `video_N/` folder, with every temp file in `video_N/tmp/`.

## Notes
- Story, characters, voice and every asset should be your own. Use references for the look, never the content.
- `references/` holds style-study material: frames, contact sheets and measurements of reference shorts, plus the study tools in `references/study/tools/`. Build your own from videos you are allowed to study. In `video_N/` folders, git ignores the temp files, voice takes and media (see `.gitignore`).

## License
Code and docs: MIT (see `LICENSE`). The Nunito font in `models/assets/fonts/` is under the SIL Open Font License (`OFL-Nunito.txt`). Reference videos, frames and transcripts in `references/` belong to their creators and are covered by neither licence.
