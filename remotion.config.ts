// Remotion CLI settings: used by `npm run studio` and `npx remotion render` (the captions render).
// scripts/remotion_stills.mjs and scripts/remotion_render.mjs call Remotion's Node API, which ignores this file,
// so they set the same values themselves: keep the two in step.
import { Config } from "@remotion/cli/config";

// Static assets every video shares (the Nunito caption font). Every bundle copies this folder into the temp folder,
// so keep it small.
Config.setPublicDir("./models/assets");
// Frames go to the encoder as JPEG (faster than PNG; the caption overlay is rendered as ProRes 4444 PNG frames by its
// own command, which overrides this).
Config.setVideoImageFormat("jpeg");
// WebGL through ANGLE: the three.js story renders on the GPU in Remotion's headless Chrome.
Config.setChromiumOpenGlRenderer("angle");
