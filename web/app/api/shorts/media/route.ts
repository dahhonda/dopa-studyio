import { access } from "node:fs/promises";
import path from "node:path";

import { bucketName, listKeys, signedGetUrl } from "@/lib/server/s3";
import { fetchAsUser } from "@/lib/server/user-backend";

// 動画画面が使う、ショートの音声と立ち絵の署名付き URL を発行する。
// 音声は呼び出した本人のショートのものだけ（RLS で確かめる）。立ち絵は S3 の assets/characters/ に利用者が置く
// （VOICEVOX の立ち絵には別の利用条件があるので、リポジトリには含めない）。

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const MAX_IDS = 100;
const CHARACTERS = ["zundamon", "metan"] as const;

export async function POST(request: Request) {
  const { ids } = ((await request.json().catch(() => null)) ?? {}) as { ids?: unknown };
  if (!Array.isArray(ids) || ids.length > MAX_IDS || !ids.every((id) => typeof id === "string" && UUID.test(id))) {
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
    const characters: Partial<Record<(typeof CHARACTERS)[number], string>> = {};
    for (const name of CHARACTERS) {
      const key = `assets/characters/${name}.png`;
      const file = path.resolve(process.cwd(), "..", "data", "storage", key);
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

  // 立ち絵は assets/characters/zundamon.png のような名前で置く（拡張子は問わない）。なければ画面が代わりの絵を出す
  const keys = await listKeys("assets/characters/");
  const characters: Partial<Record<(typeof CHARACTERS)[number], string>> = {};
  for (const name of CHARACTERS) {
    const key = keys.find((k) => k.split("/").pop()?.split(".")[0] === name);
    if (key) characters[name] = await signedGetUrl(key);
  }

  return Response.json({ audio, characters });
}

function localMediaUrl(key: string): string {
  return `/api/local-media?key=${encodeURIComponent(key)}`;
}
