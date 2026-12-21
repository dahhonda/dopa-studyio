import { access } from "node:fs/promises";
import path from "node:path";

import { LOCAL_STORAGE_ROOT } from "@/lib/server/local-storage";
import { bucketName, listKeys, signedGetUrl } from "@/lib/server/s3";
import { fetchAsUser } from "@/lib/server/user-backend";
import { isUuid } from "@/lib/server/uuid";
import { SPEAKERS, type Speaker } from "@/lib/types";

// 動画画面が使う、ショートの音声と立ち絵の署名付き URL を発行する。
// 音声は呼び出した本人のショートのものだけ（RLS で確かめる）。立ち絵は S3 の assets/characters/ にある
// （作者の利用規約があるのでリポジトリには含めず、mise run characters が置く）。

const MAX_IDS = 100;

export async function POST(request: Request) {
  const { ids } = ((await request.json().catch(() => null)) ?? {}) as { ids?: unknown };
  if (!Array.isArray(ids) || ids.length > MAX_IDS || !ids.every((id) => typeof id === "string" && isUuid(id))) {
    return Response.json({ error: `ids には ${MAX_IDS} 件までの id を渡してください` }, { status: 400 });
  }
  const local = !bucketName() && process.env.NODE_ENV === "development";
  if (!bucketName() && !local) return Response.json({ error: "バケットが設定されていません" }, { status: 503 });

  const found = await fetchAsUser<{ id: string; audio_s3_key: string }>(
    request,
    `feed_shorts?id=in.(${ids.join(",")})&select=id,audio_s3_key`,
  );
  if (!found) return Response.json({ error: "サインインが必要です" }, { status: 401 });
  if (!found.ok) return Response.json({ error: "ショートを確認できませんでした" }, { status: 502 });

  if (local) {
    // ローカル開発ではバケットの代わりに、パイプラインのローカルのストレージ（../data/storage）から返す。
    // 立ち絵は data/storage/assets/characters/zundamon.png のように置く
    const audio = Object.fromEntries(found.rows.map((row) => [row.id, localMediaUrl(row.audio_s3_key)]));
    const characters: Partial<Record<Speaker, string>> = {};
    for (const name of SPEAKERS) {
      const key = `assets/characters/${name}.png`;
      const file = path.join(LOCAL_STORAGE_ROOT, key);
      const exists = await access(file).then(
        () => true,
        () => false,
      );
      if (exists) characters[name] = localMediaUrl(key);
    }
    return Response.json({ audio, characters });
  }

  const audio = Object.fromEntries(
    await Promise.all(found.rows.map(async (row) => [row.id, await signedGetUrl(row.audio_s3_key)] as const)),
  );

  // 立ち絵は assets/characters/zundamon.png のような名前の PNG で置く。なければ画面が代わりの絵を出す
  const keys = await listKeys("assets/characters/");
  const characters: Partial<Record<Speaker, string>> = {};
  for (const name of SPEAKERS) {
    const key = `assets/characters/${name}.png`;
    if (keys.includes(key)) characters[name] = await signedGetUrl(key);
  }

  return Response.json({ audio, characters });
}

function localMediaUrl(key: string): string {
  return `/api/local-media?key=${encodeURIComponent(key)}`;
}
