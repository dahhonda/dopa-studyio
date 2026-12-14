const COLORS = ["bg-sky-500", "bg-emerald-500", "bg-amber-500", "bg-rose-500", "bg-violet-500", "bg-teal-500"];

function hash(text: string): number {
  let h = 0;
  for (const c of text) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return h;
}

/** 資料ごとの仮想アカウントのアイコン。書名の 1 文字目を、種から決めた色の丸に置く。 */
export function Avatar({ title, seed }: { title: string; seed: string | null }) {
  const color = COLORS[hash(seed ?? title) % COLORS.length];
  return (
    <div
      className={`flex size-10 shrink-0 items-center justify-center rounded-full text-lg font-bold text-white ${color}`}
      aria-hidden
    >
      {Array.from(title.trim())[0]}
    </div>
  );
}
