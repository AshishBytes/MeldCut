import React from "react";
import { Composition } from "remotion";
import { StudioVertical } from "./Composition";

export const RemotionRoot: React.FC = () => (
  <Composition
    id="StudioVertical"
    component={StudioVertical}
    durationInFrames={48}
    fps={24}
    width={1080}
    height={1920}
    defaultProps={{ title: "MeldCut", words: [], audioSrc: "", scenes: [], audioTracks: [], durationInFrames: 48 }}
    calculateMetadata={({ props }) => ({ durationInFrames: props.durationInFrames ?? 48 })}
  />
);
