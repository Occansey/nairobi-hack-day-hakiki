import React from "react";
import { AbsoluteFill, Audio, Sequence, staticFile, useCurrentFrame } from "remotion";
import { SCENES, TOTAL } from "./vo";
import { CSS, VIDEO_CSS, SCENE_HTML } from "./scenes";

const BY_N: Record<string, { n: string; cls: string; html: string }> = Object.fromEntries(
  SCENE_HTML.map((s) => [s.n, s]),
);

// Three things the page CSS does that a frame-by-frame renderer cannot honour.
// Remotion draws every frame from a cold start, so anything driven by elapsed wall
// time (transitions, keyframe animations) sits frozen at t=0 and the element never
// appears. Captions still reveal, but from the frame number rather than a transition.
const FOR_VIDEO = `
.scene{opacity:1 !important;transition:none !important}
.capline{transition:none !important}
.bars i{animation:none !important}
body{display:block !important;padding:0 !important;margin:0 !important}
`;

const Scene: React.FC<{ n: string; lines: (typeof SCENES)[number]["lines"] }> = ({ n, lines }) => {
  const frame = useCurrentFrame();
  const scene = BY_N[n];
  if (!scene) return null;
  return (
    <>
      <section
        className={`scene ${scene.cls} on`}
        dangerouslySetInnerHTML={{ __html: scene.html }}
      />
      <div className="cap">
        {lines.map((l, i) => (
          <p key={i} className={`capline ${l.voice}${frame >= l.start ? " on" : ""}`}>
            <em>{l.voice.toUpperCase()}</em>
            <span>{l.text}</span>
          </p>
        ))}
      </div>
    </>
  );
};

export const Film: React.FC = () => (
  <AbsoluteFill style={{ backgroundColor: "#17140f" }}>
    <style>{CSS + VIDEO_CSS + FOR_VIDEO}</style>
    <div className="film">
      {SCENES.map((s) => (
        <Sequence key={s.n} from={s.from} durationInFrames={s.dur}>
          <Scene n={s.n} lines={s.lines} />
          {s.lines.map((l, i) => (
            <Sequence key={i} from={l.start} durationInFrames={l.dur}>
              <Audio src={staticFile(l.file)} />
            </Sequence>
          ))}
        </Sequence>
      ))}
    </div>
  </AbsoluteFill>
);

export { TOTAL };
