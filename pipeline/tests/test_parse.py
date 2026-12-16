"""サンプル教材の PDF を組み立てて、解析の結果を確かめる。"""

import importlib.util
from pathlib import Path

import pymupdf
import pytest

from dopa_pipeline.parse import ScannedPdfError, _anchors_from_toc, _find_caption, _page_text, parse_pdf

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "samples/web-api-performance/book.md"


def _build_sample() -> bytes:
    spec = importlib.util.spec_from_file_location("build_sample_pdf", ROOT / "pipeline/scripts/build_sample_pdf.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    meta, chapters, vectors, images = module.parse(SAMPLE.read_text())
    doc = module.layout(meta, chapters, images)
    module.decorate(doc, chapters, vectors)
    doc.set_metadata({"title": meta["title"], "author": meta["author"]})
    return doc.tobytes()


@pytest.fixture(scope="module")
def result():
    return parse_pdf(_build_sample())


def test_metadata(result):
    assert result.author == "dopa_studyio サンプル教材"
    assert result.page_count == 12


def test_chunks_follow_bookmarks(result):
    paths = [c.toc_path for c in result.chunks]
    assert ["第2章 キャッシュ設計", "2.2 TTL を短くすれば安全、ではない"] in paths
    # 見出しだけの章の扉はチャンクにしない
    assert ["第2章 キャッシュ設計"] not in paths
    for chunk in result.chunks:
        assert 1 <= chunk.page_start <= chunk.page_end <= result.page_count
        # どのチャンクにもページの区切りの目印がある
        assert f"〔p.{chunk.page_start}〕" in chunk.text


def test_page_numbers_are_not_in_text(result):
    for chunk in result.chunks:
        for line in chunk.text.splitlines():
            assert not line.strip().isdigit()


def test_figures(result):
    kinds = sorted((f.page, f.kind) for f in result.figures)
    assert kinds == [(3, "raster"), (6, "vector"), (12, "vector")]
    captions = {f.page: f.caption_candidate for f in result.figures}
    # 折り返したキャプションも最後までつながる
    assert captions[6] == "図2-1 キャッシュアサイドの読み込みの流れ。キャッシュにないときだけデータベースを読む"
    assert captions[12] == "図4-1 サーキットブレーカーの状態遷移"


def test_vector_figure_is_a_pdf_with_labels_and_without_body_text(result):
    figure = next(f for f in result.figures if f.page == 6)
    assert figure.original_ext == "pdf"
    assert figure.preview is not None
    text = pymupdf.open("pdf", figure.original)[0].get_text()
    assert "まずキャッシュを見る" in text
    assert "データベース" in text
    # 図の直前の段落の最後の行は含めない
    assert "から返す" not in text


def test_scanned_pdf_is_rejected():
    doc = pymupdf.open()
    doc.new_page().draw_rect(pymupdf.Rect(50, 50, 300, 300), fill=(0.5, 0.5, 0.5))
    with pytest.raises(ScannedPdfError):
        parse_pdf(doc.tobytes())


def test_only_page_edges_are_checked_for_page_numbers():
    page = pymupdf.open().new_page()
    page.insert_text((72, 100), "HTTP status codes")
    page.insert_text((72, 120), "404")
    page.insert_text((72, 140), "means the resource was not found.")
    page.insert_text((290, page.rect.height - 30), "12")
    lines = [line.strip() for line in _page_text(page, 0, page.rect.height).splitlines()]
    assert "404" in lines
    assert "12" not in lines


def test_page_numbers_next_to_headers_and_footers_are_removed():
    page = pymupdf.open().new_page()
    page.insert_text((72, 30), "Chapter 3 Caching")
    page.insert_text((290, 45), "iv")
    page.insert_text((72, 100), "Body text.")
    page.insert_text((290, page.rect.height - 42), "46")
    page.insert_text((72, page.rect.height - 22), "(c) 2024 Publisher")
    lines = [line.strip() for line in _page_text(page, 0, page.rect.height).splitlines()]
    assert "Chapter 3 Caching" in lines
    assert "(c) 2024 Publisher" in lines
    assert "iv" not in lines
    assert "46" not in lines


def test_heading_position_follows_the_bookmark_destination():
    # 見出しより上の本文に同じ語があっても、しおりの行き先の位置にある見出しを使う
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "In summary, caching helps a lot.", fontsize=11)
    page.insert_text((72, 400), "Summary", fontsize=18)
    dest = {"kind": pymupdf.LINK_GOTO, "page": 0, "to": pymupdf.Point(72, 385)}
    doc.set_toc([[1, "Intro", 1], [1, "Summary", 1, dest]])
    anchors = _anchors_from_toc(pymupdf.open("pdf", doc.tobytes()))
    assert [a.path for a in anchors] == [["Intro"], ["Summary"]]
    assert anchors[1].y > 300


def test_caption_does_not_take_text_beside_it_or_inside_the_figure():
    doc = pymupdf.open()
    below = doc.new_page()
    below.insert_text((72, 370), "Figure 1 Request flow")
    below.insert_text((350, 384), "Sidebar note")  # 隣の段の次の行
    assert _find_caption(below, pymupdf.Rect(72, 200, 300, 350)) == "Figure 1 Request flow"

    above = doc.new_page()
    above.insert_text((72, 180), "Figure 2 Cache layers")
    above.insert_text((80, 196), "Client")
    assert _find_caption(above, pymupdf.Rect(72, 190, 300, 350)) == "Figure 2 Cache layers"
