import React from "react";
import { AbsoluteFill, Audio, Sequence, useCurrentFrame, useVideoConfig } from "remotion";

export type CaptionWord = { text: string; startSeconds: number; endSeconds: number };

export type StudioVerticalProps = {
  title?: string;
  words?: CaptionWord[];
  audioSrc?: string;
};

export const StudioVertical: React.FC<StudioVerticalProps> = ({
  title = "AI Video Studio",
  words = [],
  audioSrc,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const time = frame / fps;
  const active = words.find((word) => time >= word.startSeconds && time < word.endSeconds);
  return (
    <AbsoluteFill style={{ background: "linear-gradient(145deg, #101827, #243b55)", color: "white", fontFamily: "Arial", justifyContent: "center", alignItems: "center" }}>
      <div style={{ fontSize: 82, fontWeight: 700, textAlign: "center", padding: 80 }}>{title}</div>
      {active ? <div style={{ position: "absolute", bottom: 260, fontSize: 76, fontWeight: 800, background: "#f59e0b", color: "#111827", padding: "18px 34px", borderRadius: 18 }}>{active.text}</div> : null}
      <Sequence from={0} durationInFrames={1}>
        {audioSrc ? <Audio src={audioSrc} /> : null}
      </Sequence>
    </AbsoluteFill>
  );
};
