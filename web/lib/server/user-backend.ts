import "server-only";

/**
 * ブラウザから受け取ったユーザーの JWT で Data API を読む。RLS が効くので、本人の行しか返らない。
 * Authorization ヘッダーがなければ null を返す（呼び出し側で 401 にする）。
 */
export async function fetchAsUser<T>(request: Request, path: string): Promise<{ ok: boolean; rows: T[] } | null> {
  const authorization = request.headers.get("authorization");
  if (!authorization?.startsWith("Bearer ")) return null;
  const response = await fetch(`${process.env.AMPLIFY_BACKEND_URL}/rest/${path}`, {
    headers: { apikey: process.env.AMPLIFY_BACKEND_PUBLISHABLE_KEY!, authorization },
    cache: "no-store",
  });
  if (!response.ok) return { ok: false, rows: [] };
  return { ok: true, rows: (await response.json()) as T[] };
}
