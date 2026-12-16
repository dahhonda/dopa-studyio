"""PDF の解析。テキストをしおり単位のチャンクに分け、図を取り出す。

v1 では図を解釈しない。将来のために、ページ・位置・キャプションの候補と一緒に保存するだけ。
- 埋め込み画像（raster）: 元の形式のまま取り出す
- ベクター図（vector）: 領域を 1 ページの PDF に切り出して原本とし、PNG のプレビューも作る
- 図らしい描画があるのに領域を決められなかったページ（page）: ページ全体を描画して保存する
"""

import re
from dataclasses import dataclass, field

import pymupdf

# これより文字の少ない PDF はスキャン PDF とみなす（1 ページあたりの平均文字数）
MIN_CHARS_PER_PAGE = 50
# しおりがない PDF を区切るページ数
PAGES_PER_CHUNK_WITHOUT_TOC = 4
# 1 チャンクの上限。超えたらページの境目で分ける
MAX_CHUNK_CHARS = 8000
# 図とみなす最小の大きさ（pt）
MIN_FIGURE_SIZE = 40
# 図のまわりのラベルを拾う余白（pt）
FIGURE_LABEL_MARGIN = 16
# キャプションを探す範囲（図の上下、pt）
CAPTION_SEARCH_DISTANCE = 48
PREVIEW_DPI = 144
# しおりの行き先の位置から、見出しの文字がどれだけ上にはみ出しうるか（pt）
TOC_DEST_TOLERANCE = 16
# ページ番号を探す、ページの上下の帯の高さ（ページの高さに対する割合）
PAGE_NUMBER_BAND = 0.08

CAPTION_PATTERN = re.compile(r"^\s*(図|表|Figure|Fig\.|Table)\s*[0-9０-９]", re.IGNORECASE)
PAGE_NUMBER_LINE = re.compile(r"^\s*[0-9０-９ivxlcdmIVXLCDM]+\s*$")


class ScannedPdfError(Exception):
    """テキストを取り出せない PDF（スキャン PDF）。"""


@dataclass
class ChunkData:
    seq: int
    toc_path: list[str]
    page_start: int  # 1 始まり
    page_end: int
    text: str


@dataclass
class FigureData:
    page: int  # 1 始まり
    bbox: tuple[float, float, float, float]
    kind: str  # raster / vector / page
    original: bytes
    original_ext: str  # png, jpeg, pdf など
    preview: bytes | None
    caption_candidate: str | None


@dataclass
class ParseResult:
    author: str | None
    page_count: int
    chunks: list[ChunkData] = field(default_factory=list)
    figures: list[FigureData] = field(default_factory=list)


def parse_pdf(data: bytes) -> ParseResult:
    doc = pymupdf.open("pdf", data)
    total_chars = sum(len(page.get_text().strip()) for page in doc)
    if total_chars < MIN_CHARS_PER_PAGE * doc.page_count:
        raise ScannedPdfError(f"テキストがほとんど取り出せない（{doc.page_count} ページで {total_chars} 文字）")

    result = ParseResult(
        author=(doc.metadata or {}).get("author") or None,
        page_count=doc.page_count,
    )
    result.chunks = split_into_chunks(doc)
    for page in doc:
        result.figures.extend(extract_figures(doc, page))
    return result


# --- テキストとチャンク ----------------------------------------------------------


@dataclass
class _Anchor:
    path: list[str]
    page: int  # 0 始まり
    y: float


