import React from "react";
import { AbsoluteFill, Audio, Loop, Sequence, Video, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { AirplaneFuelScene } from "./AirplaneFuelScene";
import { GpsHybridScene } from "./GpsHybridScene";

export type CaptionWord = { text: string; startSeconds: number; endSeconds: number };
export type SceneClip = { shotId: string; src: string; startFrame: number; endFrame: number; transition?: string };
export type AudioMixClip = { trackId: string; src: string; startFrame: number; durationInFrames: number; sourceStartFrame: number; sourceDurationInFrames: number; volume: number; fadeInFrames: number; fadeOutFrames: number; loop: boolean };
export type CaptionStyle = { fontFamily: string; fontSize: number; fontWeight: number; color: string; highlightColor: string; backgroundColor: string; position: "top" | "center" | "bottom"; bottom: number; maxWidth: number; maxWordsPerCaption: number; maxWordsPerLine: number; lineHeight: number; padding: number; borderRadius: number };
export type StudioVerticalProps = { title?: string; words?: CaptionWord[]; audioSrc: string; scenes: SceneClip[]; audioTracks?: AudioMixClip[]; durationInFrames?: number; captionProvenance?: Record<string, unknown>; captionStyle?: Partial<CaptionStyle>; threeScene?: string };

const defaultCaptionStyle: CaptionStyle = { fontFamily: "Arial, sans-serif", fontSize: 64, fontWeight: 800, color: "#ffffff", highlightColor: "#fbbf24", backgroundColor: "rgba(0,0,0,.68)", position: "bottom", bottom: 230, maxWidth: 900, maxWordsPerCaption: 7, maxWordsPerLine: 4, lineHeight: 1.12, padding: 22, borderRadius: 18 };
const transitionFrames = 6;
const MixedAudio: React.FC<{ track: AudioMixClip }> = ({ track }) => {
  const frame = useCurrentFrame();
  const loop = Loop.useLoop();
  const elapsed = track.loop && loop ? loop.iteration * track.sourceDurationInFrames + frame : frame;
  const fadeIn = track.fadeInFrames > 0 ? Math.min(1, (elapsed + 1) / track.fadeInFrames) : 1;
  const remaining = track.durationInFrames - elapsed;
  const fadeOut = track.fadeOutFrames > 0 ? Math.min(1, remaining / track.fadeOutFrames) : 1;
  return <Audio src={staticFile(track.src)} trimBefore={track.sourceStartFrame} durationInFrames={track.sourceDurationInFrames}
    volume={track.volume * Math.min(fadeIn, fadeOut)} />;
};
const Clip: React.FC<{ clip: SceneClip; fadeIn: boolean; fadeOut: boolean }> = ({ clip, fadeIn, fadeOut }) => {
  const frame = useCurrentFrame(); const duration = clip.endFrame - clip.startFrame;
  const opacity = Math.min(fadeIn ? Math.min(1, (frame + 1) / transitionFrames) : 1, fadeOut ? Math.min(1, (duration - frame) / transitionFrames) : 1);
  return <Video src={staticFile(clip.src)} muted loop style={{ width: "100%", height: "100%", objectFit: "cover", opacity }} />;
};
const CaptionOverlay: React.FC<{ words: CaptionWord[]; style: CaptionStyle; fps: number }> = ({ words, style, fps }) => {
  const frame = useCurrentFrame(); const activeIndex = words.findIndex((word) => frame / fps >= word.startSeconds && frame / fps < word.endSeconds);
  if (activeIndex < 0) return null;
  const groupStart = Math.floor(activeIndex / style.maxWordsPerCaption) * style.maxWordsPerCaption; const group = words.slice(groupStart, groupStart + style.maxWordsPerCaption);
  const position = style.position === "top" ? { top: style.bottom } : style.position === "center" ? { top: "45%", transform: "translate(-50%, -50%)" } : { bottom: style.bottom };
  const lines = Array.from({ length: Math.ceil(group.length / style.maxWordsPerLine) }, (_, line) => group.slice(line * style.maxWordsPerLine, (line + 1) * style.maxWordsPerLine));
  return <div style={{ position: "absolute", left: "50%", transform: position.transform || "translateX(-50%)", ...position, width: style.maxWidth, maxWidth: "90%", padding: style.padding, borderRadius: style.borderRadius, background: style.backgroundColor, color: style.color, fontFamily: style.fontFamily, fontSize: style.fontSize, fontWeight: style.fontWeight, lineHeight: style.lineHeight, textAlign: "center", boxSizing: "border-box", overflowWrap: "break-word" }}>
    {lines.map((line, lineIndex) => <div key={lineIndex}>{line.map((word, index) => { const wordIndex = lineIndex * style.maxWordsPerLine + index; return <React.Fragment key={`${groupStart}-${wordIndex}`}><span style={{ color: groupStart + wordIndex === activeIndex ? style.highlightColor : style.color }}>{word.text}</span>{index < line.length - 1 ? " " : null}</React.Fragment>; })}</div>)}
  </div>;
};
export const StudioVertical: React.FC<StudioVerticalProps> = ({ title = "MeldCut", words = [], audioSrc, scenes, audioTracks = [], captionStyle, threeScene }) => {
  const { fps } = useVideoConfig(); const style = { ...defaultCaptionStyle, ...captionStyle, maxWordsPerCaption: Math.max(1, captionStyle?.maxWordsPerCaption ?? defaultCaptionStyle.maxWordsPerCaption), maxWordsPerLine: Math.max(1, captionStyle?.maxWordsPerLine ?? defaultCaptionStyle.maxWordsPerLine) };
  return <AbsoluteFill style={{ backgroundColor: "#000" }}>
    {threeScene === "gps_hybrid" ? (
      <GpsHybridScene />
    ) : threeScene === "airplane_fuel" ? (
      <AirplaneFuelScene />
    ) : (
      scenes.map((clip, index) => { const hasFade = clip.transition === "fade"; const overlap = hasFade && index > 0 ? Math.floor(transitionFrames / 2) : 0; const start = Math.max(0, clip.startFrame - overlap); const end = clip.endFrame + (hasFade && index < scenes.length - 1 ? Math.ceil(transitionFrames / 2) : 0); return <Sequence key={clip.shotId} from={start} durationInFrames={end - start}><Clip clip={{ ...clip, startFrame: start, endFrame: end }} fadeIn={hasFade && index > 0} fadeOut={hasFade && index < scenes.length - 1} /></Sequence>; })
    )}
    <CaptionOverlay words={words} style={style} fps={fps} /><Audio src={staticFile(audioSrc)} />
    {audioTracks.map((track) => <Sequence key={track.trackId} from={track.startFrame} durationInFrames={track.durationInFrames} loop={track.loop}>
      <MixedAudio track={track} />
    </Sequence>)}
    {scenes.length === 0 ? <div style={{ color: "white", fontSize: 52, textAlign: "center" }}>{title}</div> : null}
  </AbsoluteFill>;
};
