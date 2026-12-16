"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Avatar } from "@/components/Avatar";
import { StatusMessage } from "@/components/StatusMessage";
import { backend } from "@/lib/backend";
import { pagesFromChunk } from "@/lib/excerpt";
import type { FeedPost } from "@/lib/types";

type Excerpt = { tocPath: string[]; pages: { page: number; text: string }[] };

export default function PostDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [post, setPost] = useState<FeedPost | null>(null);
  const [excerpt, setExcerpt] = useState<Excerpt | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      const db = backend();
      const { data, error } = await db.from("feed_posts").select("*").eq("id", id).maybeSingle();
      if (error || !data) {
        setError("投稿が見つかりませんでした。");
        return;
      }
      const found = data as FeedPost;
      setPost(found);
      void db.from("post_impressions").insert({ post_id: found.id, dwell_ms: 0, expanded: true });

      // 知識項目の元になったチャンク（原文抜粋）を、知識項目に埋め込んで 1 回で取る
      const item = await db
        .from("knowledge_items")
        .select("chunks(toc_path, text)")
        .eq("id", found.knowledge_item_id)
        .single();
      const chunk = item.data?.chunks as { toc_path: string[]; text: string } | null | undefined;
      if (item.error || !chunk) return;
      setExcerpt({ tocPath: chunk.toc_path, pages: pagesFromChunk(chunk.text, found.page_refs) });
    })();
  }, [id]);

  if (error) return <StatusMessage tone="error">{error}</StatusMessage>;
  if (!post) return <StatusMessage>読み込んでいます…</StatusMessage>;

  return (
    <article className="px-4 py-3">
      <Link href="/" className="text-sm text-sky-600">
        ← タイムライン
      </Link>
      <header className="mt-3 flex items-center gap-3">
        <Avatar title={post.material_title} seed={post.account_avatar_seed} />
        <span className="font-bold">{post.account_name ?? post.material_title}</span>
      </header>
      <p className="mt-3 whitespace-pre-wrap text-lg leading-relaxed">{post.body}</p>

      <section className="mt-6">
        <h2 className="font-bold">くわしく</h2>
        <p className="mt-2 whitespace-pre-wrap leading-relaxed text-zinc-700 dark:text-zinc-300">{post.detail}</p>
      </section>

      <section className="mt-6 rounded-xl bg-zinc-100 p-4 text-sm dark:bg-zinc-900">
        <h2 className="font-bold">
          原典：{post.material_title}・p.{post.page_refs.join(", ")}
        </h2>
        {/* 原文は長いので、読みたいときだけ開く */}
        {excerpt && (
          <details className="mt-2">
            <summary className="cursor-pointer text-sky-600">原文を表示</summary>
            <p className="mt-2 text-xs text-zinc-500">{excerpt.tocPath.join(" > ")}</p>
            {excerpt.pages.map(({ page, text }) => (
              <div key={page} className="mt-3">
                <p className="text-xs font-bold text-zinc-500">p.{page}</p>
                <p className="mt-1 whitespace-pre-wrap leading-relaxed">{text}</p>
              </div>
            ))}
          </details>
        )}
        <p className="mt-3 text-xs text-zinc-500">
          投稿と解説は LLM が原典をもとに書いたものです。正確さは原文と照らし合わせて確かめてください。
        </p>
      </section>
    </article>
  );
}
