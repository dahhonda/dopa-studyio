import { PutObjectCommand, S3Client } from "@aws-sdk/client-s3";
import { getSignedUrl } from "@aws-sdk/s3-request-presigner";

// PDF はブラウザから S3 へ直接 PUT する（サーバー処理のリクエストボディは 6 MB までのため）。
// ここでは、資料の行が呼び出した本人のものかを確かめてから、PUT 用の署名付き URL を発行する。
// BUCKET_NAME と BUCKET_REGION は Amplify の s3 統合が渡す（サーバー側だけで読める）

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const EXPIRES_SECONDS = 600;

let s3: S3Client | undefined;

export async function POST(request: Request, { params }: RouteContext<"/api/materials/[id]/upload-url">) {
  const { id } = await params;
  if (!UUID.test(id)) return Response.json({ error: "資料の id が不正です" }, { status: 400 });

  const authorization = request.headers.get("authorization");
  if (!authorization?.startsWith("Bearer ")) {
    return Response.json({ error: "サインインが必要です" }, { status: 401 });
  }

  const bucket = process.env.BUCKET_NAME;
  if (!bucket) {
    // ローカル開発ではバケットをつながない（資料は CLI の dopa register で登録する）
    return Response.json({ error: "アップロード先のバケットが設定されていません" }, { status: 503 });
  }

  // 呼び出した本人の JWT で読む。RLS により、他人の資料は見つからない
  const backendUrl = process.env.AMPLIFY_BACKEND_URL!;
  const found = await fetch(`${backendUrl}/rest/materials?id=eq.${id}&select=id,status`, {
    headers: { apikey: process.env.AMPLIFY_BACKEND_PUBLISHABLE_KEY!, authorization },
    cache: "no-store",
  });
  if (!found.ok) return Response.json({ error: "資料を確認できませんでした" }, { status: 502 });
  const rows = (await found.json()) as { id: string; status: string }[];
  if (rows.length === 0) return Response.json({ error: "資料が見つかりません" }, { status: 404 });
  if (rows[0].status !== "uploading") {
    return Response.json({ error: "この資料はアップロード済みです" }, { status: 409 });
  }

  s3 ??= new S3Client({ region: process.env.BUCKET_REGION });
  const url = await getSignedUrl(
    s3,
    new PutObjectCommand({ Bucket: bucket, Key: `materials/${id}/source.pdf`, ContentType: "application/pdf" }),
    { expiresIn: EXPIRES_SECONDS },
  );
  return Response.json({ url });
}
