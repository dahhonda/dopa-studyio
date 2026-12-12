/**
 * チャンクのテキストから、指定したページの部分だけを取り出す。
 * チャンクにはパイプラインがページの区切りの目印（〔p.数字〕）を入れている（pipeline の parse.page_marker）。
 */
const MARKER = /〔p\.(\d+)〕\n?/g;

export function pagesFromChunk(text: string, pages: number[]): { page: number; text: string }[] {
  const parts: { page: number; text: string }[] = [];
  const matches = [...text.matchAll(MARKER)];
  matches.forEach((m, i) => {
    const start = m.index! + m[0].length;
    const end = i + 1 < matches.length ? matches[i + 1].index! : text.length;
    parts.push({ page: Number(m[1]), text: joinWrappedLines(text.slice(start, end)) });
  });
  const wanted = parts.filter((p) => pages.includes(p.page));
  return wanted.length > 0 ? wanted : parts;
}

/** PDF の行の折り返しで入った改行を取り除く。段落の区切り（空行）は残す。 */
function joinWrappedLines(text: string): string {
  return text
    .trim()
    .split(/\n\s*\n/)
    .map((paragraph) =>
      paragraph
        .split("\n")
        .map((line) => line.trim())
        .reduce((joined, line) => {
          if (!joined) return line;
          const asciiBoundary = /[A-Za-z0-9]$/.test(joined) && /^[A-Za-z0-9]/.test(line);
          return joined + (asciiBoundary ? " " : "") + line;
        }, ""),
    )
    .join("\n\n");
}
