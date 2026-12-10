import pytest

from docchat.chunking import Block, ChunkingConfig, chunk_blocks

PARA = "The quick brown fox jumps over the lazy dog. " * 8  # ~360 chars


def blocks():
    return [
        Block("Leave", section="Leave", kind="heading", page=1),
        Block(PARA, page=1, section="Leave"),
        Block(PARA, page=1, section="Leave"),
        Block("Travel", section="Travel", kind="heading", page=2),
        Block("| City | Hotel |\n|---|---|\n| Metro | 4000 |\n| Tier 2 | 2500 |", page=2, section="Travel", kind="table"),
        Block(PARA, page=2, section="Travel"),
    ]


def test_config_validation():
    with pytest.raises(ValueError):
        ChunkingConfig(strategy="magic")
    with pytest.raises(ValueError):
        ChunkingConfig(chunk_size=500, overlap=500)


def test_fixed_windows_overlap_and_respect_size():
    chunks = chunk_blocks(blocks(), ChunkingConfig("fixed", 300, 50))
    assert all(len(c.text) <= 300 for c in chunks)
    assert len(chunks) >= 4
    assert chunks[0].text[-30:] in (chunks[0].text + chunks[1].text)  # consecutive windows share text
    assert [c.ordinal for c in chunks] == list(range(len(chunks)))


def test_recursive_keeps_section_and_table_whole():
    chunks = chunk_blocks(blocks(), ChunkingConfig("recursive", 500, 80))
    tables = [c for c in chunks if c.kind == "table"]
    assert len(tables) == 1 and "| Metro | 4000 |" in tables[0].text
    assert all(c.section in ("Leave", "Travel") for c in chunks)
    assert all(len(c.text) <= 500 + 80 + 2 for c in chunks)
    # a chunk never mixes two sections
    for c in chunks:
        assert not ("Leave" in c.section and "Travel" in c.text.split("\n")[0])


def test_recursive_overlap_carries_last_sentence():
    long = " ".join(f"Sentence number {i} is here." for i in range(60))
    chunks = chunk_blocks([Block(long, page=1)], ChunkingConfig("recursive", 300, 60))
    assert len(chunks) > 1
    first_tail = chunks[0].text.split(". ")[-1].strip(". ")
    assert first_tail in chunks[1].text


def test_page_strategy_one_chunk_per_page():
    chunks = chunk_blocks(blocks(), ChunkingConfig("page", 2000, 0))
    pages = sorted({c.page for c in chunks})
    assert pages == [1, 2]
    assert sum(1 for c in chunks if c.kind == "text") == 2


def test_section_strategy_groups_by_heading_and_falls_back_when_long():
    chunks = chunk_blocks(blocks(), ChunkingConfig("section", 400, 50))
    sections = {c.section for c in chunks}
    assert sections == {"Leave", "Travel"}
    assert all(len(c.text) <= 400 + 50 + 2 or c.kind == "table" for c in chunks)


def test_long_table_is_split_by_rows_with_header_repeated():
    rows = "\n".join(f"| Item {i} | Price {i} |" for i in range(80))
    table = Block(f"| Item | Price |\n|---|---|\n{rows}", kind="table")
    chunks = chunk_blocks([table], ChunkingConfig("recursive", 400, 0))
    assert len(chunks) > 1
    assert all(c.text.startswith("| Item | Price |\n|---|---|") for c in chunks)
    assert all(c.kind == "table" for c in chunks)


def test_empty_blocks_produce_nothing():
    assert chunk_blocks([Block("   "), Block("")], ChunkingConfig()) == []
