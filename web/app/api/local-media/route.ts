import { readFile } from "node:fs/promises";
import path from "node:path";

import { LOCAL_STORAGE_ROOT as ROOT } from "@/lib/server/local-storage";

// ローカル開発用: バケットをつながないあいだ、パイプラインのローカルのストレージ（../data/storage）にある
// 音声などを返す。本番（next build したもの）では使えない。

const TYPES: Record<string, string> = { ".wav": "audio/wav", ".png": "image/png", ".jpg": "image/jpeg" };

export async function GET(request: Request) {
  if (process.env.NODE_ENV !== "development") return new Response(null, { status: 404 });
  const key = new URL(request.url).searchParams.get("key") ?? "";
  const file = path.resolve(ROOT, key);
  if (!file.startsWith(ROOT + path.sep)) return new Response(null, { status: 400 });
  try {
    return new Response(await readFile(file), {
      headers: { "content-type": TYPES[path.extname(file)] ?? "application/octet-stream" },
    });
  } catch {
    return new Response(null, { status: 404 });
  }
}
