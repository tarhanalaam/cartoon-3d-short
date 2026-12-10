---
name: cartoon-3d-short
description: Make a 45-60 s vertical cartoon story short: flat 2D bean-head character cards in a cinematically lit 3D world painted in flat colours with ink outlines, with fast cameras, voice narration, one-word captions, synthesized SFX and an original score. Hybrid engine. three.js + Remotion (TypeScript) drives the story (timing, cameras, cast, card drawing, per-frame state export); Blender (Python, EEVEE) builds the world and renders the look stills and the final; Remotion renders the caption overlay. Use when the user asks for a video "in that cartoon 3D style", a history/science story short with cartoon characters in 3D, or says "use the cartoon short skill".
---

# Cartoon 3D story short (three.js story + Blender world)

Every frame is made on this PC, with no AI video generator. The rules come from YouTube Studio feedback and the reference studies in `references/`.

## Rules (always)
<!-- Non-negotiables. Every other section assumes these. -->
- **Ours only.** Story, characters, voice and every asset are ours: no textures, models or sounds from free sites (Poly Haven, Kenney, any CC0 site). Fonts (Nunito) are the one exception. *Why:* scanned textures barely helped; the user expects parts built for the video.
- **Content:** English. Real facts and jokes, checked in several sources; disputed facts stay out. The voice keeps one steady tone.
- **Save** after every step.
- **Look:** flat 2D character cards with drawn outlines, in a world painted in flat colours + ink outlines (never realistic PBR), built with the toon kit.
- **Text:** a one-word caption overlay. Facts are in-world callouts (signs, counters, stamps, gauges), never floating labels.
- **Output:** 1440x2560, 30 fps. Music 18-21 LU under the voice with a -6 dB speech duck; master -15 LUFS / -1.2 dBTP.
- **Quality bar** = the user's reference short. Judge stills side by side with it, not by scores (4-6/10 once hid a large gap). One Opus max look check on stills per video, then fix: no second audit.
- **Working with the user:** honest time estimates up front (say why a step is slow, offer cheaper options); a one-line update before and during every long step (renders, encodes, sound). Before calling a video done, check what the user would notice: blank or white frames, unreadable gags, sticker-like props, cutout plants, sunk feet, legs through seats (all caught after delivery once).
- **Test videos** are picture only: no sound, QA or audits unless asked.

## Engine split
<!-- Which tool owns which part, and the only contracts that couple them. -->
| Part | Tool | Why |
|---|---|---|
| Story timing, cameras, cast animation, moving props, card drawing | three.js + Remotion (TS, `models/<world>/`) | stills in seconds, Canvas2D card drawing, proven story code |
| World geometry, materials, light, look stills, final frames | Blender 5.3 EEVEE (Python, `models/<world>/bl/`) | GI, soft shadows, haze, real 3D detail |
| Captions | Remotion 2D (`models/captions/Captions.tsx`) | transparent ProRes overlay |
| Sound | Python (`templates/audio/`) | synthesized SFX + score locked to the story frames |
| Assembly | Python + ffmpeg | crossfades, overlay, mux, frame scan |

**Contracts** (the only coupling):
- **Coordinates:** three.js is y-up; Blender puts everything under a root empty rotated +90° about X, so exported matrices apply as `C @ M`.
- **`ground.json`** (baked by build_world): heightmap of the walkable tops. `export/ground.ts` (`makeGroundAt`) reads it so card soles stand on the real surface (cards at y 0 sank into ballast).
- **Export** (`templates/export/`: export_page.ts + export_server.mjs): esbuild bundles the story code, a node server serves it + `models/assets`, and Remotion's chrome-headless-shell runs it with NO WebGL (scene graph only). It writes to `tmp/export/`:
  - `shots/<id>.json`, per frame: shot, set, rig, camera matrix, fov, focus, cInf, cards (PNG hash, matrix, bounds, kind), named objects and lights, `extra`;
  - `cards/<hash>.png` at the card canvas's resolution (cast.ts picks it from the distance to the lens);
  - `shots.json`, the index read by assemble_film.py and the sound.

  The entry exports `SHOTS`, `XFADE`, `init()`, `pose(id, f)`, optionally `FLASH_AT`, a per-shot `sun` and `pose().extra`. Full contract: the header of `export_page.ts`; working example: `demo_world.ts`.
- **Names:** a moving three.js object gets `userData.bl = "x"` → Blender twin `dyn_x`; a light gets `userData.bl` → `L_x`; a card mesh gets `userData.card = {key, kind}`. three.js computes the transforms, Blender applies them.
- **Templates** (each tested end to end on its demo):
  - `templates/blender/` → `models/<world>/bl/`: geometry, materials (HAZE + procedural presets), toon (the toon + ink kit: `toon_mat`, `ink_edges`, `ink_hull`), look, frame_state, world (demo set: replace it), build_world, render_shot;
  - `templates/threejs/`: the kit (toon.ts drawing, cast.ts cards, build.ts/paint.ts set pieces, shade/cardshade/ink/lensblur/grade/lights) + a small demo short (`story.ts`, `cast.ts` stage, `world.ts`, `Short.tsx`);
  - `templates/audio/`: timeline, music, sfx, mix + the dsp / instruments / sfx_gen libraries;
  - `templates/export/` → `models/<world>/export/`, plus `ground.ts`;
  - `scripts/assemble_film.py`, `scripts/scan_frames.py`.

