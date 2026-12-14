import type { PostgrestError } from "@aws-amplifygen3/postgrest-js";

/** Data API が 1 回の読み取りで返す最大の行数（limit をこれより大きくしても増えない） */
const MAX_ROWS_PER_READ = 1000;

/**
 * 1 回の読み取りの上限を超える行も、続きを読みに行ってまとめて返す（最大 limit 行）。
 * page は from〜to 行目（0 始まり、両端を含む）を読むクエリ。読むたびに順番がずれないよう、一意に決まる order を付ける。
 */
export async function readAll<T>(
  page: (from: number, to: number) => PromiseLike<{ data: unknown; error: PostgrestError | null }>,
  limit = Infinity,
): Promise<{ data: T[]; error: PostgrestError | null }> {
  const rows: T[] = [];
  while (rows.length < limit) {
    const size = Math.min(MAX_ROWS_PER_READ, limit - rows.length);
    const { data, error } = await page(rows.length, rows.length + size - 1);
    if (error) return { data: rows, error };
    const got = (data ?? []) as T[];
    rows.push(...got);
    if (got.length < size) break;
  }
  return { data: rows, error: null };
}
