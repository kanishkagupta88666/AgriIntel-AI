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


_HEADING = re.compile(r"^(item\s+\d+[a-z]?\.?|part\s+[ivx]+\b)", re.I)
MIN_SECTION_WORDS = 60  # a shorter section is merged forward, so tables' row labels don't become tiny chunks


def is_heading(line: str) -> bool:
    """Short, unpunctuated line that is an SEC item/part, all capitals, or title case. A heuristic on cached text."""
    if not 8 <= len(line) < 90 or line[-1] in ".,;:%)" or any(c.isdigit() for c in line) and not _HEADING.match(line):
        return False
    words = [w for w in line.split() if len(w) > 3]
    return bool(_HEADING.match(line)) or (len(words) >= 1 and all(w[0].isupper() for w in words))


def section_chunks(doc: Document, size: int = CHUNK_WORDS, overlap: int = OVERLAP_WORDS) -> list[Chunk]:
    """Like chunk_document, but a window never crosses a heading, and each chunk starts with its section title."""
    lines = [ln.strip() for ln in doc.text.splitlines()]
    skip = _boilerplate([ln for ln in lines if ln])
    sections: list[tuple[str, list[tuple[str, int | None]]]] = [("", [])]
    page = None
    for ln in lines:
        m = _PAGE.match(ln)
        if m:
            page = int(m.group(1))
        elif ln and ln not in skip:
            if is_heading(ln) and len(sections[-1][1]) >= MIN_SECTION_WORDS:
                sections.append((ln, []))
            sections[-1][1].extend((w, page) for w in ln.split())
    chunks: list[Chunk] = []
    for title, words in sections:
        start = 0
        while start < len(words):
            window = words[start:start + size]
            text = " ".join(w for w, _ in window)
            if title and start:
                text = f"{title}: {text}"
            chunks.append(Chunk(f"{doc.doc_id}#{len(chunks):04d}", doc.doc_id, len(chunks), window[0][1], text,
                                hashlib.sha256(text.encode()).hexdigest()))
            if start + size >= len(words):
                break
            start += size - overlap
    return chunks