def _page_text(page: pymupdf.Page, y0: float, y1: float) -> str:
    clip = pymupdf.Rect(0, y0, page.rect.width, y1)
    lines = page.get_text("text", clip=clip, sort=True).splitlines()
    # ページ番号はページの上下の帯にしか来ないので、範囲がページの端を含むときだけ、帯の中の行を見る
    # （本文の途中にある「404」だけの行などは消さない。番号と同じ帯に柱やフッタがあっても番号を消す）
    filled = [i for i, line in enumerate(lines) if line.strip()]
    band = page.rect.height * PAGE_NUMBER_BAND

    def count_lines(top: float, bottom: float) -> int:
        text = page.get_text("text", clip=pymupdf.Rect(0, top, page.rect.width, bottom), sort=True)
        return sum(bool(line.strip()) for line in text.splitlines())

    edges = []
    if y0 <= 0:
        edges += filled[: count_lines(0, band)]
    if y1 >= page.rect.height:
        edges += filled[max(0, len(filled) - count_lines(page.rect.height - band, page.rect.height)) :]
    drop = {i for i in edges if PAGE_NUMBER_LINE.match(lines[i])}
    return "\n".join(line for i, line in enumerate(lines) if i not in drop)


def _anchors_from_toc(doc: pymupdf.Document) -> list[_Anchor]:
    anchors: list[_Anchor] = []
    stack: list[str] = []
    for level, title, page_number, dest in doc.get_toc(simple=False):
        stack = [*stack[: level - 1], title]
        if page_number < 1:
            continue
        page = doc[page_number - 1]
        hits = page.search_for(title)
        to = dest.get("to") if dest.get("kind") == pymupdf.LINK_GOTO else None
        if to is not None and to.y > 0:
            # しおりが位置を持っていれば、その位置より下で最初に見つかったものを見出しとする
            # （見出しより上の本文に同じ語があっても間違えない）
            below = [hit for hit in hits if hit.y0 >= to.y - TOC_DEST_TOLERANCE]
            y = min(hit.y0 for hit in below) if below else to.y
        else:
            y = hits[0].y0 if hits else 0.0
        anchors.append(_Anchor(list(stack), page_number - 1, y))
    anchors.sort(key=lambda a: (a.page, a.y))
    return anchors


def split_into_chunks(doc: pymupdf.Document) -> list[ChunkData]:
    anchors = _anchors_from_toc(doc)
    if not anchors:
        anchors = [_Anchor([], p, 0.0) for p in range(0, doc.page_count, PAGES_PER_CHUNK_WITHOUT_TOC)]
    elif anchors[0].page > 0 or anchors[0].y > 0:
        # しおりより前のページ（表紙・まえがきなど）は捨てずにチャンクにする
        anchors.insert(0, _Anchor([], 0, 0.0))

    pieces: list[tuple[list[str], int, int, str]] = []
    for i, anchor in enumerate(anchors):
        end = anchors[i + 1] if i + 1 < len(anchors) else _Anchor([], doc.page_count - 1, float("inf"))
        page_texts: list[tuple[int, str]] = []
        for number in range(anchor.page, end.page + 1):
            page = doc[number]
            y0 = anchor.y if number == anchor.page else 0.0
            y1 = end.y if number == end.page else page.rect.height
            text = _page_text(page, y0, min(y1, page.rect.height)).strip()
            if text:
                page_texts.append((number + 1, text))
        pieces.extend(_split_long(anchor.path, page_texts))

    chunks: list[ChunkData] = []
    for path, page_start, page_end, text in pieces:
        # 見出しだけのチャンク（章の扉など）は捨てる
        body = re.sub(r"〔p\.\d+〕", "", text)
        if len(body.strip()) - sum(len(t) for t in path) < 20:
            continue
        chunks.append(ChunkData(len(chunks), path, page_start, page_end, text))
    return chunks


def page_marker(page_number: int) -> str:
    """チャンクのテキストに入れるページの区切りの目印。LLM が参照ページを付ける手がかりにする。"""
    return f"〔p.{page_number}〕"


def _join_pages(page_texts: list[tuple[int, str]]) -> str:
    return "\n".join(f"{page_marker(n)}\n{t}" for n, t in page_texts)


