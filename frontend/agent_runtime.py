"""Opt-in C7 integration with the matching P0.4 checkout and environment."""

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

from frontend.preview import digest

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

    if agent == Path("/opt/agent") and Path(__file__).resolve().is_relative_to("/opt/product"):
        from frontend.sealed import verify
        verify(agent, CHECKPOINT)
    elif git("rev-parse", "HEAD") not in (REVISION, CHECKPOINT) or git(
        "status", "--porcelain"
    ):
        raise ValueError("Expected a clean pinned P0.4 checkout")
    if json.loads((root / "index/current.json").read_text())[
        "index_id"
    ] != INDEX or any(
        digest(root / "index" / INDEX / name) != sha
        for name, sha in INDEX_HASHES.items()
    ):
        raise ValueError("Use the verified offline section index")
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        raise ValueError("Unset inherited API credentials")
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
    if os.getenv("AGRIINTEL_ENABLE_GEMINI") == "1":
        from agents.llm import DEFAULT_MODEL
        from agents.models import CONTEXT, QUERY, RECOMMEND, model_for

        names = {model_for(name) for name in (QUERY, CONTEXT, RECOMMEND)}
        names.add(os.getenv("GEMINI_MODEL", DEFAULT_MODEL))
        print(enable_free_provider(names), flush=True)
    return workflow.investigate


def enable_free_provider(names):
    """Model metadata cannot establish account billing. Require separate owner confirmation."""
    fallback = "Gemini unavailable. Using deterministic generation."
    if os.getenv("AGRIINTEL_FREE_PROJECT_CONFIRMED") != "1":
        return "Free-only project not confirmed. Using deterministic generation."
    if names != {"gemini-3.1-flash-lite"}:
        return "Model not verified for free use. Using deterministic generation."
    if any(
        os.getenv(name)
        for name in (
            "GOOGLE_GENAI_USE_VERTEXAI",
            "GOOGLE_GEMINI_BASE_URL",
            "GOOGLE_API_KEY",
            "GEMINI_API_KEY",
        )
    ):
        return fallback
    try:
        path = Path.home() / ".config/agriintel/gemini-api-key"
        with os.fdopen(
            os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
        ) as stream:
            info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_mode & 0o077
            ):
                return "Credential must be owner-only. Using deterministic generation."
            secret = stream.read(512).strip().decode("ascii")
        if (
            not secret
            or len(secret) >= 512
            or not secret.isprintable()
            or " " in secret
        ):
            return fallback
        from google import genai

        with genai.Client(api_key=secret, http_options={"timeout": 5000}) as client:
            metadata = client.models.get(model=next(iter(names)))
            if "generateContent" not in (metadata.supported_actions or []):
                return fallback
        os.environ["GEMINI_API_KEY"] = secret
        return "Gemini model available. Existing workflow budgets apply."
    except Exception:  # noqa: BLE001 - provider exceptions may include sensitive headers
        return fallback
