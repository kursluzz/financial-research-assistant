from fin_assist.ingest.models import RawSection
from fin_assist.ingest.structure import classify_risks, locate_sections

from .blocks import Stream

RISK_1 = "The Company's operations depend significantly on global economic conditions."
RISK_2 = "The Company faces intense competition in every market where it sells products."
BODY = " ".join(["Plain body text that explains the risk in some detail."] * 4)


def test_sections_are_located_by_their_text_after_the_table_of_contents() -> None:
    stream = (
        Stream()
        .text("Item 1A. Risk Factors 5")  # table of contents entry
        .heading("Item 1A. Risk Factors")
        .text("The following summarizes factors that could affect the business.")
        .heading("Item 1B. Unresolved Staff Comments")
        .text("None.")
    )
    sections = [
        RawSection(
            "part_i_item_1a", "I", "1A", "Item 1A. Risk Factors\n\nThe following summarizes"
        ),
        RawSection("part_i_item_1b", "I", "1B", "Item 1B. Unresolved Staff Comments\n\nNone."),
    ]
    starts = locate_sections(stream.blocks, sections)
    assert starts == {"part_i_item_1a": 1, "part_i_item_1b": 3}


def test_a_section_that_cannot_be_found_is_left_out() -> None:
    stream = Stream().heading("Item 1. Business").text("We make things.")
    sections = [RawSection("part_i_item_7", "II", "7", "Item 7. Management's Discussion")]
    assert locate_sections(stream.blocks, sections) == {}


def apple_like() -> Stream:
    return (
        Stream()
        .text("Macroeconomic and Industry Risks", bold=True)
        .text(RISK_1, bold=True, italic=True)
        .text(BODY)
        .text(RISK_2, bold=True, italic=True)
        .text(BODY)
        .text("General Risks", bold=True)
        .text("The price of the Company's stock is subject to volatility.", bold=True, italic=True)
        .text(BODY)
    )


def test_risks_and_categories_in_an_apple_like_layout() -> None:
    items = classify_risks(apple_like().blocks)
    assert [(i.kind, i.text[:20]) for i in items] == [
        ("category", "Macroeconomic and In"),
        ("risk", RISK_1[:20]),
        ("risk", RISK_2[:20]),
        ("category", "General Risks"),
        ("risk", "The price of the Com"),
    ]
    assert items[1].category == "Macroeconomic and Industry Risks"
    assert items[4].category == "General Risks"


def test_bold_only_risk_headings_do_not_depend_on_italic() -> None:
    stream = (
        Stream()
        .text("Business Risks", bold=True, italic=True)
        .text(RISK_1, bold=True)
        .text(BODY)
        .text(RISK_2, bold=True)
        .text(BODY)
    )
    kinds = [i.kind for i in classify_risks(stream.blocks)]
    assert kinds == ["category", "risk", "risk"]


def test_risk_heading_without_final_period_is_still_a_risk() -> None:
    stream = Stream().text("Category Risks", bold=True)
    stream.text(
        "The Company may be unable to compete effectively in rapidly changing markets", bold=True
    )
    stream.text(BODY)
    assert [i.kind for i in classify_risks(stream.blocks)] == ["category", "risk"]


def test_ambiguous_emphasised_block_is_unclassified_with_reasons() -> None:
    stream = Stream().text("Overview", bold=True).text(BODY)
    (item,) = classify_risks(stream.blocks)
    assert item.kind == "unclassified"
    assert item.reasons


def test_body_text_is_never_a_candidate() -> None:
    stream = Stream().text(BODY).text(BODY)
    assert classify_risks(stream.blocks) == []


def test_emphasised_fragments_without_letters_are_ignored() -> None:
    stream = Stream().text("Category Risks", bold=True)
    stream.text(RISK_1, bold=True, italic=True).text(".", bold=True, italic=True).text(BODY)
    assert [i.kind for i in classify_risks(stream.blocks)] == ["category", "risk"]
