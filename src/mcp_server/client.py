"""Protocol client: agents call tools only through this, never by importing the server's code.

Two layers:
- `Connection`: one MCP server process over stdio, started lazily, restarted if it dies, closed on request.
- `ToolSession`: a per-investigation view that records a trace of every call.
`ToolService` runs one shared Connection on a background event loop so that synchronous callers
(`investigate()`, Streamlit) reuse a single server process instead of starting one per question.
"""
import asyncio
import atexit
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport
from fastmcp.exceptions import ToolError

from agents.model_config import MAX_TOOL_CALLS
from agents.outbound import WITHHELD, private
from contracts.models import RetrievedPassage, Scope, ToolResult, TraceEvent

SERVER = Path(__file__).with_name("server.py")
ROOT = SERVER.parents[1]
# no API keys reach the server
_PASS_THROUGH = ("PATH", "HOME", "AGRIINTEL_DATA_ROOT", "AGRIINTEL_INDEX_ID", "AGRIINTEL_RUNTIME")
CALL_TIMEOUT_S = 30.0


class ToolTimeout(RuntimeError):
    """A tool call exceeded its time limit. It is not retried."""


class TransportError(RuntimeError):
    """The server connection failed again after one restart."""


def _server_env() -> dict[str, str]:
    env = {k: os.environ[k] for k in _PASS_THROUGH if k in os.environ}
    env.update(HF_HUB_OFFLINE="1", PYTHONPATH=str(ROOT), PYTHONUNBUFFERED="1")
    return env


def _sanitize(args: dict[str, Any]) -> dict[str, Any]:
    return {k: (WITHHELD if private(v) else v[:200]) if isinstance(v, str) else v for k, v in args.items()}


