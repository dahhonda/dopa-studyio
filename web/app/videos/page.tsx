"use client";

import { Player, type PlayerRef } from "@remotion/player";
import { useEffect, useRef, useState } from "react";
import { SHORT_FPS, SHORT_HEIGHT, SHORT_WIDTH, ShortVideo, type ShortVideoProps } from "@/components/ShortVideo";
import { backend } from "@/lib/backend";
import type { FeedShort, Speaker } from "@/lib/types";

type Media = { audio: Record<string, string>; characters: Partial<Record<Speaker, string>> };

/** 音声の署名付き URL を取り直すまでの時間（URL の有効期限より十分短くする） */
const REFRESH_MS = 30 * 60 * 1000;

export default function VideosPage() {
  const [shorts, setShorts] = useState<FeedShort[] | null>(null);
  // ショートごとの音声の URL（null は、もう再生できない＝表示する世代から外れたなど）
  const [audio, setAudio] = useState<Record<string, string | null>>({});
  const [characters, setCharacters] = useState<Media["characters"]>({});
  const fetchedAt = useRef(new Map<string, number>());
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState(0);
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    void (async () => {
      const client = backend();
      const { data, error: selectError } = await client
        .from("feed_shorts")
        .select("id, material_id, episode, audio_s3_key, timeline, duration_seconds, created_at, importance, material_title, account_name, account_avatar_seed")
        .order("importance", { ascending: false })
        .order("created_at", { ascending: false });
      if (selectError) return setError(selectError.message);
      setShorts(data as FeedShort[]);
    })();
  }, []);

  // 描く範囲（見ている動画と前後）に入ったショートの音声と立ち絵の URL を、その時点で発行してもらう。
  // 署名付き URL には期限があるので、まとめて最初に取らず、古くなったものは取り直す
  useEffect(() => {
    if (!shorts?.length) return;
    const now = Date.now();
    const ids = shorts
      .slice(Math.max(0, active - 1), active + 2)
      .map((s) => s.id)
      .filter((id) => now - (fetchedAt.current.get(id) ?? 0) > REFRESH_MS);
    if (ids.length === 0) return;
    for (const id of ids) fetchedAt.current.set(id, now);
    void (async () => {
      try {
        const token = (await backend().auth.getSession()).data.session?.access_token;
        const response = await fetch("/api/shorts/media", {
          method: "POST",
          headers: { authorization: `Bearer ${token}`, "content-type": "application/json" },
          body: JSON.stringify({ ids }),
        });
        const body = (await response.json()) as Media & { error?: string };
        if (!response.ok) throw new Error(body.error ?? `音声の URL を取得できませんでした（${response.status}）`);
        setAudio((prev) => ({ ...prev, ...Object.fromEntries(ids.map((id) => [id, body.audio[id] ?? null])) }));
        setCharacters(body.characters);
      } catch (e) {
        for (const id of ids) fetchedAt.current.delete(id);
        console.error(e);
        setError(e instanceof Error ? e.message : "音声の URL を取得できませんでした");
      }
    })();
  }, [shorts, active]);

  // 画面の大半に入っている動画を「いま見ている動画」にする
  useEffect(() => {
    const root = container.current;
    if (!root || !shorts?.length) return;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) setActive(Number((entry.target as HTMLElement).dataset.index));
        }
      },
      { root, threshold: 0.6 },
    );
    root.querySelectorAll("[data-index]").forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, [shorts]);

  if (error) return <p className="p-8 text-center text-sm text-red-600">{error}</p>;
  if (shorts === null) return <p className="p-8 text-center text-sm text-zinc-500">読み込んでいます…</p>;
  if (shorts.length === 0) {
    return <p className="p-8 text-center text-sm text-zinc-500">ショート動画はまだありません。資料を追加すると作られます。</p>;
  }

  return (
    <div ref={container} className="h-[calc(100dvh-5rem-env(safe-area-inset-bottom))] snap-y snap-mandatory overflow-y-scroll bg-black">
      {shorts.map((short, i) => (
        <section key={short.id} data-index={i} className="flex h-full snap-start snap-always items-center justify-center">
          {/* 見ている動画とその前後だけを描く（ほかは見出しだけ） */}
          {audio[short.id] && Math.abs(i - active) <= 1 ? (
            <ShortPlayer
              playing={i === active}
              inputProps={{
                episode: short.episode,
                timeline: short.timeline,
                audioUrl: audio[short.id]!,
                materialTitle: short.material_title,
                characters,
              }}
              durationSeconds={short.duration_seconds}
            />
          ) : (
            <p className="px-8 text-center text-lg font-bold text-white">{short.episode.title}</p>
          )}
        </section>
      ))}
    </div>
  );
}

function ShortPlayer({ inputProps, durationSeconds, playing }: { inputProps: ShortVideoProps; durationSeconds: number; playing: boolean }) {
  const player = useRef<PlayerRef>(null);

  // スワイプで見ている動画になったら再生し、外れたら止めて頭に戻す。
  // ブラウザは操作の前の音声付き再生を止めるので、最初の 1 本はタップで再生してもらう
  useEffect(() => {
    const p = player.current;
    if (!p) return;
    if (playing) {
      p.seekTo(0);
      p.play();
    } else {
      p.pause();
    }
  }, [playing]);

  return (
    <Player
      ref={player}
      component={ShortVideo}
      inputProps={inputProps}
      durationInFrames={Math.max(1, Math.ceil(durationSeconds * SHORT_FPS))}
      compositionWidth={SHORT_WIDTH}
      compositionHeight={SHORT_HEIGHT}
      fps={SHORT_FPS}
      controls
      clickToPlay
      loop
      style={{ width: "100%", maxHeight: "100%", aspectRatio: `${SHORT_WIDTH} / ${SHORT_HEIGHT}` }}
    />
  );
}
