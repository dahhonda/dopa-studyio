"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { backend } from "@/lib/backend";
import type { FeedPost, ReactionKind } from "@/lib/types";
import { Avatar } from "./Avatar";

const STYLE_LABEL = { surprise: "意外な発見", question: "考えてみよう", tips: "実務 Tips", quiz: "クイズ" } as const;

/** これより短い表示は、読まずにスクロールしたとみなして記録しない。 */
const MIN_DWELL_MS = 500;

export function PostCard({
  post,
  reactions,
  onToggle,
}: {
  post: FeedPost;
  reactions: Set<ReactionKind>;
  onToggle: (post: FeedPost, kind: ReactionKind) => void;
}) {
  const ref = useImpression(post.id);
  const [revealed, setRevealed] = useState(false);

  return (
    <article ref={ref} className="flex gap-3 border-b border-zinc-200 px-4 py-3 dark:border-zinc-800">
      <Avatar title={post.material_title} seed={post.account_avatar_seed} />
      <div className="min-w-0 flex-1">
        <header className="flex items-baseline gap-2 text-sm">
          <span className="truncate font-bold">{post.account_name ?? post.material_title}</span>
          <span className="shrink-0 text-xs text-zinc-500">{STYLE_LABEL[post.style]}</span>
        </header>

        <Link href={`/posts/${post.id}`} className="block">
          <p className="mt-1 whitespace-pre-wrap leading-relaxed">{post.body}</p>
        </Link>

        {post.quiz && (
          <div className="mt-2 rounded-xl border border-zinc-200 p-3 text-sm dark:border-zinc-700">
            <p className="font-bold">{post.quiz.question}</p>
            <ol className="mt-2 flex flex-col gap-1">
              {post.quiz.choices.map((choice, i) => (
                <li
                  key={i}
                  className={
                    revealed && i === post.quiz!.answer_index ? "font-bold text-emerald-600" : "text-zinc-700 dark:text-zinc-300"
                  }
                >
                  {String.fromCharCode(65 + i)}. {choice}
                </li>
              ))}
            </ol>
            {revealed ? (
              <p className="mt-2 text-zinc-600 dark:text-zinc-400">{post.quiz.explanation}</p>
            ) : (
              <button type="button" onClick={() => setRevealed(true)} className="mt-2 text-sky-600">
                答えを見る
              </button>
            )}
          </div>
        )}

        <footer className="mt-2 flex items-center gap-5 text-sm text-zinc-500">
          <Link href={`/posts/${post.id}`} className="truncate text-xs hover:underline">
            📖 {post.material_title}・p.{post.page_refs.join(", ")}
          </Link>
          <span className="ml-auto flex gap-4">
            <ReactionButton active={reactions.has("like")} onClick={() => onToggle(post, "like")} label="いいね">
              {reactions.has("like") ? "❤️" : "🤍"}
            </ReactionButton>
            <ReactionButton
              active={reactions.has("bookmark")}
              onClick={() => onToggle(post, "bookmark")}
              label="ブックマーク"
            >
              {reactions.has("bookmark") ? "🔖" : "📑"}
            </ReactionButton>
            <ReactionButton
              active={reactions.has("not_interested")}
              onClick={() => onToggle(post, "not_interested")}
              label="興味なし"
            >
              🙅
            </ReactionButton>
          </span>
        </footer>
      </div>
    </article>
  );
}

function ReactionButton({
  active,
  onClick,
  label,
  children,
}: {
  active: boolean;
  onClick: () => void;
  label: string;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      aria-pressed={active}
      className={active ? "opacity-100" : "opacity-60"}
    >
      {children}
    </button>
  );
}

/** 画面に半分以上出ていた時間を測り、見えなくなったとき（画面から外れた・タブやアプリを離れた）に表示ログ（post_impressions）に書く。 */
function useImpression(postId: string) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    let shownAt: number | null = null;
    let intersecting = false;
    const flush = () => {
      if (shownAt === null) return;
      const dwell = Date.now() - shownAt;
      shownAt = null;
      if (dwell >= MIN_DWELL_MS) {
        void backend().from("post_impressions").insert({ post_id: postId, dwell_ms: dwell });
      }
    };
    const observer = new IntersectionObserver(
      ([entry]) => {
        intersecting = entry.isIntersecting;
        if (intersecting && document.visibilityState === "visible") shownAt ??= Date.now();
        else flush();
      },
      { threshold: 0.5 },
    );
    // タブやアプリを離れても IntersectionObserver は知らせてこないので、離れたら書き、戻ったら測り直す
    const onVisibilityChange = () => {
      if (document.visibilityState === "hidden") flush();
      else if (intersecting) shownAt ??= Date.now();
    };
    observer.observe(el);
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      observer.disconnect();
      document.removeEventListener("visibilitychange", onVisibilityChange);
      flush();
    };
  }, [postId]);
  return ref;
}
