"""Opt-in C7 integration with the matching P0.4 checkout and environment."""

import os
import subprocess
import sys
from pathlib import Path

REVISION = "b52f355a45d7e866ffc53e2d24cad240ce20c535"


def connect(agent: Path, root: Path, runtime: Path):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=agent, text=True).strip()

    if git("rev-parse", "HEAD") != REVISION or git("status", "--porcelain"):
        raise ValueError("Expected a clean pinned P0.4 checkout")
    # Keep the $0 preview on the graph's deterministic, evidence-backed path.
    if os.environ.get("GEMINI_API_KEY"):
        raise ValueError("Unset Gemini credentials for the free preview")
    os.environ.update(
        AGRIINTEL_DATA_ROOT=str(root),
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
