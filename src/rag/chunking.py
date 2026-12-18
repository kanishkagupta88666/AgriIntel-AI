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
    page_end: int | None = None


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
                            hashlib.sha256(text.encode()).hexdigest(), window[-1][1]))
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


def _numeric(line: str) -> bool:
    """A table-like line: at least half of its tokens are figures."""
    parts = line.split()
    return bool(parts) and sum(any(c.isdigit() for c in p) for p in parts) * 2 >= len(parts)


def section_chunks(doc: Document, size: int = CHUNK_WORDS, overlap: int = OVERLAP_WORDS, *,
                   page_aware: bool = False, table_aware: bool = False) -> list[Chunk]:
    """Like chunk_document, but a window never crosses a heading, and each chunk starts with its section title."""
    lines = [ln.strip() for ln in doc.text.splitlines()]
    skip = _boilerplate([ln for ln in lines if ln])
    sections: list[tuple[str, list[tuple[str, int | None]]]] = [("", [])]
    page, previous_numeric = None, False
    for ln in lines:
        m = _PAGE.match(ln)
        if m:
            page = int(m.group(1))
            if page_aware and sections[-1][1]:
                sections.append((sections[-1][0], []))
        elif ln and ln not in skip:
            numeric = table_aware and _numeric(ln)
            if (is_heading(ln) or numeric and not previous_numeric) and len(sections[-1][1]) >= MIN_SECTION_WORDS:
                sections.append((ln if is_heading(ln) else sections[-1][0], []))
            previous_numeric = numeric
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
                                hashlib.sha256(text.encode()).hexdigest(), window[-1][1]))
            if start + size >= len(words):
                break
            start += size - overlap
    return chunks


def split_to_tokens(chunks: list[Chunk], tokenizer, cap: int, overlap: int = 32) -> list[Chunk]:
    """Split any chunk that would exceed `cap` model tokens, special tokens included, so nothing is silently cut off
    at embedding time. Splits are on tokenizer offsets (an unbroken XBRL blob has no spaces to split on) and move
    back to the previous space when one is near. A split keeps its parent's page span: it is not narrowed."""
    room = cap - tokenizer.num_special_tokens_to_add()
    if not 0 <= overlap < room // 2:
        raise ValueError("overlap must be less than half the cap")

    def count(text: str) -> int:
        return len(tokenizer(text, add_special_tokens=False, verbose=False)["input_ids"])

    out: list[Chunk] = []
    seqs: dict[str, int] = {}
    for c in chunks:
        if count(c.text) <= room:
            pieces = [c.text]
        else:
            spans = tokenizer(c.text, add_special_tokens=False, return_offsets_mapping=True,
                              verbose=False)["offset_mapping"]
            pieces, start = [], 0
            while start < len(spans):
                end = min(start + room, len(spans))
                if end < len(spans):  # prefer a word boundary within the last quarter of the window
                    end = next((i for i in range(end, end - room // 4, -1) if spans[i][0] > spans[i - 1][1]), end)
                piece = c.text[spans[start][0]:spans[end - 1][1]].strip()
                while count(piece) > room:  # a cut inside a word can tokenize longer than its share
                    end -= 1
                    piece = c.text[spans[start][0]:spans[end - 1][1]].strip()
                pieces.append(piece)
                if end == len(spans):
                    break
                start = max(end - overlap, start + 1)
        for text in pieces:
            seq = seqs.get(c.doc_id, 0)
            seqs[c.doc_id] = seq + 1
            out.append(Chunk(f"{c.doc_id}#{seq:04d}", c.doc_id, seq, c.page, text,
                             hashlib.sha256(text.encode()).hexdigest(), c.page_end))
    return out
