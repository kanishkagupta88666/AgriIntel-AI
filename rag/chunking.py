"""Split documents into overlapping word-window chunks (docs/rag/RAG_DESIGN.md, step 2).

Window sizes are in words, a proxy for tokens: 250 words is about 350 BGE tokens, under
the model's 512 limit. Chunk ID = "<doc_id>#<seq>".
"""
import hashlib
import re
from collections import Counter
from dataclasses import dataclass

from rag.corpus import Document

CHUNK_WORDS = 250
OVERLAP_WORDS = 40
_PAGE = re.compile(r"^\[page (\d+)\]$")


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    seq: int
    page: int | None
    text: str
    sha256: str


def _boilerplate(lines: list[str]) -> set[str]:
    """Short lines repeated 3+ times in one document: navigation and footer debris."""
    counts = Counter(line for line in lines if len(line) < 40)
    return {line for line, n in counts.items() if n >= 3}


def chunk_document(doc: Document, size: int = CHUNK_WORDS, overlap: int = OVERLAP_WORDS) -> list[Chunk]:
    if overlap >= size:
        raise ValueError("overlap must be smaller than the chunk size")
    lines = [ln.strip() for ln in doc.text.splitlines()]
    skip = _boilerplate([ln for ln in lines if ln])
    words: list[tuple[str, int | None]] = []  # (word, page)
    page = None
    for ln in lines:
        m = _PAGE.match(ln)
        if m:
            page = int(m.group(1))
        elif ln and ln not in skip:
            words.extend((w, page) for w in ln.split())
    chunks, start, step = [], 0, size - overlap
    while start < len(words):
        window = words[start:start + size]
        text = " ".join(w for w, _ in window)
        seq = len(chunks)
        chunks.append(Chunk(f"{doc.doc_id}#{seq:04d}", doc.doc_id, seq, window[0][1], text,
                            hashlib.sha256(text.encode()).hexdigest()))
        if start + size >= len(words):
            break
        start += step
    return chunks
