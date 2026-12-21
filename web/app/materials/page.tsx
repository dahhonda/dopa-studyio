"use client";

import { useEffect, useState } from "react";
import { Avatar } from "@/components/Avatar";
import { StatusMessage } from "@/components/StatusMessage";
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
// アップロード中のまま、これだけたっても解析が始まらない資料は、処理中とみなさない（PDF の転送が途中で終わったなど）。
// PUT 用の署名付き URL の有効期限と、大きな PDF の転送時間に余裕を持たせた長さ
const STALLED_UPLOAD_MS = 30 * 60 * 1000;

function latestJob(m: Material): Job | undefined {
  return [...m.jobs].sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
}

function stalledUpload(m: Material): boolean {
  return m.status === "uploading" && Date.now() - Date.parse(m.created_at) > STALLED_UPLOAD_MS;
}

/** 処理中か。資料が「完了」になったあとも、ショートの音声の合成が続くことがある */
function processing(m: Material): boolean {
  if (stalledUpload(m)) return false;
  return (m.status !== "ready" && m.status !== "failed") || latestJob(m)?.status === "running";
}

export default function MaterialsPage() {
  const [materials, setMaterials] = useState<Material[] | null>(null);
  // アップロード・削除したら読み直す
  const [reloadKey, setReloadKey] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const remove = async (m: Material) => {
    const message = processing(m)
      ? `「${m.title}」は処理中です。削除すると処理は失敗します。削除しますか？`
      : `「${m.title}」を削除しますか？投稿・ショート・いいねなどもまとめて消え、元に戻せません。`;
    if (!window.confirm(message)) return;
    setError(null);
    // S3 の PDF・図・音声は、ブラウザからは消せないのでサーバーに消してもらう。
    // 失敗したら資料の行は残し、削除をやり直せるようにする
    try {
      const token = (await backend().auth.getSession()).data.session?.access_token;
      if (!token) throw new Error("サインインし直してください。");
      const response = await fetch(`/api/materials/${m.id}/files`, {
        method: "DELETE",
        headers: { authorization: `Bearer ${token}` },
      });
      if (!response.ok) {
        const body = (await response.json().catch(() => ({}))) as { error?: string };
        throw new Error(body.error ?? `ステータス ${response.status}`);
      }
    } catch (e) {
      setError(`削除できませんでした（${e instanceof Error ? e.message : String(e)}）`);
      return;
    }
    // チャンク・知識項目・投稿・ショート・操作履歴は、外部キーの連鎖削除でまとめて消える
    const { error: deleteError } = await backend().from("materials").delete().eq("id", m.id);
    if (deleteError) setError(`削除できませんでした（${deleteError.message}）`);
    setReloadKey((k) => k + 1);
  };

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let cancelled = false;
    const load = async () => {
      const { data, error } = await backend()
        .from("materials")
        .select("id, title, author, status, page_count, account_avatar_seed, created_at, jobs(kind, status, phase, progress_done, progress_total, error, created_at)")
        .order("created_at", { ascending: false });
      // 読み込みを待つあいだに読み直し（削除・アップロード）や画面の切り替えがあったら、古い結果は捨てる
      if (cancelled) return;
      if (error) console.error(error);
      else setMaterials(data as Material[]);
      // 処理中の資料があるあいだと、読み込みに失敗したときは、数秒おきに読み直す
      if (error || (data as Material[]).some(processing)) {
        timer = setTimeout(load, POLL_MS);
      }
    };
    void load();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [reloadKey]);

  return (
    <>
      <header className="flex items-start justify-between gap-3 border-b border-zinc-200 px-4 py-3 dark:border-zinc-800">
        <h1 className="py-1 font-bold">資料</h1>
        <div className="text-right">
          <UploadButton onUploaded={() => setReloadKey((k) => k + 1)} />
        </div>
      </header>
      {error && <p className="px-4 pt-3 text-sm text-red-600">{error}</p>}
      {materials === null && <StatusMessage>読み込んでいます…</StatusMessage>}
      {materials?.length === 0 && <StatusMessage>まだ資料がありません。</StatusMessage>}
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
                  {stalledUpload(m) ? "処理が始まっていません" : STATUS_LABEL[m.status]}
                  {job?.status === "running" && job.phase && `：${PHASE_LABEL[job.phase] ?? job.phase}`}
                  {job?.status === "running" && job.progress_total ? `（${job.progress_done} / ${job.progress_total}）` : ""}
                </p>
                {job?.status === "failed" && job.error && <p className="mt-1 text-xs text-red-600">{job.error}</p>}
              </div>
              <button
                type="button"
                onClick={() => void remove(m)}
                className="self-start rounded-full px-3 py-1 text-xs text-zinc-500 hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950"
              >
                削除
              </button>
            </li>
          );
        })}
      </ul>
    </>
  );
}
