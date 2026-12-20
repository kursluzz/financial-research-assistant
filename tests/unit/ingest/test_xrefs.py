from fin_assist.ingest.xrefs import NoteHeading, find_note_heading, find_references

SECTIONS = {
    "part_i_item_1a": ("I", "1A"),
    "part_ii_item_7": ("II", "7"),
    "part_ii_item_8": ("II", "8"),
}
NOTES = {8: NoteHeading("b00500", "part_ii_item_8")}


def test_note_reference_resolves_to_its_heading() -> None:
    (ref,) = find_references('refer to Note 8, "Income Taxes" of the Notes', SECTIONS, NOTES)
    assert (ref.kind, ref.target, ref.block_id, ref.section_id) == (
        "note",
        "Note 8",
        "b00500",
        "part_ii_item_8",
    )


def test_part_and_item_reference_resolves_to_the_section() -> None:
    text = "should be read in conjunction with Part II, Item 7, “Management’s Discussion”"
    (ref,) = find_references(text, SECTIONS, NOTES)
    assert (ref.kind, ref.target, ref.section_id) == ("item", "part_ii_item_7", "part_ii_item_7")


def test_item_without_part_resolves_when_the_number_is_unique() -> None:
    (ref,) = find_references("described in Item 1A of this Form 10-K", SECTIONS, NOTES)
    assert ref.section_id == "part_i_item_1a"


def test_unknown_targets_stay_unresolved() -> None:
    refs = find_references("see Note 21 and Part IV, Item 15", SECTIONS, NOTES)
    assert [(r.target, r.section_id) for r in refs] == [
        ("Note 21", None),
        ("part_iv_item_15", None),
    ]


def test_a_part_and_item_reference_is_not_counted_twice() -> None:
    assert len(find_references("Part I, Item 1A", SECTIONS, NOTES)) == 1


def test_note_headings() -> None:
    assert find_note_heading("Note 8 – Income Taxes") == 8
    assert find_note_heading("Note 12 — Segment Information and Geographic Data") == 12
    assert find_note_heading("Note 8, “Income Taxes”, explains the tax rate.") is None
