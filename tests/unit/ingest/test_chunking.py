from fin_assist.ingest.chunking import MAX_WORDS, ChunkInput, build_chunks
from fin_assist.ingest.models import Block, BlockKind, Cell, Column, PageSpan, Row, Table


def block(n: int, text: str, page: int | None = 1, kind: BlockKind = "text") -> Block:
    return Block(
        f"b{n:05d}",
        kind,
        text,
        "part_i_item_1a",
        False,
        False,
        "body",
        PageSpan(page, page),
        n,
        "sha",
    )


PATH = ("Part I", "Item 1A. Risk Factors", "Business Risks", "Risk one.")
OTHER = ("Part I", "Item 1A. Risk Factors", "Business Risks", "Risk two.")


def words(count: int, word: str = "word") -> str:
    return " ".join([word] * count)


def test_blocks_under_one_path_form_one_chunk_with_the_path_in_embed_text() -> None:
    chunks = build_chunks(
        [ChunkInput(block(1, "First."), PATH, 0), ChunkInput(block(2, "Second."), PATH, 0)]
    )
    (chunk,) = chunks
    assert chunk.text == "First.\n\nSecond."
    assert chunk.embed_text.startswith(
        "Part I > Item 1A. Risk Factors > Business Risks > Risk one."
    )
    assert chunk.block_ids == ("b00001", "b00002")
    assert chunk.risk_index == 0


def test_a_new_path_starts_a_new_chunk() -> None:
    chunks = build_chunks(
        [ChunkInput(block(1, "One."), PATH, 0), ChunkInput(block(2, "Two."), OTHER, 1)]
    )
    assert [c.section_path[-1] for c in chunks] == ["Risk one.", "Risk two."]
    assert [c.risk_index for c in chunks] == [0, 1]


def test_size_limit_splits_between_blocks() -> None:
    inputs = [ChunkInput(block(n, words(150)), PATH, 0) for n in range(4)]
    chunks = build_chunks(inputs)
    assert len(chunks) == 2
    assert all(len(c.text.split()) <= MAX_WORDS for c in chunks)


def test_an_oversized_block_is_split_at_sentences() -> None:
    sentence = words(40) + "."
    chunks = build_chunks([ChunkInput(block(1, " ".join([sentence] * 30)), PATH, 0)])
    assert len(chunks) > 1
    assert all(len(c.text.split()) <= MAX_WORDS for c in chunks)
    assert " ".join(c.text for c in chunks).count(".") == 30


def test_pages_span_the_blocks_of_a_chunk() -> None:
    chunks = build_chunks(
        [ChunkInput(block(1, "a", page=4), PATH, 0), ChunkInput(block(2, "b", page=5), PATH, 0)]
    )
    assert chunks[0].pages == PageSpan(4, 5)


def test_a_table_is_one_chunk_however_large() -> None:
    rows = tuple(
        Row(f"Row {n}", (Cell("c1", "1", None, None, None, None, ()),)) for n in range(400)
    )
    table = Table(
        "t1",
        "Big table",
        "part_ii_item_8",
        PageSpan(30, 31),
        (),
        (Column("c1", ("2026",)),),
        rows,
        "b00009",
    )
    inputs = [
        ChunkInput(block(8, "Before."), PATH, 0),
        ChunkInput(block(9, "", kind="table"), PATH, 0, table),
    ]
    chunks = build_chunks(inputs)
    assert [c.kind for c in chunks] == ["text", "table"]
    assert chunks[1].table_id == "t1"
    assert len(chunks[1].text.split()) > MAX_WORDS
    assert chunks[1].pages == PageSpan(30, 31)
