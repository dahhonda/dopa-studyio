import "server-only";
import path from "node:path";

/** ローカル開発で、バケットの代わりに使うパイプラインのローカルのストレージ（../data/storage） */
export const LOCAL_STORAGE_ROOT = path.resolve(process.cwd(), "..", "data", "storage");
