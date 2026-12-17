"""Runs Agent 2's investigate() (C7) without ever blocking or crashing the page.

The dashboard never imports this module's result path: it works with no LLM and no agent package. A backend may opt in to progress callbacks while retaining its final C7 result.
"""
import importlib
import inspect
from queue import SimpleQueue
import importlib.util
import os
import re
import time
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass
from typing import Callable

from contracts.models import InvestigationResult, Scope

DEFAULT_TIMEOUT_S = 90.0
_SECRET = re.compile(r"(AIza[0-9A-Za-z_-]{10,}|sk-[0-9A-Za-z_-]{10,}|gh[pousr]_[0-9A-Za-z]{10,}|key=[^&\s]+)")


@dataclass
class Outcome:
    status: str                      # ok | unavailable | timeout | error
    result: InvestigationResult | None = None
    message: str = ""
    elapsed_s: float = 0.0


ENTRY_ENV = "AGRIINTEL_INVESTIGATE_ENTRY"   # "module:function"; default is Agent 2's C7 entry point


def load_investigate() -> Callable | None:
    """The investigate() entry point (C7), or None when the agent package is not installed or fails to import."""
    module, _, func = (os.environ.get(ENTRY_ENV) or "agents.workflow:investigate").partition(":")
    try:
        if importlib.util.find_spec(module) is None:
            return None
        return getattr(importlib.import_module(module), func)
    except Exception:  # noqa: BLE001 - a broken optional package must not take the dashboard down
        return None


def _clean(text: str) -> str:
    return _SECRET.sub("[redacted]", text)[:300]


def run(question: str, scope: Scope, incident_id: str | None = None, *, timeout_s: float = DEFAULT_TIMEOUT_S,
        investigate: Callable | None = None, on_progress: Callable[[str], None] | None = None,
        cancel: threading.Event | None = None) -> Outcome:
    fn = investigate or load_investigate()
    if fn is None:
        return Outcome("unavailable", message="The agent workflow is not installed in this build.")
    if not question.strip():
        return Outcome("error", message="Enter a question first.")
    t0 = time.perf_counter()
    pool = ThreadPoolExecutor(max_workers=1)
    events = SimpleQueue()
    cancel = cancel or threading.Event()
    try:
        options = {}
        params = inspect.signature(fn).parameters
        if "cancel" in params:
            options["cancel"] = cancel
        if "deadline_s" in params:
            options["deadline_s"] = min(75.0, max(.001, timeout_s - min(10, timeout_s / 4)))
        if on_progress and "on_progress" in params:
            options["on_progress"] = lambda *parts: events.put(" · ".join(map(str, parts)))
        future = pool.submit(fn, question, scope, incident_id, **options)
        # Keep Streamlit operations on the caller thread. Only the final C7 response can carry decisions.
        while True:
            remaining = timeout_s - (time.perf_counter() - t0)
            if remaining <= 0:
                raise FutureTimeout
            try:
                result = future.result(timeout=min(remaining, .15) if options else remaining)
            except FutureTimeout:
                if future.done():
                    raise
            else:
                break
            finally:
                while on_progress and not events.empty():
                    on_progress(_clean(str(events.get())))
    except FutureTimeout:
        cancel.set()
        return Outcome("timeout", message=f"No answer within {timeout_s:.0f} s. The request may still be running; retry.",
                       elapsed_s=time.perf_counter() - t0)
    except Exception as e:  # noqa: BLE001
        return Outcome("error", message=f"{type(e).__name__}: {_clean(str(e))}", elapsed_s=time.perf_counter() - t0)
    finally:
        pool.shutdown(wait=False)
    return Outcome("ok", result=result, elapsed_s=time.perf_counter() - t0)


def stale_reason(result: InvestigationResult, active_build_id: str | None) -> str | None:
    """A result computed on a different data build than the one now published (index IDs are not data builds)."""
    if not active_build_id:
        return None
    builds = {r.data_build_id for r in result.results.values()}
    if result.recommendation:
        builds.add(result.recommendation.data_build_id)
    builds |= {e.data_build_id for e in result.evidence if not e.data_build_id.startswith("index:")}
    old = sorted(b for b in builds if b != active_build_id)
    return f"This answer used data build {', '.join(old)}; the published build is {active_build_id}. Re-run it." if old else None
