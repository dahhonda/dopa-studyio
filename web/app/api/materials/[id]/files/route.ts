import { rm } from "node:fs/promises";
import path from "node:path";

import { LOCAL_STORAGE_ROOT } from "@/lib/server/local-storage";
import { bucketName, deletePrefix } from "@/lib/server/s3";
import { fetchAsUser } from "@/lib/server/user-backend";
import { isUuid } from "@/lib/server/uuid";

// 資料を削除する前に、S3 にある資料のファイル（PDF・図・音声）を消す。ブラウザからは S3 を消せないので、ここで消す。
// 資料の行（と、連鎖削除で消える投稿など）は、このあとブラウザが消す。先にファイルを消すのは、途中で失敗しても
// 資料の行が残り、削除をやり直せるようにするため。
// 処理中に削除された資料にパイプラインがあとから書いたファイルは、パイプラインの最後に Lambda が消す。

export async function DELETE(request: Request, { params }: RouteContext<"/api/materials/[id]/files">) {
  const { id } = await params;
  if (!isUuid(id)) return Response.json({ error: "資料の id が不正です" }, { status: 400 });
  const local = !bucketName() && process.env.NODE_ENV === "development";
  if (!bucketName() && !local) return Response.json({ error: "バケットが設定されていません" }, { status: 503 });

  const found = await fetchAsUser<{ id: string }>(request, `materials?id=eq.${id}&select=id`);
  if (!found) return Response.json({ error: "サインインが必要です" }, { status: 401 });
  if (!found.ok) return Response.json({ error: "資料を確認できませんでした" }, { status: 502 });
  if (found.rows.length === 0) return Response.json({ error: "資料が見つかりません" }, { status: 404 });

  try {
    if (local) {
      // ローカル開発では、パイプラインのローカルのストレージ（../data/storage）から消す
      await rm(path.join(LOCAL_STORAGE_ROOT, "materials", id), { recursive: true, force: true });
    } else {
      await deletePrefix(`materials/${id}/`);
    }
  } catch (e) {
    console.error(e);
    return Response.json({ error: "資料のファイルを消せませんでした" }, { status: 502 });
  }
  return new Response(null, { status: 204 });
}