## Pipeline
<!-- The steps of one video, in order. Paths are relative to the project root. -->
1. **Topic.** One surprising true story with a visible physical cause and effect, plus an everyday analogy that explains it. It must allow fast motion, push-ins and physical gags, appeal widely and give a paradox title. Push back on weak topics before any research and offer stronger ones (weak topics flop); build one only if the user insists. Facts with sources go at the top of `video_N/script.md`.
2. **Plan mode** for a new short: facts, script, shot list (per shot: camera move, expression swaps, callout, gag, light), world, cast, props, sound events, time estimate. Build only after approval (wait for "GO" if asked); once the script is approved, just do it. Re-renders and small fixes skip plan mode.
3. **Script:** the Story formula, ~2.6 words/s, 45-60 s (120-150 words), in `script.md` as ONE paste-ready code block (no channel names) plus the voice settings.
4. **Voice:** ElevenLabs Eleven v3, stability Natural 0.5, similarity 0.75, style 0, speaker boost on, speed 1.2. Audio tags (`[chuckles] [sighs] [laughs] [deadpan]`) work only in v3/v4 (`[gasps]` isn't official). The user drops the take in `video_N/voice/`: convert to `voice.wav` (48 kHz) → `python scripts/trim_pauses.py` (pauses ~0.28 s, longer only for a deadpan beat) → `python scripts/word_times.py voice.wav script.md words.json` → hand-fix around tags and pauses. If the take runs long, fit the picture to it: no new takes (they cost credits).
5. **Story (three.js):** start from the newest world in `models/`, else `templates/threejs/`:
   - `story.ts`: `SHOTS` (frames, light, set, rig), `XFADE`, `FLASH_AT`, camera keys with `glide` moves, push-ins and kicks (`camAt`), the DOF table (`dofAt`), story positions; timed to words.json;
   - `toon.ts`: cast drawing (`Pen`, `bodyFront` / `bodySide` on a 600x1000 canvas, outfits, expressions, fx sprites);
   - `cast.ts`: cards (`Pool`, `Actor`, `Fx`), lighting, blinks, contact shadows, `stage(id, t, cam)` (who is where per shot);
   - `world.ts` + `build.ts` / `paint.ts`: the three.js set for story stills (sky, sun rig, houses, plants, banners);
   - `Short.tsx`: the Remotion composition + post chain (ink, lens blur, bloom, grade);
   - `exportable.ts` (from `templates/export/demo_world.ts`): the export entry for Blender.

   Bigger worlds split further (a shots file per act, a word clock from words.json, a figure file). Every reaction lands 0-3 f before its word. Check timing and framing on Blender drafts, not a Remotion animatic: `scripts/render_stills.py` or `scripts/render_shots.py --out video_N/tmp/draft --scale 0.3 --samples 8` (drafts at scale 0.25-0.35 take <1 s/frame). Never draft into `frames/`: the final run skips existing PNGs.
6. **World (Blender):** `blender -b --gpu-backend opengl -P models/<world>/bl/build_world.py -- video_N/tmp/world.blend` writes the .blend (temp) and `models/<world>/ground.json` (code data). `bl/world.py build()` holds the sets; render_shot stops on an unknown set name.
   - **Sets:** one `set_<name>` collection each, far apart; hide inactive sets and their lights per shot.
   - **Geometry** in code (numpy → `from_pydata`/bmesh), a fine grid only where cameras work. Carve real relief (lips, undercuts, gullies, erosion); bake occlusion into vertex colours.
   - **Materials:** the TOON group over vertex colour `Col`, patterns painted from metre UVs; every material ends in HAZE.
   - **Small repeated things** (stones, coins, leaves, grass, rivets): geometry-nodes instances with per-instance colour, scale and tilt.
   - **Walkable surfaces:** `["walkable"] = True` (`heightfield()` sets it); build_world bakes them into `ground.json`.
7. **Export:** `node models/<world>/export/export_server.mjs models/<world>/exportable.ts video_N/tmp/export [shots]` from the root; re-run after any story change. `bl/frame_state.py` applies one frame's state; world-specific motion goes in `world.register_hooks()`, reading `fr["extra"]`.
8. **Look stills:** `blender -b --gpu-backend opengl video_N/tmp/world.blend -P models/<world>/bl/render_shot.py -- video_N/tmp/export <shot> video_N/tmp/stills <f1,f2> 0.5 16`, or export + render in one go with `python scripts/render_stills.py video_N <world> <shot>:<f1,f2> --scale 0.5 --samples 16`. Make `contact_sheet.py` sheets and `compare_sheet.py` side-by-sides against the reference, run the one Opus max check (scores + numbered fix list with frames), then fix.
9. **Final frames:** `render_shot.py -- video_N/tmp/export <shot> video_N/tmp/frames all 1.0 32` per shot, with crossfade margins → `frames/<shot>/<f:05d>.png`; existing PNGs are skipped, so it resumes. Drive it with `python scripts/render_shots.py video_N <world> --max-min 9`. ~2.6-5 s/frame at 2K (a 45-60 s short is 1,350-1,800 frames ≈ 1-2.5 h): say so before starting.
10. **Sound** (`templates/audio/`): lock picture timing first; re-run after any timing change. timeline.py reads the export index (`tmp/export/shots.json`: re-export after story changes) plus the story's event times. Lock the score's beat grid to rhythmic on-screen action, beats = film length for the loop. Copy all of `templates/audio/` to `video_N/audio/`, run `python video_N/audio/mix.py` (→ mix.wav, stems, cues.md); the environment variable `NO_VOICE=1` gives a picture-only mix. Gunfire = crack + blast + body + the action's clack, plus outdoor echoes.
11. **Assemble + verify:**
    - `python scripts/assemble_film.py video_N/tmp/export video_N/tmp/frames video_N/tmp/all.h264 [--patch shot:f=a,b,t]`: crossfades in one h264 encode (crf 15); `--patch` dissolves across a bad frame.
    - Composite captions and mux mix.wav ("Captions and final encode").
    - `python scripts/scan_frames.py video_N/tmp/frames` (blank + stale PNGs), then `python scripts/scan_frames.py video_N/video_N.mp4 --expect TOTAL [--allow flash frames]` (blank = luma std < 6 on 36x64 gray, frozen, byte-identical stale).
    - `ffprobe -count_frames` = TOTAL; sync on event frames; full-res crops of the FINAL.
12. **Deliver** `video_N/video_N.mp4` + `video_N/description.md` (no channel name): these two are the upload, nothing else goes to YouTube. Keep a caption-free copy in `tmp/video_N_clean.mp4`. Add the video's new timeless learnings to SKILL.md (the rule where it belongs), and its project notes (topic, date, results) to the project's notes file.

## Captions and final encode
- **Style:** one word at a time, lowercase, no punctuation, white Nunito Black with a thick black outline and drop shadow, centred at 76 % height, ~1/4 of the frame wide. Each word pops in (spring 0.55 → 1, small rise) on its words.json onset and clears 0.4 s after its end in pauses. If a word covers a face, nudge `y`.
- **Composition:** register a `<Video>Captions` composition (`models/captions/Captions.tsx`) at 1440x2560 (ProRes needs integer sizes) with the video's words.json in `scripts/remotion/Root.tsx`. Render (~5 min): `npx remotion render scripts/remotion/index.ts <Comp> video_N/tmp/captions.mov --codec prores --prores-profile 4444 --image-format png --pixel-format yuva444p10le --concurrency 4`.
- **Final encode:** `ffmpeg -r 30 -i tmp/all.h264 -i tmp/captions.mov -i audio/mix.wav -filter_complex "[0:v][1:v]overlay=0:0:format=auto,format=yuv420p,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv[v]" -map "[v]" -map 2:a:0 -c:v libx264 -crf 15 -r 30 -c:a aac -b:a 320k -movflags +faststart video_N/video_N.mp4`. The input h264 is already BT.709 (untagged BT.601 shifted reds in players). Caption fixes never need a 3D re-render.

## Blender render values
<!-- Starting values that worked: tune per world, but start here. -->
- **EEVEE** (`'BLENDER_EEVEE'`): samples 32 final / 16 stills; ray tracing on (screen space, resolution scale 2); fast GI in global-illumination mode; shadow rays 2, steps 8, jitter; clamp indirect 10; `shadow_pool_size '512'` (fits a 4 GB GPU; raise it on cards with more memory).
- **Colour:** view transform **Khronos PBR Neutral**, exposure 0 (AgX, even Punchy, washes out the saturated look).
- **Camera:** sensor fit VERTICAL, height 24, lens = 12 / tan(fov/2), clip 0.1-4000 (constant). DOF: cInf is the blur RADIUS (lensblur.ts meaning), so c = 2·cInf·24/1920; s = max(focus·1000, 1.5·f); f-stop = max(0.35, f²/(c·(s−f))); off below cInf 0.2 (c = cInf blurred half as much as the animatic).
- **Sun rig per set:** angle 1.2°, energy 3.6-6, warm; a low raking key skimming the main surfaces; world strength 0.55-0.75 for lighting while the camera sees the sky at 1 (Light Path → Is Camera Ray).
- **Sky shader:** eased 5-stop elevation ramp; noise clouds on a plane projection, faded at horizon and zenith, lit top and shaded belly; below the horizon fog → abyss colour, so geometry gaps match the fog.
- **HAZE group on every material:** depth haze to the abyss colour, ~90 % at full depth (less turns lit rock lavender), plus distance fog (near/far/max per rig). Cheaper and easier to steer than world volumetrics.
- **Compositor:** Glare = Bloom (soft), a mild warm/cool Color Balance grade, a vignette (blurred ellipse, multiply). In 5.x Glare type and quality are menu INPUT sockets ('Bloom', 'High'); the old `glare_type` property failed silently (4-point Streaks). look.py prints any setting that fails.
- **Cards** (pooled quads, image texture): (Diffuse lit by the sun + an emission floor so faces never go muddy) mixed with Transparent by alpha; actors cast shadows, fx cards don't; volume scatter off; card images purged after every frame (`frame_state.purge_images()`).
- **Motion blur:** key the camera at f-1, f, f+1; shutter 0.2 (0.5 made a tower plunge unreadable).

## Toon + ink world
<!-- Built per world in bl/ (the templates give materials, look and per-frame plumbing). -->
- **Kit** (`bl/toon.py`): colour lives in vertex attribute `Col` (`toon_mat(vcol=True)`) or a flat colour per material; ink comes from `ink_edges()` / `ink_hull()`. One TOON group = lit Principled + an ambient floor (`amb` colour × strength per rig, with AO), so shadows go to the rig colour, never black. Patterns (brick, tile, plank, wood, panel, carpet) are painted from metre UVs.
- **Ink** is real geometry, so it blurs with DOF: four-sided tubes on every hard edge (radius ~5-8 mm in rooms, 3 mm on small props) + an inverted hull (backface culled, no shadow) on cylinders, spheres and lathes. None on glow objects, strings, skyline or confetti. Paper uses barycentric edge lines, thinner when unfolded.
- **Ink targets (measured):** lines on silhouettes, depth jumps, convex creases and object-meets-ground contacts; none on concave room junctions (wall/floor, baseboards), the sea horizon or around character cards (they carry their own outline). Near-black, crisp (anti-aliased only), ~4.5 px at 1440 near the lens thinning only to ~3 px far away (far tubes need a larger radius). Creases ~0.65× silhouette width.
- **Light:** a light list per rig in `look.py` `RIGS`: one key + one or two unshadowed fills. Window-shaped golden patch = spot + `gobo` blocker, but an opaque decal patch on the wall reads better. Night: amb ~0.45-0.6, lamp 120-190 W, card floor ~0.5. Day interiors: amb ~0.6-0.7, card ~0.7. Both live in the rig: `look.py` RIGS `ambK` (with its colour `amb`) and `cardK` (the card emission floor).
- **Per-frame systems:** `world.register_hooks()` appends to `frame_state.EXTRA`; each hook rebuilds numpy meshes every frame from `fr["extra"]` (machinery, unfold wave, confetti, notes, shafts, motes, frost).
- **Look-check fixes that mattered most:**
  - lamps bleached the ink: multiply card/sign diffuse by smoothstep(.03,.15,max RGB) (a dark-keep mask) and cut lamp energies to about a third;
  - lift the toe +.03 after the grade (Khronos turned ink pure blue), glare threshold 2, vignette .2;
  - limbs need an ink under-stroke; small FX rays get no ink; dust = small octagons culled near the lens;
  - project every face, label and prop through the exported camera: inside the frame and off the caption band (73-79 % height).

## Engine gotchas (all real failures)
**Blender**
- **Use `--gpu-backend opengl`** (macOS has only `metal`). Vulkan lost the device (VK_ERROR_DEVICE_LOST: "Shadow buffer full", stale/black frames, crashes); OpenGL compiles shaders once (~60 s), then runs clean. Never run Chrome/Remotion or a second Blender during a render. `render_shots.py` restarts a crashed Blender and resumes; run it in the foreground in `--max-min 9` chunks (say how many chunks and minutes up front): background jobs die when the session closes.
- **Setup:** `blender -b <file> -P <script> -- <args>` (the scripts find Blender on PATH or at the OS's default install; the `BLENDER` env var overrides it, see `scripts/common.py`). Blender's bundled Python lacks Pillow: install it with that Python's pip into `models/<world>/bl/_pylib` (`-m pip install --target ... Pillow`), then add that path to sys.path.
- **Render on the dedicated GPU.** EEVEE renders on the GPU, so speed depends on it: make sure the OS runs Blender and Remotion's chrome-headless-shell on the dedicated GPU, not an integrated one (Windows: Settings → Display → Graphics → High performance for each .exe; redo it after reinstalling or moving them). Remotion's chrome-headless-shell lives inside the project under `node_modules/.remotion/chrome-headless-shell/<version>/`, so every fresh `npm install` or Remotion upgrade gives it a new path that needs the setting again: fetch it with `npx remotion browser ensure` (prints the path) and set it before the first render.
- **Cycles** is ~20× slower (60-80 s/frame): use EEVEE.
- **Random dropped frames:** "shadow buffer full" or a shader compile gives pure-black or stale frames, even with only the sun; the same state re-renders clean. `render_shot.py` re-renders blank or stale frames up to 3 times (prints RETRY / STILL BLANK). Still scan everything.
- **Too many shadowed lights** give black or stale frames with no error: keep a small light budget per set and hide other sets' lights (hall lamps once lit the desert).
- **5.3 API:** `use_gtao` is gone (fast GI does AO), so is Musgrave (use Noise). `scene.ray_cast` misses parts of meshes: use `object.ray_cast` in local space.
- Check camera paths against geometry (a push into a car put the lens inside the wall). Flipped UVs mirror sign text: read every sign in the stills.

**three.js / Remotion**
- Use Remotion's chrome-headless-shell, never installed Chrome (on the dedicated GPU, see above).
- Renders dying with "Target closed": ask whether a website or app blocker is running.
- Never put `name.ts` next to `Name.tsx`: Windows and macOS file names are case-insensitive. Scratch `.ts` files outside src break tsc.
- **Disk:** every Remotion bundle copies `public/` into TEMP and never deletes it (60+ GB once). Point TEMP/TMP at the video's tmp folder and delete old bundles when done.

**General**
- Film grain OFF: the reference has none, it quadrupled the file size and turns to mush on YouTube.
- Commands here use `python`; on Windows, where often only the launcher is installed, use `py`.
- Paths in JS strings use forward slashes (`\r` becomes a carriage return).
- Sub-agents may not be able to write files: ask for a ≤150-word final message and save it yourself.

## Story formula
<!-- Retention data from past uploads is behind each rule. -->
- **Title = the question, with a paradox,** naming a concrete thing ("The Window That Breaks Japan's Gambling Law"). The video never states its topic.
- **Hook (0-3 s):** the paradox stated as a fact in sentence 1, ~10-16 words, no setup, mid-action on that sentence's subject. The voice starts in the first frames: no intro, logo, outro or call to action; the video ends on the last word. A user-given hook is used verbatim, followed by "You see, in <year/place>…".
- **One hero who wants something and makes a choice,** with personal stakes (narrating to "you" with an insider who knows the secret also works). Every line is a consequence ("so the next morning…"). One daydream or profiteer gag. Names and dialogue follow each brief.
- **Beat shape for fact stories:** hook → setting (year, place, pride) → 3-4 escalating beats, then the snap → a deadpan double line ("Luckily… / Unluckily…") → one mystery beat ("Wait, …?") → explanation → consequence (the rule it created) → callback twist. Escalation helpers: an authority who fails twice; a profiteer (lawn chair beside the wreck, shades, a fanned wad of green bills, cash raining into the lap).
- **Twist at 70-75 %:** reverses what the viewer believed; only the phenomenon explains it (never a third repeat of a gag).
- **Explanation ≤ 15 s:** "You see," then one idea through an everyday analogy, opened as a question ("Ever pushed a kid on a swing?"). Same world, story props (the hero's photo becomes a data point in a chart), no new places or characters, a readable chart-like prop (never an invisible sense). Energy goes UP: faster cuts.
- **End on the payoff,** no fact epilogue (it loses viewers in the last seconds), no new idea in the last seconds. The last line flows into the first ("…nobody gambles" → "Gambling is illegal…"), ≤0.4 s silence at the loop, and the last image returns to the opening place with the hero's fate (soldiers now cross bridges "like a crowd of tourists").
- **Plant clues that reward a rewatch.** Cut transitional sentences. Never describe what the viewer already sees.
- **Voice of the script:** conversational, sentences ~13.5 words, contractions, no jargon unless the next clause explains it. Numbers spelled as said ("Seventy-four", "two feet").
- **`script.md` layout:** facts block first (each with its source; disputed facts noted and kept out), then the script, one sentence per line, each line ~one shot or beat.

## Picture (Style v2, measured on reference shorts and YouTube results)
<!-- Density is what holds viewers. -->
- **The camera always moves** (the reference moves several times more per frame than a calm camera):
  - moving in ~65 % of frames, a new framing every 1.5-3 s, never still > 0.4 s: holds creep at 0.15-0.35 %/f; pushes of 1-2 %/f on punch words; no hand-held float;
  - moves are symmetric ease-in-out glides (smootherstep, ~10 f easing in + ~10 f easing out: ~20 f typical, 10-24 f range), peaking ~30 px/f at 1440, rarely > 50. Peak = 1.875 × distance / duration: stretch the glide until it fits. Too big to glide → **cut**, never a fast un-blurred move;
  - orbits, tracking, low hero angles, tilt-ups, POV over the shoulder, crane down from an aerial, top-down overheads, tracking along rows; rolls of 4-5° glided over ≥ 18 f;
  - whip pans rare (~1 per 2 min): 90-190 px/f over 7-25 f, always with strong directional motion blur;
  - impact kicks: ~6 px offset, roll ±0.23°, gone in 6-8 f; the push stops on the hit;
  - crowds and formations stand still while the camera supplies motion; extras move only on cue.
- **Shot mix and framing:** ~CU 3 %, MS 27 %, FS 28 %, WS 12 %, EWS 8 %, inserts 22 %. Head top at y 0.28 (CU), 0.35 (MS), 0.38 (FS), 0.50 (WS); horizon 0.40-0.50; fov 34-46°. Camera ~0.8 × character height (eye level ~80 %, high ~11 %, low and top-down ~3 % each); low angles for chosen hero beats; dutch tilt in ≤ 2-3 shots.
- **Close-ups:** faces fill 30-60 % of frame width on reactions, at 35-55 % height (captions at 76 %).
- **Expressions:** a new one every 1-2 s, 2-3 per shot, pushed to extremes (huge round eyes, rage glow with steam, smug + shades, spiral eyes, sweat drops with a highlight). In dialogue the face changes every 2-3 words while the one beside it holds; a fixed "mask" breaks only once, as the punch.
- **Every shot:** a moving 3D object, an in-world callout and a gag about every second. 5-6 recurring props that visibly evolve (a sign that grows each beat). Illustrate every sentence literally; props carry the joke.
- **Effects:** flat 2D cartoon sprites in the 3D scene: muzzle fire, glow bursts, impact sparkles, splashes, speed lines, dust puffs, music notes, stars.
- **Callouts:** short, big, lit, whole (never cropped), in perspective, on unlit faces, in the caption font; fit text by measuring it (`measureText` to ~75 % of the inner width; gap between two languages; bilingual is fine). Lift a stamp after 2 f so its text shows on the punch word. The 9:16 frame is only 0.56 as wide as it is tall: stack a long callout on 2-3 lines (a tall board) rather than one wide strip, which can only be read cropped or tiny.
- **Editing:**
  - transitions are continuous camera moves: ~5 f dissolves during moves, push-into-object, match cuts, follow an object (ball, stream, bullet) to the next subject, fly through a window or porthole, or a blurred whip; a 6-8 f dissolve when changing place; 4 f flashes as accents. Hard cuts are rare (the reference used exactly one);
  - cut AFTER the action it shows; no silent holds or slow silent crossfades; one held suspense scene is fine before the twist;
  - each scene gets its own bold colour (olive and brown blend together);
  - a change every ~0.8 s holds ~89 % average view duration. A "change" is any new visual event (a cut, the start of a camera move, an expression swap, a gag or a callout); a new framing (a cut or a finished move) comes less often, every 1.5-3 s.
- **Depth:**
  - three layers (blurred foreground prop, sharp character, lit focal point);
  - DOF on ~1/3 of shots (CU/MS beats, inserts, foreground-framed shots); establishing and most full shots stay sharp, backgrounds readable behind close-ups;
  - background blur radius (px at 1440): CU/MS ~16, FS ~11, WS ~8; blurred foreground objects 16-32; blur saturates within ~3× the focus distance;
  - in ~1/3 of MS/CU a foreground object (post, shoulder, prop) at 0.3-0.5 × focus distance covers 10-25 % of a frame edge;
  - no focus pulls inside a shot: change DOF at cuts or ramp it with a camera move.
- **Characters (cards):**
  - **build:** adults ~3.5 head-heights (head 1 : chin-to-torso-bottom 1.1 : legs 1.4); kids 2.7-3.0 HH with an almost adult-size head;
  - **head:** a bean, h/w ~0.93, slightly pointed crown, fuller jaw narrowing to the chin, ~8 % bulge toward the facing side, tilt ±4°, varied per character;
  - **torso:** a vertical bean ~0.8 head-widths (W) wide, widest at 60-70 % height, round bottom, top hidden under the head (no neck);
  - **limbs:** single strokes ~0.055 W, no knees or elbows; arms outside the torso; ink-dot hands ~0.11 W; feet 0.16-0.25 W pointing outward;
  - **ink:** plum #201628-#2f1d28 (never pure black), ~5 % W, ~3:1 thick-to-thin with the thick side away from the light and toward the ground; inner details 0.4-0.9× the outline;
  - **face:** eyes ~0.26 W apart on the centre line, lidded deadpan half-discs by default; shock eyes = white circles ~0.22 W, almost touching; tapered brows ~0.17 × 0.05 W at 0.20 W above the eyes; small dash mouth 0.20 W below; features slide ~0.08 W toward the facing side. No blush, catchlights, nose or ears in front view;
  - **values:** faces ~.93 brightness (never < .86) with a soft crescent away from the light (~0.89×; skin ×(0.96, 0.86, 0.84), white heads ×(0.92, 0.90, 0.96) lavender); torsos a broader gradient to ~0.6× on the shadow side; no grain;
  - **hats** sit low over the top 25-40 % of the head, base edge following the skull; ≤ ~5 clothing details per torso;
  - **poses:** torso lean 3-8°, head tilt ±5°, one arm acting while the other hangs, feet turned out, never mirror-symmetric;
  - **animation:** on ones; no line boil, squash/stretch, smears, breathing or idle loops (only acting idles like a head loll). Steps 9-12 f, 3-7 % bob lowest at contact, lean swinging 1° → 7° every step, stance foot planted. Blinks every 0.5-2.3 s, 4 f (half, shut, shut, half), plus one across every expression swap. A 2-3 f crouch before a jump; a strike holds its wind-up ~6 f, lands in 1 frame on the word, then a 4-5 f impact ring. Never swap front/side view mid-glide;
  - draw cards at their on-screen resolution.

## Lighting (plan it per shot, more cinematic every video)
<!-- Flat, even light is the biggest gap against the reference. -->
- **Key:** one strong low or golden key per set: lit side, shadow side, cast shadows, plus back/rim light, shafts through foliage or windows, haze and deeper contrast. By day side or side-back (~50-100° off the view axis), never flat front light. At sunset backlight (sun 0-40° off axis, 3-15° up) throws long shadows toward the lens with its glow at the frame edge, but a backlit sun turns big buildings indigo: give them a side sun (az ~115, el 12).
- **Per set:** light each set from its own direction (a camera-relative sun leaves cutaway walls in shade); a fixed light set (key, spot, fills, face fill), never changing counts mid-shot. Interiors need warm fills; walls facing away get a warm bounce so they don't die in haze.
- **Practicals:** each set has one visible key practical that blooms (bulb, sconce, neon, glowing window) and throws a pool the subject stands in; warm practicals in a cool blue/violet ambient.
- **Mood shifts:** weather or night for the explanation (rain + headlights, god rays). Dark works only if one warm practical spotlights the explanation prop; dim AND flat lost viewers.
- **Ideas from the reference:** light tells the story (a cool office tower with ONE warm window, the slacker's); hard saturated sun patches on interior walls and floors (a character can sunbathe in one); wet night ground streaking every light into a long vertical reflection, with fine rain; a warm haze where a long room ends; a pink-to-indigo dusk sky over tiny lit windows; a neon rim on characters (purple or pink), face warm toward the practical, cool on the other side. Toolkit: volumetric shafts, dust motes, rain, wet-floor streaks.
- **Shine:** diagonal highlight bands on glass, glowing bulbs in cases, a specular spot on glass domes, sparkle on metal and coins. Specular only on metal (one soft broad highlight); wood, ground and cards get none. On cards: a hair highlight band, glossy sweat, a star glint on teeth on "smile", a blush on a smug boss.
- **Shadow colour on the same surface:** day ≈ 0.5× the lit value (L* 42-55), same hue, slightly more saturated (warm on wood, green on grass), bluish only on grey metal or neutral ground (#6a6d92, #7481b8), never brown or black. Sunset: a violet-blue replacement (sand #db9044 → #5b5173, blue up to 3× the lit blue). Interior sun patches are colour replacements too (yellow patch on a green wall).
- **Shadows and contact:** crisp in-focus shadow edges (softness comes from DOF); no SSAO grime: contact = ink line + cast shadow. Under characters: a soft blob offset away from the sun (~0.6× darker) by day, long soft figure shadows at sunset, often none indoors.
- **Heads under light:** tinted by the scene light (warm lamp #fcdfbd, moonlight lavender #b1ace7, sunset #fddeb6), ~14 % side gradient toward the key, slightly brighter top; they receive shadows and light patterns but only dim a little. Lit faces are never lemon or lavender.
- **Glow:** only emissives bloom (lamps, sun, fire, moon), with a broad flat halo (~1.5 % of frame height e-fold). White faces, walls and clouds never bloom: their edges stay the crispest in frame. Peak whites 0.97-1.0.
- **Colour targets (reference):**
  - day: median luma ~.57, p5 ~.23 (no crushed blacks), p99 ≥ .94, lit chroma C* p50 ≥ 32 and p90 ~55; sky top ~#5e93d9, horizon 1.28x brighter;
  - darks coloured and lifted: warm black point near (35, 19, 20); dark materials L* 16-22 (navy #262c51, aubergine #2e2439, plum #3d2530, oxblood #4d2725), never black; ink covers only ~2-2.6 % of the frame;
  - lit paint by hue: red #e85648, wood #e3b684, yellow #d3c677, green #7fbc4e, azure #93c6f9, blue #7980b0;
  - golden: peach horizon #ffd08a up to ~3° elevation, then mauve or violet; ~20 % red/rose and ~17 % blue/violet/magenta hues, not just orange; sky passes through coral, pink and lilac, never grey. Night: violet darks, warm practicals;
  - vignette (corner/centre): day ~0.86, golden ~0.75, interior ~0.67, night ~0.46;
  - fog = horizon colour; skyline objects ~40 % toward it with ink and shadows lifted ~15 %, near objects full colour. Haze: day blue #94cefe, sunset pink/peach #db9594 / #d1a57c, night violet #877aea.

## World build (any engine)
<!-- Surfaces are painted flat colours with ink; shape and detail come from real geometry. -->
- **Terrain and structures are real geometry,** dense where cameras work (ledges, overhangs, joints, rivets, a real rail profile), not painted stripes.
- **Many small things are real 3D instances:** thousands of coins tilted to the slope (a cone with a coin texture "looks terrible"), ballast with per-stone colour, wind-swept grass tufts, leafy trees that shake and shed leaves on impacts. A trampled patch where props lie in grass; grass shorter near action and out of low lenses.
- **Dress sets densely and specifically:** repeated objects receding in perspective (machines, windows, tubes), a readable pattern on every big surface. Every prop is a clue; visual puns carry the explanation (a breaker panel labelled HOPE / LUNCH / WI-FI that the boss switches off).
- **Physical props are 3D, never cards** (cards read as stickers and clip into walls). Parent props to moving parents (doors rise with a sinking tower). Breaking props come apart into pieces falling away from the character. Cutaway mode hides EVERY front piece (cleats, bands).
- **Readable shapes:** logs and piles THICK (r ~0.2 m at 0.54 m spacing); trees need knots, stubs, lean and uneven widths (plain cylinders read as pencils); rounded cells read as wood (hexagons read as a beehive).
- **Placement:** sets can sit 1500 m apart in one world (fog hides the others). Macro close-ups are a separate 5x-scale set with the lens far away.
- **Surface painting (measured):**
  - a few flat colour fields with a gentle broad drift; no photographic grain or fine noise;
  - lit surfaces bright: wood decks L* 72-80, stone L* 60-75 at C* 5-16, timber in shade L* 27-35; nothing below L* 19 except ink and gap cores;
  - painted lines (plank gaps, mortar, tile joints, clapboard) = local colour ×0.35-0.45, ~4-7 px at 1440, 0.7-0.9× ink width at half its contrast; never along a geometry edge (double line);
  - bevels: boards a sunlit lip (+4..7 L*) and shaded lip (−3..−6); blocks a light top (+5), dark bottom (−3);
  - metal like a matcap: blue-grey mids, a broad bright band over 25-30 % of the area, darks ≥ L* 19, rivets with a small highlight;
  - rocks: two flat planes (warm lit, cool shade), almost no lines. Roofs: thin joints, no outline per tile. Glass: mid blue-violet, two diagonal glints, white trim;
  - grass: broad tone patches, sparse flowers and tuft strokes, no fine uniform noise. Roads flat and low-noise with sparse pebble dabs; a regular grid of round cobbles reads as polka dots (use staggered setts);
  - water: flat saturated vertical gradient (light cyan at the horizon, deeper near the lens, 10-35 L* drop); sparse horizontal crest marks (aspect 2-7, +8..13 L*) each with a dark trough below, thinning toward the camera (far 1.5-5 % of the area, near ≤ 1 %); a few long thin glints; no mirrored reflections;
  - clouds: three tones (lit crown, mid, lavender underside), round lobes biggest in the middle, flat bottom, soft edges, no outline (only small crisp far clouds may get an ink rim);
  - texel density: ≤ ~6 screen px per texel at the closest lens, ~3 at working distance.

## Readability traps (check every prop and still)
<!-- Things that read as something else on screen. Readability beats realism. -->
- **Step through every prop move at ~3-frame steps** before delivery, not just hero frames:
  - **stamps and seals** are printed into the page texture (the generator asserts they fit inside the border), never a separate quad;
  - **thrown props** pass beside or in front of a head (never through its card plane), spin in their own plane (edge-on they read as a stray lid) and end in a hand;
  - **doors** hinge on the side the runners don't come from and open away from their path, crossing the wall plane only inside the opening; nobody pops in or teleports when the camera pulls back;
  - **tags and papers** hang from a visible string or sit in a hand, also while a character walks in;
  - **props that break** stay one mesh until the break frame; hiding a sign hides its frame too (its own builder).
- **Seats:** sit the card ON a real 3D seat with a silhouette (back, arms, cushion; not stacked plain boxes), in front of its front face (~+0.1 m for the card's yaw), seated pose, feet on the ground or legs dangling on high seats. A card behind a box or beam reads as "inside the box" or legs through the wood.
- **Lying and falling cards:** a lying card rotates about its soles, so put them where the head should not be; tilting a card back pushes the head into walls; rotating a drawing (keeling over) pushes it off the 600x1000 canvas: shrink and shift it.
- **Feet** stand on the real surface (`groundAt`); check them in every low-camera still. `ground.json` must cover every spot where a card stands or a camera sits: outside it `groundAt` falls back to 0 (buried a ridge lookout, put a camera inside a hill).
- **Hands:** first-person shots need real 3D arms and gloves (cartoon size ~1.3x), the eye above and behind the shoulder looking ~34° down, the elbow out so the glove isn't hidden by its sleeve; at macro scale the arm comes from above, shoulder far from the lens. Flat hand cards read as "no hands".
- **9:16 is narrow:** half-width = ±0.2 × distance at fov 40 (half-angle ~11.6°); film cars and planes front three-quarter; crowds within 1.1-1.4 m; check frame edges numerically; no signs cut by the edge; nothing within ~3 m of the lens (black slabs) and every card > ~1.5 m from it (a gunner beside the camera became a giant face); a tower straight behind a plane reads as "plane on a pole"; on cameras looking +z, world +x is screen LEFT.
- **Camera moves:** `dolly()` on a steep up-look loses low subjects: use `zoom()`. Aim pushes at a near point (a push toward a far look point moves the lens tens of metres). A long glide's default creep can carry the lens past its subject: set `creep` low on the last key. A roll can cancel a lean: exaggerate gentle shapes. Chest-height rails cut torsos: raise the lens. Cameras inside 1 m wheat see only blur: shoot over the crop or from a cleared yard. Aerial crowds need a high oblique (45-55°): cards are edge-on from straight above.
- **Shapes that read wrong:** dripping red paint → blood; a dark knob with thin rays → spider; a striped strip → barrier tape; four red arcs on a temple → swastika; a swing on one rope → hanging (two ropes, wide plank); red flag + yellow star → Vietnam (use period flags); small FX strokes over foliage → insect legs (keep burst cores off sign text). Money is saturated green with $ signs; a victim tally shows people (photos), not objects.
- **Characters:** huge white eyes + bared teeth on Black characters drift toward caricature: use squeezed or strain faces. The golden rim goes on the inner edge only. Never use figures without heads.
- **FX canvases:** `core.puff()` draws on a 500 px canvas: give its fx card 512, or the puff gets square edges.
- Avoid gags whose meaning isn't instant ("nest growing on the building" time-lapses).

## Look-match loop (for any "make it look like X" pass)
<!-- Measure, compare side by side, fix by owner, verify once. -->
1. Measure the reference with numbers (motion, depth, light, colour, textures, characters) into the video's tmp study, with `references/study/tools/` (each has `-h`): `frame_sheets.py` (frames + sheets), `detail_sheet.py` (zoomed crops), `frame_strip.py` (one moment), `scene_changes.py` (shot lengths: use this, not the hard-cut count, for dissolve-heavy shorts), `video_metrics.py` (motion, cuts, colour), `transcribe.py` (word-timed transcript); or `scripts/study_reference.py` for transcript + camera motion + dissolves + labelled sheets in one run.
2. Side-by-side sheets (reference | ours, same framing) for every fix round.
3. If agents help, each gets owned files in its own copy; merge owned files only: cam = shots*.ts, world = bl sets + look.py, mat = bl materials.py, char = figure.ts / pen.ts.
4. The video's single Opus max look check (see Rules), run fresh: scores per area + a numbered fix list with frames, mapped to owners.
