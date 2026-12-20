from fin_assist.ingest.models import PageSpan
from fin_assist.ingest.pages import assign_pages, insert_page_markers

from .blocks import Stream

FOOTER = "Acme Corp. | 2026 Form 10-K | {}"


def numbered(stream: Stream, first: int, count: int) -> Stream:
    for n in range(first, first + count):
        stream.page(f"Body text of page {n}.", footer=FOOTER.format(n))
    return stream


def test_markers_go_before_every_page_break_and_at_the_end() -> None:
    html = '<body><div>a</div><hr style="page-break-after:always"/><div>b</div></body>'
    marked = insert_page_markers(html)
    assert marked.count("@@PAGEEND") == 2
    assert marked.index("@@PAGEEND 1@@") < marked.index("<hr")
    assert marked.index("@@PAGEEND 2@@") < marked.index("</body>")
    assert "<hr" in marked  # the page break itself is kept


def test_marker_insertion_leaves_the_input_unchanged() -> None:
    html = '<body><div>a</div><hr style="page-break-after:always"/></body>'
    original = str(html)
    insert_page_markers(html)
    assert html == original


def test_printed_numbers_follow_the_footer_and_cover_pages_stay_unknown() -> None:
    stream = Stream().page("Cover page").page("Table of contents", "Risk Factors 5")
    layout = assign_pages(numbered(stream, 1, 4).blocks)
    pages = [layout.page_of(b.walk_index) for b in stream.blocks if b.kind == "text"]
    # cover and table of contents have no footer; "Risk Factors 5" is not the footer template
    assert pages[:3] == [None, None, None]
    assert pages[3:5] == [1, 1]  # body text and the footer of the first numbered page
    assert layout.page_of(stream.blocks[-2].walk_index) == 4
    assert not layout.diagnostics


def test_footers_are_recognised_as_footers() -> None:
    stream = numbered(Stream(), 1, 3)
    layout = assign_pages(stream.blocks)
    footers = [b.text for b in stream.blocks if b.walk_index in layout.footer_indexes]
    assert footers == [FOOTER.format(n) for n in (1, 2, 3)]


def test_last_page_without_page_break_is_closed_by_the_final_marker() -> None:
    stream = numbered(Stream(), 1, 3)
    stream.text("Signatures").text(FOOTER.format(4)).page_end()  # the marker added at </body>
    layout = assign_pages(stream.blocks)
    assert layout.page_of(stream.blocks[-3].walk_index) == 4


def test_number_out_of_sequence_becomes_unknown_with_a_diagnostic() -> None:
    stream = numbered(Stream(), 1, 3)
    stream.page("Body", footer=FOOTER.format(17))  # should be 4
    numbered(stream, 5, 2)
    layout = assign_pages(stream.blocks)
    body_17 = next(b for b in stream.blocks if b.text == "Body")
    assert layout.page_of(body_17.walk_index) is None
    assert any("17" in d for d in layout.diagnostics)
    assert layout.page_of(stream.blocks[-2].walk_index) == 6


def test_without_a_repeated_footer_every_page_is_unknown() -> None:
    stream = Stream().page("One", footer="1").page("Two")
    layout = assign_pages(stream.blocks)
    assert all(layout.page_of(b.walk_index) is None for b in stream.blocks)
    assert layout.diagnostics


def test_repeated_last_line_with_a_constant_number_is_not_a_footer() -> None:
    stream = Stream()
    for n in range(1, 6):
        stream.page(f"Exhibit {n}", "Item 15")
    layout = assign_pages(stream.blocks)
    assert all(layout.page_of(b.walk_index) is None for b in stream.blocks)
    assert not layout.footer_indexes


def test_page_span_ignores_unknown_pages() -> None:
    assert PageSpan.of([None, 4, 5, None]) == PageSpan(4, 5)
    assert PageSpan.of([None]) == PageSpan(None, None)
