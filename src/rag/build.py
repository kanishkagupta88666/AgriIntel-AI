"""Build the real index: python -m rag.build  (reuses an identical existing index)."""
import json
import resource
import time

from rag.corpus import load_documents
from rag.index import BgeEmbedder, build_index, index_root, publish_current


def main() -> None:
    t0 = time.perf_counter()
    docs = load_documents()
    path = build_index(docs, BgeEmbedder())
    publish_current(path)
    meta = json.loads((path / "meta.json").read_text())
    size = sum(f.stat().st_size for f in path.iterdir())
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6  # bytes on macOS
    print(json.dumps({**meta, "path": str(path), "bytes": size, "seconds": round(time.perf_counter() - t0, 1),
                      "peak_rss_mb": round(peak, 0), "index_root": str(index_root())}, indent=2))


if __name__ == "__main__":
    main()
