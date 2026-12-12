"""サンプル教材の Markdown 原稿から PDF を作る。

    uv run scripts/build_sample_pdf.py ../samples/web-api-performance/book.md

出力は原稿と同じディレクトリの book.pdf（gitignore 済み）。パイプラインの解析を一通り試せるように、
しおり、ページ番号、コードブロック、ベクター図、埋め込み画像を含める。
"""

import io
import random
import re
import sys
from dataclasses import dataclass, field
from html import escape
from pathlib import Path

import pymupdf

PAGE = pymupdf.paper_rect("a5")
MARGIN = 48
CONTENT = PAGE + (MARGIN, MARGIN, -MARGIN, -MARGIN - 12)
FIGURE_HEIGHT = 150

CSS = """
body { font-size: 10pt; line-height: 1.7; }
h1 { font-size: 16pt; margin: 0 0 18pt 0; }
h2 { font-size: 12pt; margin: 16pt 0 6pt 0; }
p { margin: 0 0 6pt 0; text-align: justify; }
pre { font-family: monospace; font-size: 8pt; line-height: 1.4; background-color: #f3f3f3; padding: 6pt; }
.figure-space { margin: 10pt 0 0 0; }
.caption { font-size: 8.5pt; text-align: center; margin: 4pt 0 12pt 0; }
"""


@dataclass
class Chapter:
    title: str
    sections: list[str] = field(default_factory=list)
    html: list[str] = field(default_factory=list)


@dataclass
class VectorFigure:
    kind: str
    caption: str


def parse(markdown: str) -> tuple[dict[str, str], list[Chapter], list[VectorFigure], dict[str, bytes]]:
    meta: dict[str, str] = {}
    if markdown.startswith("---\n"):
        header, markdown = markdown[4:].split("\n---\n", 1)
        meta = dict(line.split(": ", 1) for line in header.splitlines() if line)
    markdown = re.sub(r"<!--.*?-->", "", markdown, flags=re.S)

    chapters: list[Chapter] = []
    vectors: list[VectorFigure] = []
    images: dict[str, bytes] = {}
    lines = markdown.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("# "):
            chapters.append(Chapter(line[2:].strip()))
            chapters[-1].html.append(f"<h1>{escape(line[2:].strip())}</h1>")
        elif line.startswith("## "):
            chapters[-1].sections.append(line[3:].strip())
            chapters[-1].html.append(f"<h2>{escape(line[3:].strip())}</h2>")
        elif line.startswith("```"):
            code = []
            i += 1
            while not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            chapters[-1].html.append(f"<pre>{escape(chr(10).join(code))}</pre>")
        elif m := re.match(r"!(vector|raster)-figure\[(.+?)\]\((.+?)\)", line):
            style, kind, caption = m.groups()
            if style == "vector":
                vectors.append(VectorFigure(kind, caption))
                chapters[-1].html.append(f'<p class="figure-space" style="margin-top:{FIGURE_HEIGHT}px"></p>')
            else:
                name = f"{kind}.png"
                images[name] = RASTER_FIGURES[kind]()
                chapters[-1].html.append(f'<p style="text-align:center"><img src="{name}" width="260"/></p>')
            chapters[-1].html.append(f'<p class="caption">{escape(caption)}</p>')
        elif line.strip():
            paragraph = [line.strip()]
            while i + 1 < len(lines) and lines[i + 1].strip() and not re.match(r"(#|```|!)", lines[i + 1]):
                i += 1
                paragraph.append(lines[i].strip())
            chapters[-1].html.append(f"<p>{escape(''.join(paragraph))}</p>")
        i += 1
    return meta, chapters, vectors, images


# --- 埋め込み画像（ラスター） -------------------------------------------------


