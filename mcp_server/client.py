"""Protocol client: agents call tools only through this, never by importing the server's code."""
import os
import sys
import time
from pathlib import Path
from typing import Any

from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport

from contracts.models import RetrievedPassage, TraceEvent

SERVER = Path(__file__).with_name("server.py")
ROOT = SERVER.parents[1]
_PASS_THROUGH = ("PATH", "HOME", "AGRIINTEL_DATA_ROOT", "AGRIINTEL_INDEX_ID")  # no API keys reach the server


def _server_env() -> dict[str, str]:
    env = {k: os.environ[k] for k in _PASS_THROUGH if k in os.environ}
    env.update(HF_HUB_OFFLINE="1", PYTHONPATH=str(ROOT), PYTHONUNBUFFERED="1")
    return env


def _sanitize(args: dict[str, Any]) -> dict[str, Any]:
    return {k: (v[:200] if isinstance(v, str) else v) for k, v in args.items()}


class ToolSession:
    """One server process for the life of the context manager. Every call is recorded in `trace`."""

    def __init__(self):
        # -m would be cleaner, but the transport runs a script; PYTHONPATH makes project imports work.
        self._client = Client(PythonStdioTransport(str(SERVER), python_cmd=sys.executable, env=_server_env(),
                                                   cwd=str(ROOT)))
        self.trace: list[TraceEvent] = []
        self.startup_ms = 0.0

    async def __aenter__(self):
        t = time.perf_counter()
        await self._client.__aenter__()
        self.startup_ms = (time.perf_counter() - t) * 1000
        return self

    async def __aexit__(self, *exc):
        return await self._client.__aexit__(*exc)

    async def list_tools(self) -> list[str]:
        return sorted(t.name for t in await self._client.list_tools())

    async def call(self, tool: str, **arguments) -> dict:
        t = time.perf_counter()
        error = None
        try:
            result = await self._client.call_tool(tool, arguments)
            return result.structured_content or {}
        except Exception as e:  # recorded, then re-raised: a failed tool never becomes an empty success
            error = f"{type(e).__name__}: {str(e)[:200]}"
            raise
        finally:
            self.trace.append(TraceEvent(tool=tool, arguments=_sanitize(arguments),
                                         duration_ms=round((time.perf_counter() - t) * 1000, 1), error=error))

    async def search_knowledge(self, query: str, knowledge_as_of, categories=None, k: int = 5):
        out = await self.call("search_knowledge", query=query, knowledge_as_of=knowledge_as_of.isoformat(),
                              categories=categories, k=k)
        passages = [RetrievedPassage(**{f: p[f] for f in RetrievedPassage.model_fields}) for p in out["passages"]]
        return out["index_id"], passages
