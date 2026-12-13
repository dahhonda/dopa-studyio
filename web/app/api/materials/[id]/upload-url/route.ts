import { bucketName, signedPutUrl } from "@/lib/server/s3";
import { fetchAsUser } from "@/lib/server/user-backend";

// PDF はブラウザから S3 へ直接 PUT する（サーバー処理のリクエストボディは 6 MB までのため）。
// ここでは、資料の行が呼び出した本人のものかを確かめてから、PUT 用の署名付き URL を発行する。

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

export async function POST(request: Request, { params }: RouteContext<"/api/materials/[id]/upload-url">) {
  const { id } = await params;
  if (!UUID.test(id)) return Response.json({ error: "資料の id が不正です" }, { status: 400 });
  if (!bucketName()) {
    // ローカル開発ではバケットをつながない（資料は CLI の dopa register で登録する）
    return Response.json({ error: "アップロード先のバケットが設定されていません" }, { status: 503 });
  }

  const found = await fetchAsUser<{ id: string; status: string }>(request, `materials?id=eq.${id}&select=id,status`);
  if (!found) return Response.json({ error: "サインインが必要です" }, { status: 401 });
  if (!found.ok) return Response.json({ error: "資料を確認できませんでした" }, { status: 502 });
  if (found.rows.length === 0) return Response.json({ error: "資料が見つかりません" }, { status: 404 });
  if (found.rows[0].status !== "uploading") {
    return Response.json({ error: "この資料はアップロード済みです" }, { status: 409 });
  }

  return Response.json({ url: await signedPutUrl(`materials/${id}/source.pdf`, "application/pdf") });
}