def _split_long(path: list[str], page_texts: list[tuple[int, str]]) -> list[tuple[list[str], int, int, str]]:
    pieces: list[tuple[list[str], int, int, str]] = []
    current: list[tuple[int, str]] = []
    for page_number, text in page_texts:
        if current and sum(len(t) for _, t in current) + len(text) > MAX_CHUNK_CHARS:
            pieces.append((path, current[0][0], current[-1][0], _join_pages(current)))
            current = []
        current.append((page_number, text))
    if current:
        pieces.append((path, current[0][0], current[-1][0], _join_pages(current)))
    return pieces


# --- 図 -------------------------------------------------------------------------


def _find_caption(page: pymupdf.Page, bbox: pymupdf.Rect) -> str | None:
    blocks = sorted(page.get_text("blocks"), key=lambda b: (b[1], b[0]))
    best: tuple[float, int] | None = None
    for i, block in enumerate(blocks):
        rect, text = pymupdf.Rect(block[:4]), block[4].strip()
        if not CAPTION_PATTERN.match(text):
            continue
        distance = rect.y0 - bbox.y1 if rect.y0 >= bbox.y1 - 2 else bbox.y0 - rect.y1
        if -2 <= distance <= CAPTION_SEARCH_DISTANCE and (best is None or distance < best[0]):
            best = (distance, i)
    if best is None:
        return None
    # 折り返したキャプションは別のブロックになることがあるので、すぐ下に続くブロックをつなげる。
    # 横に並ぶ別のブロック（隣の段など）は飛ばし、図の中に入ったら止める
    first = pymupdf.Rect(blocks[best[1]][:4])
    parts = [blocks[best[1]]]
    for block in blocks[best[1] + 1 :]:
        rect = pymupdf.Rect(block[:4])
        if rect.x1 <= first.x0 or rect.x0 >= first.x1:
            continue
        if rect.intersects(bbox) or block[1] - parts[-1][3] > 6 or CAPTION_PATTERN.match(block[4].strip()):
            break
        parts.append(block)
    return _join_lines("\n".join(b[4] for b in parts))


def _join_lines(text: str) -> str:
    """折り返しの改行を取り除く。英単語どうしの境目だけは空白を残す。"""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    joined = ""
    for line in lines:
        if joined and joined[-1].isascii() and joined[-1].isalnum() and line[0].isascii() and line[0].isalnum():
            joined += " "
        joined += line
    return re.sub(r"\s+", " ", joined)


def _extract_raster(doc: pymupdf.Document, page: pymupdf.Page) -> list[FigureData]:
    figures = []
    seen: set[int] = set()
    for info in page.get_image_info(xrefs=True):
        xref, bbox = info["xref"], pymupdf.Rect(info["bbox"])
        if xref == 0 or xref in seen or min(bbox.width, bbox.height) < MIN_FIGURE_SIZE:
            continue
        seen.add(xref)
        image = doc.extract_image(xref)
        figures.append(
            FigureData(
                page=page.number + 1,
                bbox=tuple(bbox),
                kind="raster",
                original=image["image"],
                original_ext=image["ext"],
                preview=None,
                caption_candidate=_find_caption(page, bbox),
            )
        )
    return figures


def _is_background(drawings: list[dict]) -> bool:
    """線を含まない塗りつぶしだけの描画（コードブロックや表の背景）か。"""
    return all(d["type"] == "f" for d in drawings)


def _merge_close(rects: list[pymupdf.Rect], gap: float) -> list[pymupdf.Rect]:
    merged = [pymupdf.Rect(r) for r in rects]
    changed = True
    while changed:
        changed = False
        for i in range(len(merged)):
            for j in range(i + 1, len(merged)):
                if (merged[i] + (-gap, -gap, gap, gap)).intersects(merged[j]):
                    merged[i] |= merged[j]
                    del merged[j]
                    changed = True
                    break
            if changed:
                break
    return merged


