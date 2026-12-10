# Start of every session
- **Read `SKILL.md` (project root) in full before doing anything else**, and again at the start of every video. Follow it and don't go off script: when a request conflicts with the skill, follow the skill and say so. The skill holds every timeless rule (engine split, pipeline, look, story formula, picture, lighting, captions, sound, readability traps); this file holds only what is specific to this project.

# Project rules (user)
- Everything lives in the project root (this folder). Each final video gets its own folder `video_N/`. Numbering restarted at 1 after the cleanup (2026-11-29); the deleted videos in "History" are prefixed "old".
- Reusable video code goes in `models/<name>/`. Check `models/` before building a model.
- **Temp files go only in `video_N/tmp/`:** Remotion temp in `tmp/remotion/`, Blender .blend/frames/export, stills, sheets, logs. Sound caches go in `video_N/audio/_cache/`. Never use the project root, `out/` or the system temp. `tmp/` can be deleted when the video is done.
- The VS Code preview can't play AAC: keep AAC in the deliverable and make an Opus copy in tmp (`ffmpeg -i video_N.mp4 -c:v copy -c:a libopus tmp/video_N_opus.mp4`).

# Workspace
- **Root:** `SKILL.md`, `README.md`, `LICENSE`, `references/` (study material), `templates/` (`threejs/`, `blender/`, `export/`, `audio/`), `scripts/`, `models/`.
- **models/:** `captions/Captions.tsx` + `assets/fonts/Nunito.ttf` (Remotion publicDir = `models/assets`). Every old world was deleted; older notes that name their files are history.
- **Remotion entry:** `scripts/remotion/index.ts` → `scripts/remotion/Root.tsx` (empty: register each video's compositions there).
- **Per video:** `script.md` (facts + sources, script, voice settings, progress log), `voice/`, `audio/`, `video_N.mp4`, `description.md`, `tmp/`.
- **Scripts** (every .py has a usage docstring and `-h`, every .mjs a usage header; shared helpers in `scripts/common.py`):
  - `word_times.py voice.wav script.md words.json` (faster-whisper in ≤10 s pieces cut at pauses, aligned to the script; keys word/start/end);
  - `trim_pauses.py in.wav out.wav --keep T`;
  - `contact_sheet.py out.jpg cols imgs... [--width W] [--dark]`; `compare_sheet.py out.jpg --ours ... --ref ...`;
  - `render_stills.py video_N <world> 5:240,262 6:290 [--scale 0.35 --samples 12]` (export + Blender stills/drafts);
  - `render_shots.py video_N <world> [--max-min 9]` (all final frames, one Blender at a time, resumes);
  - `assemble_film.py <export> <frames> <out.h264> [--patch s:f=a,b,t]`;
  - `scan_frames.py <mp4|frames dir> [--expect N] [--allow f,..]` (blank/frozen/stale; exit 1 on issues);
  - `remotion_stills.mjs <Comp> video_N/tmp/stills/x_ <frames> 0.5` (env ENTRY for a sandbox entry) and `remotion_render.mjs`;
  - `merge_sandboxes.py video_N <world> [cam,world,mat,char]`;
  - `qa_report.py <mp4> <out_dir> [shots.json]` (`story_shots.py` writes shots.json from a story .ts);
  - `study_reference.py <ref.mp4> <out_dir>`.

# Tools
- **Node** 20.19+ or 22.12+; package versions are pinned in `package.json`.
- **Python 3** with numpy, scipy, Pillow and faster-whisper, plus ffmpeg on the PATH. PyAV rejects faster-whisper's decoder, so the scripts decode with ffmpeg.
- **Blender 5.3:** the scripts find it on PATH or at the OS's default install (`scripts/common.py`); the env var `BLENDER` overrides it. Setup and the dedicated-GPU rule: SKILL.md "Engine gotchas".
- **Speeds:** Blender EEVEE 2K ≈ 2.6-5 s/frame (a 45-60 s short ≈ 1-2.5 h). three.js stills at 0.5 ≈ 4-9 s/frame. Captions ≈ 5 min. A still fix round takes minutes.

# Videos (project notes: topic, date, results)
- **video_1:** the Walkie-Talkie (20 Fenchurch Street) melting a parked car, 2026-12-10, 55 s, set "street" in `models/walkie/`. The first video made from a fresh clone: that run added the toon kit to the templates and fixed the relative export path and the sheet tools.

# History: OLD videos (folders deleted; their learnings live in the skill)
- **old video_1:** bridge test, picture only.
- **old video_2:** Leaning Tower of Pisa, uploaded 2026-11-23. 87 s, 114 % average view percentage. YouTube Studio: keep the paradox hook, the style and the punchy narration; go 45-60 s, loop seamlessly, add visual callouts, trim pauses.
- **old video_3:** Venice on an upside-down forest, 2026-11-24. Retention dropped when the explanation started (the hook was answered too early).
- **old video_4:** WWII gear/flap switches (Chapanis), 2026-11-25, ~30K views. 89 % average view duration (49 of 55 s): viewers left in the last 6 s (fact epilogue + weak loop seam). The user called its look "amazingly done".
- **old video_5:** Henry "Box" Brown (1849), 2026-11-27. It flopped; the user blames the topic and the lack of fast motion and zooms.
- **old video_6:** "Why Perfect Railroads Don't Work", 2026-11-28, a licensed shot-for-shot remake of the user's reference (the quality bar) with a new script and cast. The quality gap against the reference was "huge".
- **old video_7:** old video_6 rebuilt in Blender, 2026-11-29. Only modestly better; the user puts that down to free-website textures. Other gaps: volumetric smoke, motion blur, composition.
