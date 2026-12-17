"""Verify the Git-exported code in the read-only integrated container."""

import json
from pathlib import Path

from frontend.preview import digest


def verify(repo: Path, revision: str):
    manifest = json.loads((Path("/opt") / (repo.name + ".json")).read_text())
    actual = {
        str(p.relative_to(repo)): digest(p)
        for p in repo.rglob("*")
        if p.is_file() and not p.is_symlink()
    }
    if (
        repo.parent != Path("/opt")
        or manifest["revision"] != revision
        or not actual
        or actual != manifest["files"]
    ):
        raise ValueError("Pinned source inventory mismatch")


def warm(cutoff):
    """Load the offline query model at startup, outside a caller's investigation deadline."""
    import asyncio
    from frontend.agent_runtime import INDEX
    from mcp_server.client import get_service

    async def probe(connection):
        async with asyncio.timeout(240):
            client = await connection.ensure()
            if len(await connection.list_tools()) != 15:
                raise ValueError("Unexpected MCP inventory")
            print("Connected to 15 MCP tools. Checking offline retrieval.", flush=True)
            result = await client.call_tool(
                "search_knowledge",
                {
                    "query": "agricultural equipment",
                    "knowledge_as_of": cutoff.isoformat(),
                    "k": 1,
                },
            )
            if (
                result.structured_content["index_id"] != INDEX
                or not result.structured_content["passages"]
            ):
                raise ValueError("Retrieval readiness failed")

    get_service().run(probe, timeout=250)
