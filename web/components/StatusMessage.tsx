/** 画面の中央に出す、読み込み中・空・エラーなどの短い知らせ。 */
export function StatusMessage({ tone = "muted", children }: { tone?: "muted" | "error"; children: React.ReactNode }) {
  return <p className={`p-8 text-center text-sm ${tone === "error" ? "text-red-600" : "text-zinc-500"}`}>{children}</p>;
}
