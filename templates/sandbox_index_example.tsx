// Sandbox Remotion entry for the look pass: registers only one isolated short, so test stills bundle and render fast.
// Copy it next to the short (e.g. video_N/tmp/sandbox/index.tsx), fix the import path, then:
//   ENTRY=video_N/tmp/sandbox/index.tsx node scripts/remotion_stills.mjs DemoShort video_N/tmp/stills/x_ 30,150 0.5
import React from "react";
import { Composition, registerRoot } from "remotion";
import { Short, SHORT_FRAMES } from "../../../templates/threejs/Short";

const Root: React.FC = () => <Composition id="DemoShort" component={Short} durationInFrames={SHORT_FRAMES} fps={30} width={1080} height={1920} />;
registerRoot(Root);
