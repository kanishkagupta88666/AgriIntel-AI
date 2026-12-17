"""Opt-in C7 integration with the matching P0.4 checkout and environment."""

import json
import os
from frontend.preview import digest
import subprocess
import sys
from pathlib import Path

REVISION = "b52f355a45d7e866ffc53e2d24cad240ce20c535"


CHECKPOINT = "687c4f501d0db9417c4935c1e3effd676501f8fb"
INDEX = "idx_43f1ae99b483"
INDEX_HASHES = {
    "chunks.parquet": "5bcf22901d6fa097eeb974cfd85a6f7c3f1dcacdb932c10798793a5784ecacd0",
    "embeddings.npy": "d2742f1b55ca51df78da23d6d9c163a5e6467fb6a93f950abd4087ae4a0f9663",
    "meta.json": "c6ae30759bb8c528c4fb35b683df10da3916808032da15ae334a0b347ed3b066",
}


def connect(agent: Path, root: Path, runtime: Path):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=agent, text=True).strip()

    if git("rev-parse", "HEAD") not in (REVISION, CHECKPOINT) or git("status", "--porcelain"):
        raise ValueError("Expected a clean pinned P0.4 checkout")
    if json.loads((root / "index/current.json").read_text())["index_id"] != INDEX or any(
        digest(root / "index" / INDEX / name) != sha for name, sha in INDEX_HASHES.items()
    ):
        raise ValueError("Use the verified offline section index")
    # Keep the $0 preview on the graph's deterministic, evidence-backed path.
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        raise ValueError("Unset Gemini credentials for the free preview")
    os.environ.update(
        AGRIINTEL_DATA_ROOT=str(root),
        AGRIINTEL_INDEX_ID=INDEX,
        AGRIINTEL_TRACE_DIR=str(root / "ops/traces"),
        AGRIINTEL_RUNTIME=str(runtime),
        PYTHON_DOTENV_DISABLED="1",
        HF_HUB_OFFLINE="1",
    )
    # Use the existing Product contracts. The pinned trees share identical schemas.
    sys.path.append(str(agent))
    from agents import workflow

    if Path(workflow.__file__).resolve() != agent / "agents/workflow.py":
        raise RuntimeError("Conflicting agent installation")
    return workflow.investigate
