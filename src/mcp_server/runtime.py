"""Select the independently reviewed v2 analytical runtime for the MCP server process.

With AGRIINTEL_RUNTIME set to a checkout of the reviewed commit, `contracts`, `services`, `models`, `database`
and `pipelines` are imported from it, and AGRIINTEL_DATA_ROOT must be an isolated copy of the sealed package
(see mcp_server.v2_root). Unset, the server uses this repository's own services (tests and v1a.2).
"""
import os
import sys
from pathlib import Path


def activate() -> Path | None:
    value = os.environ.get("AGRIINTEL_RUNTIME")
    if not value:
        return None
    repo, root = Path(value).resolve(), Path(os.environ["AGRIINTEL_DATA_ROOT"]).resolve()
    from frontend.preview import validate  # the product's identity check: commit, clean tree, digests, pointer

    validate(root, repo)
    loaded = [m for m in ("contracts", "services", "models", "database") if m in sys.modules]
    if loaded:
        raise RuntimeError(f"already imported from the wrong checkout: {loaded}")
    sys.path.insert(0, str(repo))
    return repo
