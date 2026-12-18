"""Load the cached public documents (REAL PUBLIC data, source_kind=public).

Inputs: data/manifests/public_documents.csv (committed metadata) and the extracted text
under data/knowledge_base/public/ (git-ignored, rebuilt by pipelines/public_data).
"""
import csv
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "data" / "manifests" / "public_documents.csv"
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class Document:
    doc_id: str
    title: str
    publisher: str
    url: str
    category: str
    published_on: date | None  # None: the source states no date (8 of the 21 documents)
    text: str
    retrieved_on: date | None = None  # when this copy was fetched; the latest date its content can be known
    source_sha256: str | None = None  # checksum of the raw source file, the passage's source revision



def _parse_date(raw: str) -> date | None:
    """'2026-11-03 (page meta: ...)' -> date; 'not stated' or blank -> None. Never guesses."""
    m = _DATE.match(raw.strip())
    return date.fromisoformat(m.group(0)) if m else None


def load_documents(manifest: Path = MANIFEST, root: Path = ROOT) -> list[Document]:
    docs = []
    with open(manifest, newline="") as fh:
        for row in csv.DictReader(fh):
            if row["status"] != "ok":
                continue
            text_ref = next((p for p in row["notes"].split(";") if p.strip().startswith("text=")), None)
            if text_ref is None:
                raise ValueError(f"{row['source_id']}: no text= entry in manifest notes")
            path = root / text_ref.strip()[len("text="):]
            docs.append(Document(row["source_id"], row["title"], row["publisher"], row["url"],
                                 row["kind"], _parse_date(row["publication_date"]),
                                 path.read_text(encoding="utf-8"), date.fromisoformat(row["retrieved_utc"][:10]),
                                 row["sha256"] or None))
    return docs
