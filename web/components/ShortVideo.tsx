"use client";

import { AbsoluteFill, Html5Audio, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { Episode, Speaker, TimelineEntry } from "@/lib/types";

export const SHORT_WIDTH = 1080;
export const SHORT_HEIGHT = 1920;
export const SHORT_FPS = 30;

export type ShortVideoProps = {
  episode: Episode;
  timeline: TimelineEntry[];
  audioUrl: string;
  materialTitle: string;
  /** S3 の assets/characters/ に置いた立ち絵。なければ名前入りの丸を出す */
  characters: Partial<Record<Speaker, string>>;
};

const CHARACTER = {
  zundamon: { name: "ずんだもん", color: "#7cc66b" },
  metan: { name: "四国めたん", color: "#e0679a" },
} as const;

/**
 * ショート動画（縦 9:16）。レイアウトと演出はここで固定し、エピソード JSON は中身だけを持つ。
 * 字幕・見出し・話者の切り替えは、音声タスクが実際の音声の長さから決めた timeline に合わせる。
 */
export function ShortVideo({ episode, timeline, audioUrl, materialTitle, characters }: ShortVideoProps) {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  // いま話しているセリフ（セリフの間の無音のあいだは、直前のセリフの字幕を残す）
  const index = Math.max(0, timeline.findLastIndex((e) => e.start <= t));
  const entry = timeline[index];
  const scene = episode.scenes[entry?.scene ?? 0];
  const line = scene?.lines[entry?.line ?? 0];
  const speaking = entry && entry.start <= t && t <= entry.end ? line?.speaker : undefined;

  // シーンが変わったときに見出しを弾ませる
  const sceneStart = timeline.find((e) => e.scene === entry?.scene)?.start ?? 0;
  const pop = spring({ frame: frame - Math.round(sceneStart * fps), fps, config: { damping: 12 } });
  const lineStart = Math.round((entry?.start ?? 0) * fps);
  const subtitleIn = interpolate(frame - lineStart, [0, 6], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill style={{ background: "linear-gradient(180deg, #0f172a 0%, #1e3a8a 60%, #312e81 100%)", fontFamily: "sans-serif" }}>
      {audioUrl && <Html5Audio src={audioUrl} />}

      <div style={{ position: "absolute", top: 90, left: 70, right: 70, color: "#cbd5e1", fontSize: 38 }}>
        📘 {materialTitle}
      </div>
      <div style={{ position: "absolute", top: 160, left: 70, right: 70, color: "white", fontSize: 64, fontWeight: 800, lineHeight: 1.3 }}>
        {episode.title}
      </div>

      <div
        style={{
          position: "absolute",
          top: 520,
          left: 70,
          right: 70,
          padding: "56px 48px",
          borderRadius: 40,
          background: "white",
          color: "#0f172a",
          fontSize: 84,
          fontWeight: 900,
          lineHeight: 1.25,
          textAlign: "center",
          transform: `scale(${0.8 + 0.2 * pop})`,
          boxShadow: "0 24px 60px rgba(0,0,0,0.35)",
        }}
      >
        {scene?.heading}
      </div>

      {line && (
        <div
          style={{
            position: "absolute",
            left: 60,
            right: 60,
            bottom: 640,
            padding: "36px 44px",
            borderRadius: 32,
            background: "rgba(15,23,42,0.85)",
            border: `6px solid ${CHARACTER[line.speaker].color}`,
            color: "white",
            fontSize: 54,
            lineHeight: 1.45,
            opacity: subtitleIn,
          }}
        >
          <div style={{ color: CHARACTER[line.speaker].color, fontSize: 40, fontWeight: 700, marginBottom: 8 }}>
            {CHARACTER[line.speaker].name}
          </div>
          {line.text}
        </div>
      )}

      <Character speaker="zundamon" image={characters.zundamon} active={speaking === "zundamon"} side="left" />
      <Character speaker="metan" image={characters.metan} active={speaking === "metan"} side="right" />

      <div style={{ position: "absolute", bottom: 40, width: "100%", textAlign: "center", color: "#94a3b8", fontSize: 30 }}>
        VOICEVOX:ずんだもん　VOICEVOX:四国めたん
      </div>
    </AbsoluteFill>
  );
}

function Character({ speaker, image, active, side }: { speaker: Speaker; image?: string; active: boolean; side: "left" | "right" }) {
  const { name, color } = CHARACTER[speaker];
  const style = {
    position: "absolute",
    bottom: 110,
    [side]: 40,
    width: 460,
    height: 500,
    display: "flex",
    alignItems: "flex-end",
    justifyContent: "center",
    opacity: active ? 1 : 0.55,
    transform: `scale(${active ? 1.06 : 0.95})`,
    transformOrigin: "bottom center",
  } as const;
  return (
    <div style={style}>
      {image ? (
        // eslint-disable-next-line @next/next/no-img-element -- Remotion の描画の中なので next/image は使わない
        <img src={image} alt={name} style={{ maxWidth: "100%", maxHeight: "100%", objectFit: "contain" }} />
      ) : (
        <div
          style={{
            width: 340,
            height: 340,
            borderRadius: "50%",
            background: color,
            color: "white",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: 56,
            fontWeight: 800,
            border: "10px solid white",
          }}
        >
          {name}
        </div>
      )}
    </div>
  );
}
