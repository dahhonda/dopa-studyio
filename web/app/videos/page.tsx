"use client";

import { Player, type PlayerRef } from "@remotion/player";
import { useEffect, useRef, useState } from "react";
import { SHORT_FPS, SHORT_HEIGHT, SHORT_WIDTH, ShortVideo, type ShortVideoProps } from "@/components/ShortVideo";
import { StatusMessage } from "@/components/StatusMessage";
import { backend } from "@/lib/backend";
import { readAll } from "@/lib/read-all";
import type { FeedShort, Speaker } from "@/lib/types";

type Media = { audio: Record<string, string>; characters: Partial<Record<Speaker, string>> };

/** 音声と立ち絵の署名付き URL を取り直すまでの時間（URL の有効期限より十分短くする） */
const REFRESH_MS = 30 * 60 * 1000;

export default function VideosPage() {
  const [shorts, setShorts] = useState<FeedShort[] | null>(null);
  // ショートごとの音声の URL（null は、もう再生できない＝表示する世代から外れたなど）
  const [audio, setAudio] = useState<Record<string, string | null>>({});
  const [characters, setCharacters] = useState<Media["characters"]>({});
  const fetchedAt = useRef(new Map<string, number>());
  const charactersFetchedAt = useRef(0);
  const [error, setError] = useState<string | null>(null);
  // 音声の URL を取れなかった理由。画面全体のエラーにはせず、スワイプすれば取り直す
  const [mediaError, setMediaError] = useState<string | null>(null);
  const [active, setActive] = useState(0);
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    void (async () => {
      const { data, error: selectError } = await readAll<FeedShort>((from, to) =>
        backend()
          .from("feed_shorts")
          .select("id, material_id, episode, audio_s3_key, timeline, duration_seconds, created_at, importance, material_title, account_name, account_avatar_seed")
          .order("importance", { ascending: false })
          .order("created_at", { ascending: false })
          .order("id")
          .range(from, to),
      );
      if (selectError) return setError(selectError.message);
      setShorts(data);
    })();
  }, []);

  // 見ている動画と前後（スワイプしたらすぐ再生できるように）のショートの音声と立ち絵の URL を、その時点で発行してもらう。
  // 署名付き URL には期限があるので、まとめて最初に取らず、古くなったものは捨ててから取り直す
  useEffect(() => {
    if (!shorts?.length) return;
    const now = Date.now();
    const ids = shorts
      .slice(Math.max(0, active - 1), active + 2)
      .map((s) => s.id)
      .filter((id) => now - (fetchedAt.current.get(id) ?? 0) > REFRESH_MS);
    if (ids.length === 0) return;
    for (const id of ids) fetchedAt.current.set(id, now);
    // 古い URL は期限が切れているかもしれないので、新しい URL が届くまで再生に使わない
    setAudio((prev) => {
      const next = { ...prev };
      for (const id of ids) delete next[id];
      return next;
    });
    setMediaError(null);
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
        // 立ち絵の URL は毎回署名し直されて文字列が変わるので、古くなったときだけ差し替える（画像を取り直させない）
        if (now - charactersFetchedAt.current > REFRESH_MS) {
          charactersFetchedAt.current = now;
          setCharacters(body.characters);
        }
      } catch (e) {
        for (const id of ids) fetchedAt.current.delete(id);
        console.error(e);
        setMediaError(e instanceof Error ? e.message : "音声の URL を取得できませんでした");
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

  if (error) return <StatusMessage tone="error">{error}</StatusMessage>;
  if (shorts === null) return <StatusMessage>読み込んでいます…</StatusMessage>;
  if (shorts.length === 0) {
    return <StatusMessage>ショート動画はまだありません。資料を追加すると作られます。</StatusMessage>;
  }

  const current = shorts[Math.min(active, shorts.length - 1)];
  const url = audio[current.id];

  return (
    <div ref={container} className="relative h-[calc(100dvh-5rem-env(safe-area-inset-bottom))] snap-y snap-mandatory overflow-y-scroll bg-black">
      {shorts.map((short, i) => (
        <section key={short.id} data-index={i} className="flex h-full snap-start snap-always items-center justify-center">
          <p className="px-8 text-center text-lg font-bold text-white">{short.episode.title}</p>
        </section>
      ))}
      {/* Player は 1 つだけ置き、見ている動画の位置に重ねて中身を差し替える。
          ブラウザは操作の前の音声付き再生を止めるので、最初のタップで再生を許された音声をスワイプ後も使い続けるため */}
      <div className="absolute inset-x-0 flex h-full items-center justify-center bg-black" style={{ top: `${active * 100}%` }}>
        <ShortPlayer
          shortId={current.id}
          ready={Boolean(url)}
          inputProps={{
            episode: current.episode,
            timeline: current.timeline,
            audioUrl: url ?? "",
            materialTitle: current.material_title,
            characters,
          }}
          durationSeconds={current.duration_seconds}
        />
        {!url && (
          <p className="absolute px-8 text-center text-sm text-white">
            {url === null ? "この動画は再生できなくなりました" : (mediaError ?? "読み込んでいます…")}
          </p>
        )}
      </div>
    </div>
  );
}

function ShortPlayer({
  shortId,
  ready,
  inputProps,
  durationSeconds,
}: {
  shortId: string;
  ready: boolean;
  inputProps: ShortVideoProps;
  durationSeconds: number;
}) {
  const player = useRef<PlayerRef>(null);

  // 見ている動画が変わったら頭から再生する（最初の 1 本は、ブラウザの制限でタップが要る）
  useEffect(() => {
    const p = player.current;
    if (!p) return;
    if (ready) {
      p.seekTo(0);
      p.play();
    } else {
      p.pause();
    }
  }, [shortId, ready]);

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
