// Remotion entry point: `npx remotion render scripts/remotion/index.ts <CompositionId> ...`,
// `npm run studio`, and the default entry of scripts/remotion_stills.mjs and scripts/remotion_render.mjs.
import { registerRoot } from "remotion";
import { RemotionRoot } from "./Root";

registerRoot(RemotionRoot);
