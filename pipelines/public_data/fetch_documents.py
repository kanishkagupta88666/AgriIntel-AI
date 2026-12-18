"""Fetch public RAG source documents listed in document_sources.json and extract plain text.

Usage: .venv/bin/python -m pipelines.public_data.fetch_documents
Outputs: data/bronze/public/documents/<doc_id>.<ext> (raw, git-ignored)
         data/knowledge_base/public/<doc_id>.txt (extracted text, git-ignored)
         data/manifests/public_documents.csv (committed metadata)
Documents are untrusted content; text is stored, never executed or followed.
A document is status=ok only if extraction yields >= MIN_CHARS characters.
"""
import csv
import json
import re
import time
from html.parser import HTMLParser
from pathlib import Path

from pypdf import PdfReader

from .common import BRONZE, MANIFEST_DIR, ROOT, fetch, rel, utc_now, write_manifest

KB = ROOT / "data" / "knowledge_base" / "public"
MIN_CHARS = 1500
SKIP_TAGS = {"script", "style", "noscript", "svg", "head", "nav", "footer", "form"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip, self.meta = [], 0, {}

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip += 1
        if tag == "meta":
            a = dict(attrs)
            key = a.get("property") or a.get("name")
            if key and a.get("content"):
                self.meta[key.lower()] = a["content"]
        if tag in ("p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "table"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_text(raw: bytes) -> tuple[str, dict]:
    p = _Text()
    p.feed(raw.decode("utf-8", errors="replace"))
    text = re.sub(r"[ \t\xa0]+", " ", "".join(p.parts))
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return text, p.meta


def pdf_text(path: Path) -> str:
    return "\n\n".join(f"[page {i}]\n{pg.extract_text() or ''}"
                       for i, pg in enumerate(PdfReader(str(path)).pages, 1))


def published_from_meta(meta: dict) -> str:
    for k in ("article:published_time", "article:modified_time", "date", "dc.date"):
        if meta.get(k):
            return meta[k][:10] + (" (page meta: %s)" % k)
    return ""


def main(only: list[str] | None = None):
    """Fetch every source, or only the listed doc_ids, merging into the existing manifest (other rows kept)."""
    sources = json.loads((Path(__file__).parent / "document_sources.json").read_text())
    if only:
        unknown = set(only) - {s["doc_id"] for s in sources}
        if unknown:
            raise SystemExit(f"unknown doc_id(s): {sorted(unknown)}")
        sources = [s for s in sources if s["doc_id"] in only]
    KB.mkdir(parents=True, exist_ok=True)
    rows = []
    for s in sources:
        ext = "pdf" if s["url"].lower().endswith(".pdf") else "html"
        raw_path = BRONZE / "documents" / f"{s['doc_id']}.{ext}"
        row = dict(source_id=s["doc_id"], kind=s["category"], title=s["title"], publisher=s["publisher"],
                   url=s["url"], publication_date=s["publication_date"], retrieved_utc=utc_now(),
                   geography=s["geography"], license_notes=s["license_notes"], commit_raw="no",
                   local_path=rel(raw_path), unit="characters",
                   coverage_start=s.get("coverage_start", ""), coverage_end=s.get("coverage_end", ""))
        try:
            row["bytes"], row["sha256"] = fetch(s["url"], raw_path, timeout=120)
            if ext == "pdf":
                text, meta = pdf_text(raw_path), {}
            else:
                text, meta = html_text(raw_path.read_bytes())
            if not row["publication_date"]:
                row["publication_date"] = published_from_meta(meta) or "not stated"
            txt_path = KB / f"{s['doc_id']}.txt"
            txt_path.write_text(text)
            row["record_count"] = len(text)
            row["notes"] = f"text={rel(txt_path)}"
            row["status"] = "ok" if len(text) >= MIN_CHARS else "failed_low_text"
        except Exception as e:
            row.update(status="failed", record_count=0, notes=f"{type(e).__name__}: {e}"[:300])
        rows.append(row)
        print(f"{s['doc_id']:32s} {row['status']:16s} {row.get('record_count', 0):>8} chars  "
              f"pub={row['publication_date']}")
        time.sleep(0.5)  # polite rate limit (SEC asks <= 10 req/s)
    print("ok:", sum(r["status"] == "ok" for r in rows), "of", len(rows))
    if only:
        path = MANIFEST_DIR / "public_documents.csv"
        with open(path, newline="") as fh:
            kept = [r for r in csv.DictReader(fh) if r["source_id"] not in only]
        rows = kept + rows
    print("manifest:", rel(write_manifest("public_documents.csv", rows)), f"({len(rows)} rows)")


if __name__ == "__main__":
    import sys
    main(sys.argv[1:] or None)