def latency_histogram() -> bytes:
    """応答時間のヒストグラムを PNG にする。文字は入れない（図の説明はキャプションが担う）。

    大半は 50ms 前後で返り、一部だけが長い裾を引く。縦軸は平方根のスケールにして裾も見えるようにする。
    """
    rng = random.Random(42)
    samples = [
        rng.lognormvariate(3.9, 0.2) if rng.random() < 0.85 else 100 + rng.expovariate(1 / 120) for _ in range(5000)
    ]
    samples = [s for s in samples if s < 400]
    bins = [0] * 40
    for s in samples:
        bins[int(s // 10)] += 1
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=300)
    base, left, width = 270, 30, 540
    bar_w = width / len(bins)
    scale = 230 / max(bins) ** 0.5
    for k, count in enumerate(bins):
        x0 = left + k * bar_w
        top = base - count**0.5 * scale
        page.draw_rect(pymupdf.Rect(x0 + 1, top, x0 + bar_w - 1, base), fill=(0.3, 0.5, 0.8), color=None)
    page.draw_line((left, base), (left + width, base), color=(0, 0, 0), width=1.5)
    mean = sum(samples) / len(samples)
    mx = left + mean / 400 * width
    page.draw_line((mx, 20), (mx, base), color=(0.8, 0.1, 0.1), width=2, dashes="[6] 0")
    return page.get_pixmap(dpi=144).tobytes("png")


RASTER_FIGURES = {"latency-histogram": latency_histogram}


# --- ベクター図 -----------------------------------------------------------------


JAPANESE_FONT = pymupdf.Font("japan")


def label(page: pymupdf.Page, center: pymupdf.Point, text: str, size: float = 8) -> None:
    """日本語のラベルを中央揃えで置く。このフォントは英数字や空白も全角幅になるので、全角文字だけで書く。"""
    width = JAPANESE_FONT.text_length(text, fontsize=size)
    page.insert_text(center + (-width / 2, size / 3), text, fontname="japan", fontsize=size)


def arrow(page: pymupdf.Page, start: pymupdf.Point, end: pymupdf.Point) -> None:
    page.draw_line(start, end, color=(0.2, 0.2, 0.2), width=1)
    direction = (end - start).unit
    normal = pymupdf.Point(-direction.y, direction.x)
    head = [end - direction * 7 + normal * 3.5, end, end - direction * 7 - normal * 3.5]
    page.draw_polyline(head, color=(0.2, 0.2, 0.2), fill=(0.2, 0.2, 0.2), closePath=True)


def box(page: pymupdf.Page, rect: pymupdf.Rect, text: str) -> None:
    page.draw_rect(rect, color=(0.2, 0.2, 0.2), fill=(0.93, 0.95, 1.0), width=1, radius=0.15)
    label(page, (rect.tl + rect.br) / 2, text, 9)


def draw_cache_aside(page: pymupdf.Page, area: pymupdf.Rect) -> None:
    w, h = 90, 34
    mid_y = area.y0 + area.height / 2
    app = pymupdf.Rect(area.x0, mid_y - h / 2, area.x0 + w, mid_y + h / 2)
    cache = pymupdf.Rect(area.x1 - w, area.y0 + 4, area.x1, area.y0 + 4 + h)
    db = pymupdf.Rect(area.x1 - w, area.y1 - 4 - h, area.x1, area.y1 - 4)
    box(page, app, "アプリケーション")
    box(page, cache, "キャッシュ")
    box(page, db, "データベース")
    arrow(page, app.tr + (0, 6), cache.bl + (0, -6))
    arrow(page, app.br + (0, -6), db.tl + (0, 6))
    arrow(page, db.tl + (w / 2, 0), cache.bl + (w / 2, 0))
    gap_x = (app.x1 + cache.x0) / 2
    label(page, pymupdf.Point(gap_x - 16, cache.y0 + 6), "①まずキャッシュを見る", 7.5)
    label(page, pymupdf.Point(gap_x - 16, db.y1 - 4), "②なければ読む", 7.5)
    label(page, pymupdf.Point(db.x0 + w / 2 - 34, mid_y), "③入れておく", 7.5)


def side_label(page: pymupdf.Page, start: pymupdf.Point, end: pymupdf.Point, text: str, side: int) -> None:
    """斜めの矢印の中点の左（side=-1）か右（side=1）に、矢印に重ならないようにラベルを置く。"""
    width = JAPANESE_FONT.text_length(text, fontsize=7.5)
    label(page, (start + end) / 2 + (side * (width / 2 + 8), 0), text, 7.5)


def draw_circuit_breaker(page: pymupdf.Page, area: pymupdf.Rect) -> None:
    w, h = 64, 30
    cy = area.y0 + 24
    closed = pymupdf.Rect(area.x0 + 6, cy - h / 2, area.x0 + 6 + w, cy + h / 2)
    opened = pymupdf.Rect(area.x1 - 6 - w, cy - h / 2, area.x1 - 6, cy + h / 2)
    cx = area.x0 + area.width / 2
    half = pymupdf.Rect(cx - w / 2, area.y1 - 6 - h, cx + w / 2, area.y1 - 6)
    box(page, closed, "閉")
    box(page, opened, "開")
    box(page, half, "半開")
    edges = [
        (pymupdf.Point(closed.x1 + 4, cy), pymupdf.Point(opened.x0 - 4, cy), None, 0),
        (pymupdf.Point(opened.x0 + 14, opened.y1 + 3), pymupdf.Point(half.x1 - 14, half.y0 - 3), "一定時間が経つ", -1),
        (pymupdf.Point(half.x1 + 3, half.y0 + 10), pymupdf.Point(opened.x0 + 40, opened.y1 + 3), "試行が失敗", 1),
        (pymupdf.Point(half.x0 + 14, half.y0 - 3), pymupdf.Point(closed.x1 - 14, closed.y1 + 3), "試行が成功", -1),
    ]
    for start_point, end_point, text, side in edges:
        arrow(page, start_point, end_point)
        if text:
            side_label(page, start_point, end_point, text, side)
    label(page, pymupdf.Point(cx, cy - 8), "失敗が閾値を超える", 7.5)


VECTOR_FIGURES = {"cache-aside": draw_cache_aside, "circuit-breaker": draw_circuit_breaker}


# --- 組版 -----------------------------------------------------------------------


def layout(meta: dict[str, str], chapters: list[Chapter], images: dict[str, bytes]) -> pymupdf.Document:
    archive = pymupdf.Archive()
    for name, data in images.items():
        archive.add(data, name)
    buffer = io.BytesIO()
    writer = pymupdf.DocumentWriter(buffer)

    title_html = (
        f'<h1 style="font-size:17pt;margin-top:140pt;text-align:center">{escape(meta["title"])}</h1>'
        f'<p style="text-align:center">{escape(meta["author"])}</p>'
    )
    for html in [title_html, *("".join(c.html) for c in chapters)]:
        story = pymupdf.Story(html=html, user_css=CSS, archive=archive)
        more = True
        while more:
            device = writer.begin_page(PAGE)
            more, _ = story.place(CONTENT)
            story.draw(device)
            writer.end_page()
    writer.close()
    return pymupdf.open("pdf", buffer.getvalue())


def find_page(doc: pymupdf.Document, text: str, start: int) -> int:
    for number in range(start, doc.page_count):
        if doc[number].search_for(text):
            return number
    raise ValueError(f"見つからない: {text}")


def decorate(doc: pymupdf.Document, chapters: list[Chapter], vectors: list[VectorFigure]) -> None:
    # しおり
    toc, page = [], 1
    for chapter in chapters:
        page = find_page(doc, chapter.title, page)
        toc.append([1, chapter.title, page + 1])
        for section in chapter.sections:
            page = find_page(doc, section, page)
            toc.append([2, section, page + 1])
    doc.set_toc(toc)

    # ベクター図はキャプションの上に空けた領域に描く
    page = 0
    for figure in vectors:
        page = find_page(doc, figure.caption[:12], page)
        caption = doc[page].search_for(figure.caption[:12])[0]
        area = pymupdf.Rect(CONTENT.x0 + 30, caption.y0 - FIGURE_HEIGHT, CONTENT.x1 - 30, caption.y0 - 8)
        VECTOR_FIGURES[figure.kind](doc[page], area)

    # ページ番号（表紙には付けない）
    for number in range(1, doc.page_count):
        text = str(number + 1)
        x = PAGE.width / 2 - pymupdf.get_text_length(text, fontname="helv", fontsize=8) / 2
        doc[number].insert_text((x, PAGE.height - MARGIN / 2), text, fontname="helv", fontsize=8)


def main() -> None:
    source = Path(sys.argv[1])
    meta, chapters, vectors, images = parse(source.read_text())
    doc = layout(meta, chapters, images)
    decorate(doc, chapters, vectors)
    doc.set_metadata({"title": meta["title"], "author": meta["author"]})
    output = source.with_suffix(".pdf")
    doc.save(output, garbage=3, deflate=True)
    print(f"{output}: {doc.page_count} ページ")


if __name__ == "__main__":
    main()