class Connection:
    """One server process. Safe for concurrent calls from the loop that created it."""

    def __init__(self, timeout_s: float = CALL_TIMEOUT_S):
        self.timeout_s = timeout_s
        self._client: Client | None = None
        self._lock = asyncio.Lock()
        self.startup_ms = 0.0
        self.starts = 0

    @property
    def connected(self) -> bool:
        return self._client is not None and self._client.is_connected()

    async def _start(self) -> None:
        client = Client(PythonStdioTransport(str(SERVER), python_cmd=sys.executable, env=_server_env(),
                                             cwd=str(SERVER.parents[2]), keep_alive=False))
        t = time.perf_counter()
        await client.__aenter__()
        self.startup_ms = (time.perf_counter() - t) * 1000
        self._client, self.starts = client, self.starts + 1

    async def ensure(self) -> Client:
        async with self._lock:
            if not self.connected:
                await self._drop()
                await self._start()
            return self._client

    async def _replace(self, failed: Client) -> None:
        """Drop `failed` if it is still the current client. Callers that saw the same failure then share one
        restart, and nobody closes a replacement that another caller is already using."""
        async with self._lock:
            if self._client is failed:
                await self._drop()

    async def _drop(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            try:
                await client.__aexit__(None, None, None)
            except Exception:  # the process may already be gone; the goal is only to release it
                pass

    async def close(self) -> None:
        async with self._lock:
            await self._drop()

    async def call_tool(self, tool: str, arguments: dict) -> tuple[dict, bool]:
        """Returns (structured result, reconnected). A tool-level error is raised as is and never retried.
        A timeout raises ToolTimeout and replaces the server. Any other transport failure is retried once on a
        fresh server (tools are read-only), then raises TransportError."""
        for attempt in (1, 2):
            client = await self.ensure()
            try:
                result = await asyncio.wait_for(client.call_tool(tool, arguments), self.timeout_s)
                return result.structured_content or {}, attempt > 1
            except ToolError:
                raise
            except TimeoutError:
                await self._replace(client)
                raise ToolTimeout(f"{tool} did not answer within {self.timeout_s:g} s") from None
            except Exception as e:  # the process died or the stream broke; is_connected() does not notice
                await self._replace(client)
                if attempt == 2:
                    raise TransportError(f"{tool} failed after a server restart: {type(e).__name__}") from e
        raise AssertionError("unreachable")

    async def list_tools(self) -> list[str]:
        await self.ensure()
        return sorted(t.name for t in await self._client.list_tools())


class _Forked(list):
    """One agent's events, copied to the investigation as they happen so a cancelled agent's calls are kept."""

    def __init__(self, whole: list):
        super().__init__()
        self.whole = whole

    def append(self, event) -> None:
        super().append(event)
        self.whole.append(event)


class ToolSession:
    """Per-investigation view. With no connection it owns a private server (started on enter, stopped on exit)."""

    def __init__(self, connection: Connection | None = None):
        self._owned = connection is None
        self.connection = connection or Connection()
        self.trace: list[TraceEvent] = []
        self.startup_ms = 0.0
        self.data_build_id: str | None = None  # pinned by the first metric result of this investigation
        self.parent: "ToolSession | None" = None
        self.calls = 0

    async def __aenter__(self):
        t = time.perf_counter()
        was_up = self.connection.connected
        await self.connection.ensure()
        self.startup_ms = 0.0 if was_up else (time.perf_counter() - t) * 1000
        return self

    async def __aexit__(self, *exc):
        if self._owned:
            await self.connection.close()

    async def list_tools(self) -> list[str]:
        return await self.connection.list_tools()

    def fork(self) -> "ToolSession":
        """A view for one agent: its own trace, the same server, and the same pinned build."""
        child = ToolSession(self.connection)
        child.parent, child.data_build_id, child.trace = self, self.data_build_id, _Forked(self.trace)
        return child

    def _pin(self, build_id: str) -> None:
        self.data_build_id = self.data_build_id or build_id
        if self.parent is not None:
            self.parent._pin(build_id)

    async def call(self, tool: str, **arguments) -> dict:
        t = time.perf_counter()
        error = None
        root = self.parent or self
        root.calls += 1
        try:
            if root.calls > MAX_TOOL_CALLS:
                raise ToolError(f"the investigation reached its limit of {MAX_TOOL_CALLS} tool calls")
            result, reconnected = await self.connection.call_tool(tool, arguments)
            if reconnected:
                self.trace.append(TraceEvent(tool="mcp.reconnect", duration_ms=0.0))
            return result
        except Exception as e:  # recorded, then re-raised: a failed tool never becomes an empty success
            error = f"{type(e).__name__}: {str(e)[:200]}"
            raise
        finally:
            self.trace.append(TraceEvent(tool=tool, arguments=_sanitize(arguments),
                                         duration_ms=round((time.perf_counter() - t) * 1000, 1), error=error))

    async def metric(self, tool: str, scope: Scope, **kwargs) -> ToolResult:
        """Call a metric tool, pin the first build ID seen and require every later result to match it."""
        out = await self.call(tool, scope=scope.model_dump(mode="json"), expected_build_id=self.data_build_id,
                              **kwargs)
        result = ToolResult.model_validate(out)
        self._pin(result.data_build_id)
        return result

    async def commercial(self, tool: str, scope: Scope, arguments: dict) -> ToolResult:
        """A commercial tool: scope-level arguments (product family) go into the scope, the rest are passed on."""
        family = arguments.pop("product_family", None)
        if family:
            scope = scope.model_copy(update={"product_family": family})
        out = await self.call(tool, scope=scope.model_dump(mode="json"), expected_build_id=self.data_build_id,
                              **arguments)
        result = ToolResult.model_validate(out)
        self._pin(result.data_build_id)
        return result

    async def explain(self, prediction_id: str, top: int = 5) -> ToolResult:
        out = await self.call("explain_prediction", prediction_id=prediction_id, top=top,
                              expected_build_id=self.data_build_id)
        return ToolResult.model_validate(out)

    async def evaluate_action(self, action_id: str, scope: Scope) -> dict:
        return await self.call("evaluate_action", action_id=action_id, scope=scope.model_dump(mode="json"),
                               expected_build_id=self.data_build_id)

    async def search_knowledge(self, query: str, knowledge_as_of, categories=None, k: int = 5,
                               undated: str = "strict"):
        out = await self.call("search_knowledge", query=query, knowledge_as_of=knowledge_as_of.isoformat(),
                              categories=categories, k=k, undated=undated)
        passages = [RetrievedPassage(**{f: p[f] for f in RetrievedPassage.model_fields}) for p in out["passages"]]
        return out["index_id"], passages


class ToolService:
    """A shared Connection on its own event-loop thread, for synchronous callers."""

    def __init__(self):
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name="agriintel-mcp", daemon=True)
        self._thread.start()
        self.connection = self._submit(self._make()).result()

    @staticmethod
    async def _make() -> Connection:
        return Connection()

    def _submit(self, coro):
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    def run(self, coro_fn, *args, timeout: float | None = None):
        """Run `coro_fn(connection, *args)` on the service loop and wait for its result."""
        return self._submit(coro_fn(self.connection, *args)).result(timeout)

    def close(self) -> None:
        if self._loop.is_closed():
            return
        try:
            self._submit(self.connection.close()).result(15)
        finally:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(5)
            self._loop.close()


_service: ToolService | None = None
_service_lock = threading.Lock()


def get_service() -> ToolService:
    global _service
    with _service_lock:
        if _service is None:
            _service = ToolService()
            atexit.register(shutdown_service)
        return _service


def shutdown_service() -> None:
    global _service
    with _service_lock:
        service, _service = _service, None
    if service is not None:
        service.close()
