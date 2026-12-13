"use client";

import { useEffect, useState } from "react";
import { Avatar } from "@/components/Avatar";
import { UploadButton } from "@/components/UploadButton";
import { backend } from "@/lib/backend";

type Job = {
  kind: "parse" | "generate" | "tts";
  status: "pending" | "running" | "succeeded" | "failed";
  phase: string | null;
  progress_done: number;
  progress_total: number | null;
  error: string | null;
  created_at: string;
};

type Material = {
  id: string;
  title: string;
  author: string | null;
  status: "uploading" | "parsing" | "generating" | "ready" | "failed";
  page_count: number | null;
  account_avatar_seed: string | null;
  created_at: string;
  jobs: Job[];
};

const STATUS_LABEL: Record<Material["status"], string> = {
  uploading: "アップロード中",
  parsing: "解析中",
  generating: "生成中",
  ready: "完了",
  failed: "失敗",
};

const PHASE_LABEL: Record<string, string> = {
  figures: "図を取り出しています",
  waiting_gpu: "GPU の起動を待っています",
  extracting: "知識を抜き出しています",
  writing_posts: "投稿を書いています",
  writing_shorts: "ショートの台本を書いています",
  waiting_voicevox: "音声合成の準備をしています",
  synthesizing: "ショートの音声を作っています",
  done: "完了",
};

const POLL_MS = 5000;

function latestJob(m: Material): Job | undefined {
  return [...m.jobs].sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
}

/** 処理中か。資料が「完了」になったあとも、ショートの音声の合成が続くことがある */
function processing(m: Material): boolean {
  return (m.status !== "ready" && m.status !== "failed") || latestJob(m)?.status === "running";
}

export default function MaterialsPage() {
  const [materials, setMaterials] = useState<Material[] | null>(null);
  // アップロードしたら読み直す
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      const { data, error } = await backend()
        .from("materials")
        .select("id, title, author, status, page_count, account_avatar_seed, created_at, jobs(kind, status, phase, progress_done, progress_total, error, created_at)")
        .order("created_at", { ascending: false });
      if (error) console.error(error);
      else setMaterials(data as Material[]);
      // 処理中の資料があるあいだだけ、数秒おきに読み直す
      if ((data as Material[] | null)?.some(processing)) {
        timer = setTimeout(load, POLL_MS);
      }
    };
    void load();
    return () => clearTimeout(timer);
  }, [reloadKey]);

  return (
    <>
      <header className="flex items-start justify-between gap-3 border-b border-zinc-200 px-4 py-3 dark:border-zinc-800">
        <h1 className="py-1 font-bold">資料</h1>
        <div className="text-right">
          <UploadButton onUploaded={() => setReloadKey((k) => k + 1)} />
        </div>
      </header>
      {materials === null && <p className="p-8 text-center text-sm text-zinc-500">読み込んでいます…</p>}
      {materials?.length === 0 && <p className="p-8 text-center text-sm text-zinc-500">まだ資料がありません。</p>}
      <ul>
        {materials?.map((m) => {
          const job = latestJob(m);
          return (
            <li key={m.id} className="flex gap-3 border-b border-zinc-200 px-4 py-3 dark:border-zinc-800">
              <Avatar title={m.title} seed={m.account_avatar_seed} />
              <div className="min-w-0 flex-1">
                <p className="truncate font-bold">{m.title}</p>
                <p className="text-xs text-zinc-500">
                  {[m.author, m.page_count && `${m.page_count} ページ`].filter(Boolean).join("・")}
                </p>
                <p className={`mt-1 text-sm ${m.status === "failed" ? "text-red-600" : ""}`}>
                  {STATUS_LABEL[m.status]}
                  {job?.status === "running" && job.phase && `：${PHASE_LABEL[job.phase] ?? job.phase}`}
                  {job?.status === "running" && job.progress_total ? `（${job.progress_done} / ${job.progress_total}）` : ""}
                </p>
                {m.status === "failed" && job?.error && <p className="mt-1 text-xs text-red-600">{job.error}</p>}
              </div>
            </li>
          );
        })}
      </ul>
    </>
  );
}
