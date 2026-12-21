import "server-only";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** 資料やショートの id（小文字の UUID）の形か */
export function isUuid(id: string): boolean {
  return UUID.test(id);
}
