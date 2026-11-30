"""Chunking: no blank chunks, size limit respected, all text kept."""
import pytest

from utils.text_splitter import split_text

CASES = {
    "leading newlines": "\n\n" + "x" * 2500,
    "whitespace run": " " * 3000 + "end",
    "many newlines": "a" * 900 + "\n" * 6 + "b" * 900,
    "long word then text": "y" * 1500 + "\n\nshort",
    "normal prose": ("Rent is due on the 5th. " * 120),
}


@pytest.mark.parametrize("text", CASES.values(), ids=CASES.keys())
def test_no_blank_chunks_and_size_limit(text):
    chunks = split_text(text, chunk_size=1000, chunk_overlap=200)
    assert chunks and all(c.strip() for c in chunks)
    assert max(len(c) for c in chunks) <= 1000


def test_every_word_survives():
    text = " ".join(f"word{i}" for i in range(600))
    joined = " ".join(split_text(text, 1000, 200))
    assert all(f"word{i}" in joined for i in range(600))


def test_empty_input():
    assert split_text("") == [] and split_text("   \n\n ") == []
