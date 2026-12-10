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

## Quick start
1. Install the [requirements](#requirements), then follow [Install](#install): clone this repo into your Claude skills folder and run `npm install`.
2. Open Claude Code in the folder and say: *"Use the cartoon short skill and make a short about …"*. Or ask it to suggest topics.
3. Give it a reference short for the look. See [the tip below](#tip-give-a-reference-for-every-video).
4. Claude checks the facts and writes `video_N/script.md` with the script and the voice settings. Record the voice with any text-to-speech tool or your own voice, save it as an mp3, and tell Claude where it is.
5. Claude builds the world, checks draft stills, renders the final frames (~1-2.5 h), then adds the sound and captions.
6. Your short is `video_N/video_N.mp4`, and `video_N/description.md` has the text for the upload.

## Tip: give a reference for every video
The skill's quality bar is a reference short that you choose. Give Claude one for each video: a short in the style you want, saved as a local mp4 that you're allowed to study. Pick one whose setting and mood are close to the new story, such as a night city, a sunny street or an interior. Then say what to match, for example: *"Match the lighting and camera moves of this reference: path/to/ref.mp4"*.

Claude measures the reference into `video_N/tmp/` with `scripts/study_reference.py`: camera motion, dissolves, shot lengths, colour and labelled frame sheets. It then judges its look stills side by side with the reference before the final render. Without a reference, it can only check against the general rules in `SKILL.md`.

Use references for the look only: the story, characters and assets stay your own. The study output stays private in `tmp/`, which git ignores.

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
