"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { PostCard } from "@/components/PostCard";
import { StatusMessage } from "@/components/StatusMessage";
import { backend } from "@/lib/backend";
import { rankFeed } from "@/lib/feed";
import { readAll } from "@/lib/read-all";
import type { FeedPost, Reaction, ReactionKind } from "@/lib/types";

const PAGE_SIZE = 20;
// v1 は投稿をまとめて読み込み、ブラウザで並べる（1 冊 300〜500 件の想定）
const MAX_POSTS = 3000;

export default function TimelinePage() {
  const [feed, setFeed] = useState<FeedPost[] | null>(null);
  const [reactions, setReactions] = useState<Map<string, Set<ReactionKind>>>(new Map());
  const [visible, setVisible] = useState(PAGE_SIZE);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      const db = backend();
      const [posts, reacted, seen] = await Promise.all([
        readAll<FeedPost>(
          (from, to) =>
            db.from("feed_posts").select("*").order("created_at", { ascending: false }).order("id").range(from, to),
          MAX_POSTS,
        ),
        readAll<Reaction>((from, to) =>
          db.from("post_reactions").select("post_id, kind, created_at").order("id").range(from, to),
        ),
        readAll<{ post_id: string }>((from, to) => db.from("seen_posts").select("post_id").order("post_id").range(from, to)),
      ]);
      const failed = posts.error ?? reacted.error ?? seen.error;
      if (failed) {
        console.error(failed);
        setError("タイムラインを読み込めませんでした。");
        return;
      }
      const reactionRows = reacted.data;
      const seenIds = new Set(seen.data.map((r) => r.post_id));
      setFeed(rankFeed(posts.data, reactionRows, seenIds, Date.now()));
      setReactions(groupReactions(reactionRows));
    })();
  }, []);

  const toggle = useCallback(
    async (post: FeedPost, kind: ReactionKind) => {
      const active = reactions.get(post.id)?.has(kind) ?? false;
      const db = backend();
      const { error } = active
        ? await db.from("post_reactions").delete().eq("post_id", post.id).eq("kind", kind)
        : await db.from("post_reactions").insert({ post_id: post.id, kind });
      if (error) {
        console.error(error);
        return;
      }
      setReactions((prev) => {
        const next = new Map(prev);
        const kinds = new Set(next.get(post.id));
        if (active) kinds.delete(kind);
        else kinds.add(kind);
        next.set(post.id, kinds);
        return next;
      });
    },
    [reactions],
  );

  const sentinel = useInfiniteScroll(() => setVisible((v) => v + PAGE_SIZE));

  if (error) return <StatusMessage tone="error">{error}</StatusMessage>;
  if (!feed) return <StatusMessage>読み込んでいます…</StatusMessage>;
  if (feed.length === 0) {
    return (
      <StatusMessage>
        まだ投稿がありません。「資料」タブから PDF を追加すると、ここに流れてきます。
      </StatusMessage>
    );
  }

  return (
    <>
      <h1 className="sticky top-0 z-10 border-b border-zinc-200 bg-white/90 px-4 py-3 font-bold backdrop-blur dark:border-zinc-800 dark:bg-black/90">
        タイムライン
      </h1>
      {feed.slice(0, visible).map((post) => (
        <PostCard key={post.id} post={post} reactions={reactions.get(post.id) ?? new Set()} onToggle={toggle} />
      ))}
      {visible < feed.length && <div ref={sentinel} className="h-20" />}
    </>
  );
}

function groupReactions(rows: Reaction[]): Map<string, Set<ReactionKind>> {
  const map = new Map<string, Set<ReactionKind>>();
  for (const r of rows) {
    if (!map.has(r.post_id)) map.set(r.post_id, new Set());
    map.get(r.post_id)!.add(r.kind);
  }
  return map;
}

function useInfiniteScroll(onReach: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  const callback = useRef(onReach);
  useEffect(() => {
    callback.current = onReach;
  });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const observer = new IntersectionObserver(([entry]) => entry.isIntersecting && callback.current(), {
      rootMargin: "600px",
    });
    observer.observe(el);
    return () => observer.disconnect();
  });
  return ref;
}
