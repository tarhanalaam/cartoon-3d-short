// Every Remotion composition of the project is registered here, one block per video.
// Today that is each video's caption overlay (the picture itself comes from Blender); three.js story
// compositions for drafts go here too.
//
// Captions example for video_1 (1440x2560 because ProRes needs integer sizes; durationInFrames = the film's TOTAL):
//
//   import { Captions, Word } from "../../models/captions/Captions";
//   import v1Words from "../../video_1/voice/words.json";
//   const V1Captions: React.FC = () => <Captions words={v1Words as Word[]} />;
//
//   inside the fragment below:
//   <Composition id="V1Captions" component={V1Captions} durationInFrames={1800} fps={30} width={1440} height={2560} />
import React from "react";
// import { Composition } from "remotion";

export const RemotionRoot: React.FC = () => <></>;
