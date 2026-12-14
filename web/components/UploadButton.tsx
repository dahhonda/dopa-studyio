"use client";

import { useRef, useState } from "react";
import { backend } from "@/lib/backend";

/** S3 のオブジェクトの上限は 5GB だが、本 1 冊としては大きすぎるものを先に断る */
const MAX_BYTES = 200 * 1024 * 1024;

/**
 * PDF を選んで資料を登録する。
 * 1. 資料の行を作る（RLS で本人のものになる）
 * 2. サーバーに PUT 用の署名付き URL を発行してもらう
 * 3. ブラウザから S3 へ直接 PUT する。置かれたことを S3 のイベントで検知して、パイプラインが動き出す
 */
export function UploadButton({ onUploaded }: { onUploaded: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const upload = async (file: File) => {
    setError(null);
    // 端末によっては MIME 型が空や別の値になるので、拡張子でも判断する
    const isPdf = file.type === "application/pdf" || /\.pdf$/i.test(file.name);
    if (!isPdf) return setError("PDF を選んでください。");
    if (file.size > MAX_BYTES) return setError("ファイルが大きすぎます（200MB まで）。");

    setBusy(true);
    const client = backend();
    const id = crypto.randomUUID();
    const title = file.name.replace(/\.pdf$/i, "");
    try {
      const { data } = await client.auth.getSession();
      const token = data.session?.access_token;
      if (!token) throw new Error("サインインし直してください。");

      const { error: insertError } = await client.from("materials").insert({
        id,
        title,
        s3_key: `materials/${id}/source.pdf`,
        account_name: `📘 ${title}bot`,
        account_avatar_seed: id,
      });
      if (insertError) throw new Error(`資料を登録できませんでした（${insertError.message}）`);

      try {
        const response = await fetch(`/api/materials/${id}/upload-url`, {
          method: "POST",
          headers: { authorization: `Bearer ${token}` },
        });
        const body = (await response.json()) as { url?: string; error?: string };
        if (!response.ok || !body.url) throw new Error(body.error ?? `アップロードの準備に失敗しました（${response.status}）`);

        const put = await fetch(body.url, { method: "PUT", headers: { "content-type": "application/pdf" }, body: file });
        if (!put.ok) throw new Error(`アップロードに失敗しました（${put.status}）`);
      } catch (e) {
        // PDF が置かれなかった資料は処理が始まらないので、行を消しておく
        await client.from("materials").delete().eq("id", id);
        throw e;
      }
      onUploaded();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  };

  return (
    <div>
      <input
        ref={input}
        type="file"
        accept="application/pdf,.pdf"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) void upload(file);
        }}
      />
      <button
        type="button"
        disabled={busy}
        onClick={() => input.current?.click()}
        className="rounded-full bg-sky-500 px-4 py-1.5 text-sm font-bold text-white disabled:opacity-50"
      >
        {busy ? "アップロード中…" : "PDF を追加"}
      </button>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
    </div>
  );
}
