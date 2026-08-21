import React from "react";
import { Composition } from "remotion";
import { Film, TOTAL } from "./Film";
import { FPS } from "./vo";

export const RemotionRoot: React.FC = () => (
  <Composition
    id="Hakiki"
    component={Film}
    durationInFrames={TOTAL}
    fps={FPS}
    width={1920}
    height={1080}
  />
);
