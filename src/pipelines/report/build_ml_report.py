"""Build a read-only interactive HTML summary of existing P0.3 evidence.

No model is trained and no dataset or active snapshot is changed.
"""
import argparse
import html
import json
from pathlib import Path


def _json_files(study_dir: Path) -> list[dict]:
    out = []
    for p in sorted(study_dir.glob("*.json")):
        try:
            out.append({"name": p.name, "value": json.loads(p.read_text())})
        except json.JSONDecodeError:
            continue
    return out


def build(study_dir: Path, out: Path) -> Path:
    files = _json_files(study_dir)
    cards = []
    for item in files:
        cards.append(
            "<section><h2>" + html.escape(item["name"]) + "</h2>"
            "<pre>" + html.escape(json.dumps(item["value"], indent=2, sort_keys=True)) + "</pre></section>"
        )
    page = """<!doctype html><html><head><meta charset="utf-8"><title>AgriIntel P0.3 ML Evidence</title>
<style>body{font-family:Arial,sans-serif;margin:24px;color:#17202a}section{border:1px solid #ddd;padding:12px;margin:12px 0}pre{overflow:auto;white-space:pre-wrap;background:#f7f7f7;padding:12px}.notice{background:#fff3cd;padding:12px;border:1px solid #e6b800}</style></head>
<body><h1>AgriIntel P0.3 ML Evidence</h1><div class="notice">Synthetic data only. This report is evidence for review, not an ML Readiness approval or a real-market validation.</div>
""" + "".join(cards) + "</body></html>"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--study-dir", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)
    p = build(args.study_dir, args.out)
    print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
