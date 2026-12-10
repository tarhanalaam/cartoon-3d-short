// One-word captions (reusable for every short): one spoken word at a time, from the voice's words.json, bold white
// rounded type (Nunito Black, OFL, models/assets/fonts) with a thick black outline and a soft drop shadow, centred
// at 76 % of the frame height (the user's reference). Each word pops in on its own onset: a quick spring scale
// (0.55 -> overshoot -> 1) with a small rise. A word stays up until the next one starts, or is cleared ~0.4 s after it
// ends when a pause follows. Rendered as its own transparent composition and composited over the finished picture.
import React, { useEffect, useState } from "react";
import { AbsoluteFill, cancelRender, continueRender, delayRender, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";

export type Word = { word: string; start: number; end: number };
export type CaptionStyle = { y?: number; size?: number; stroke?: number; lead?: number; hold?: number };

let fontP: Promise<void> | null = null;
const loadFont = () => {
  if (!fontP) {
    const face = new FontFace("CaptionFont", `url(${staticFile("fonts/Nunito.ttf")})`, { weight: "200 1000" });
    fontP = face.load().then((f) => { (document.fonts as unknown as { add: (x: FontFace) => void }).add(f); });
    fontP.catch(() => { fontP = null; }); // don't cache a failure: the next call retries
  }
  return fontP;
};
/** what is shown: lowercase, no sentence punctuation (apostrophes and digits stay; curly apostrophes become straight,
 *  curly quotes, dashes and ellipses go, since script text pasted from editors carries them) */
export const captionText = (w: string) =>
  w.replace(/[‘’]/g, "'").replace(/[.,:;!?"()“”–—…]/g, "").replace(/^'+|'+$/g, "").toLowerCase();

export const Captions: React.FC<{ words: Word[] } & CaptionStyle> = ({ words, y = 0.76, size = 82, stroke = 15, lead = 0.03, hold = 0.4 }) => {
  const [handle] = useState(() => delayRender("caption font"));
  // a missing font fails the render at once with the reason (captions in a fallback font must never ship)
  useEffect(() => { loadFont().then(() => continueRender(handle), (e) => cancelRender(new Error(`caption font failed to load: ${e}`))); }, [handle]);
  const f = useCurrentFrame();
  const { fps, height } = useVideoConfig();
  const t = f / fps;
  let i = -1;
  for (let k = 0; k < words.length; k++) if (words[k].start - lead <= t) i = k;
  if (i < 0) return null;
  const w = words[i], next = words[i + 1];
  if (t >= w.end + hold && (!next || t < next.start - lead)) return null; // cleared in a pause
  const age = f - Math.round((w.start - lead) * fps);
  const s = spring({ frame: age, fps, config: { damping: 12, stiffness: 300, mass: 0.55 } });
  const scale = interpolate(s, [0, 1], [0.55, 1]);
  const rise = interpolate(s, [0, 1], [0.012 * height, 0]);
  const opacity = interpolate(age, [0, 2], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const k = height / 1920; // sizes are specified at 1080 x 1920 and scale with the composition (render it at 1440 x 2560)
  return (
    <AbsoluteFill>
      <div style={{
        position: "absolute", left: "50%", top: y * height + rise, transform: `translate(-50%, -50%) scale(${scale})`, opacity,
        fontFamily: "CaptionFont", fontWeight: 900, fontSize: size * k, lineHeight: 1, letterSpacing: 0.5 * k, color: "#ffffff", whiteSpace: "nowrap",
        WebkitTextStroke: `${stroke * k}px #000000`, paintOrder: "stroke fill", textShadow: `0 ${7 * k}px 0 rgba(0,0,0,0.45)`,
      }}>
        {captionText(w.word)}
      </div>
    </AbsoluteFill>
  );
};