def _vector_regions(page: pymupdf.Page) -> tuple[list[pymupdf.Rect], bool]:
    """ベクター図の領域と、図らしい描画があったのに領域にならなかったかどうかを返す。"""
    drawings = page.get_drawings()
    if not drawings:
        return [], False
    clusters = page.cluster_drawings(drawings=drawings)
    candidates = []
    for cluster in clusters:
        members = [d for d in drawings if cluster.contains(d["rect"])]
        if members and not _is_background(members):
            candidates.append(cluster)
    merged = _merge_close(candidates, FIGURE_LABEL_MARGIN)
    regions = [r for r in merged if min(r.width, r.height) >= MIN_FIGURE_SIZE]
    # 縦横どちらも小さい描画（アイコン・チェックボックス・小さな囲み）しかなければ、図の検出に失敗したとはみなさない
    leftover = not regions and any(max(r.width, r.height) >= MIN_FIGURE_SIZE for r in merged)
    if not regions:
        return [], leftover
    # ページのレイアウトの解析は重いので、1 回だけ行って図ごとに使い回す
    blocks = page.get_text("dict")["blocks"]
    body_size = _body_font_size(blocks)
    return [_with_labels(blocks, body_size, r) for r in regions], leftover


def _with_labels(blocks: list[dict], body_size: float, region: pymupdf.Rect) -> pymupdf.Rect:
    """図のまわりにあるテキスト（ラベル）を領域に含める。

    - 描画の領域の中に収まっている行は、大きさに関係なく含める（箱の中の文字など）
    - 領域の外にはみ出している行は、本文より小さい文字のときだけ含める。段落の最後の短い行は
      幅だけでは図のラベルと区別できないが、文字の大きさなら区別できることが多い
    """
    area = region + (-FIGURE_LABEL_MARGIN, -FIGURE_LABEL_MARGIN, FIGURE_LABEL_MARGIN, FIGURE_LABEL_MARGIN)
    inner = region + (-2, -2, 2, 2)
    result = pymupdf.Rect(region)
    for block in blocks:
        for line in block.get("lines", []):
            rect = pymupdf.Rect(line["bbox"])
            text = "".join(span["text"] for span in line["spans"]).strip()
            if not text or not rect.intersects(area) or CAPTION_PATTERN.match(text):
                continue
            size = max(span["size"] for span in line["spans"])
            if inner.contains(rect) or size < body_size * 0.95:
                result |= rect
    return result + (-4, -4, 4, 4)


def _body_font_size(blocks: list[dict]) -> float:
    """ページで最も多くの文字に使われている文字の大きさ（＝本文の大きさ）。blocks は get_text("dict") のもの。"""
    counts: dict[float, int] = {}
    for block in blocks:
        for line in block.get("lines", []):
            for span in line["spans"]:
                size = round(span["size"], 1)
                counts[size] = counts.get(size, 0) + len(span["text"].strip())
    return max(counts, key=lambda s: counts[s]) if counts else 10.0


def _clip_to_pdf(doc: pymupdf.Document, page: pymupdf.Page, clip: pymupdf.Rect) -> bytes:
    out = pymupdf.open()
    target = out.new_page(width=clip.width, height=clip.height)
    target.show_pdf_page(target.rect, doc, page.number, clip=clip)
    return out.tobytes(garbage=3, deflate=True)


def extract_figures(doc: pymupdf.Document, page: pymupdf.Page) -> list[FigureData]:
    figures = _extract_raster(doc, page)
    regions, leftover = _vector_regions(page)
    for region in regions:
        clip = region & page.rect
        figures.append(
            FigureData(
                page=page.number + 1,
                bbox=tuple(clip),
                kind="vector",
                original=_clip_to_pdf(doc, page, clip),
                original_ext="pdf",
                preview=page.get_pixmap(dpi=PREVIEW_DPI, clip=clip).tobytes("png"),
                caption_candidate=_find_caption(page, clip),
            )
        )
    if leftover:
        png = page.get_pixmap(dpi=PREVIEW_DPI).tobytes("png")
        figures.append(
            FigureData(
                page=page.number + 1,
                bbox=tuple(page.rect),
                kind="page",
                original=png,
                original_ext="png",
                preview=None,
                caption_candidate=None,
            )
        )
    return figures
