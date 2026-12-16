"""Version-aware shared query cache with invalidation, warming and timing (README 9.3). In-process, bounded, thread-safe.

The key is (function, scope, other arguments, data build id, model ids, METRIC_VERSION, root). `gold/active.json` is read on
every call, so a new snapshot or model changes the key at once: stale entries can never be served for the new version and are
dropped. Errors are never cached.
"""
import statistics
import threading
import time
from collections import OrderedDict, deque
from pathlib import Path

from database import paths
from services.integrity import verify

METRIC_VERSION = "metrics-2.0"
POINTERS = ("data_build_id", "risk_model_id", "forecast_model_id", "demand_model_id", "opportunity_bundle_id", "applicability_id", "policy_sha256", "index_id")


class QueryCache:
    def __init__(self, max_entries: int = 512, ttl_seconds: float = 3600.0, clock=time.monotonic, max_bytes: int = 64 * 1024 * 1024):
        self.max_entries, self.ttl, self.clock, self.max_bytes = max_entries, ttl_seconds, clock, max_bytes
        self.bytes = 0
        self._d: OrderedDict = OrderedDict()
        self._lock = threading.Lock()
        self._version = None
        self.hits = self.misses = self.invalidations = 0
        self.timings: dict[str, deque] = {k: deque(maxlen=512) for k in ("hit", "miss")}

    def _ver(self, root: Path | None):
        a = paths.read_active(root) or {}
        verify(a, root)
        return (str(root), METRIC_VERSION, *(a.get(k) for k in POINTERS))

    def call(self, fn, scope, *args, root: Path | None = None, **kwargs):
        t0 = time.perf_counter()
        ver = self._ver(root)
        key = (fn.__module__, fn.__name__, (scope.model_dump_json() if hasattr(scope, "model_dump_json") else repr(scope)), repr(args), repr(sorted(kwargs.items())), ver)
        with self._lock:
            if self._version is not None and self._version != ver:
                self.invalidations += len(self._d)
                self._d.clear()
                self.bytes = 0
            self._version = ver
            hit = self._d.get(key)
            if hit and self.clock() - hit[0] <= self.ttl:
                self._d.move_to_end(key)
                self.hits += 1
                self.timings["hit"].append((time.perf_counter() - t0) * 1000)
                return hit[1].model_copy(deep=True)
        value = fn(scope, *args, root=root, **kwargs)
        size = len(value.model_dump_json())                  # serialised size: a lower bound on the memory held
        with self._lock:
            self.misses += 1
            old = self._d.pop(key, None)
            self.bytes -= old[2] if old else 0
            if size <= self.max_bytes:
                self._d[key] = (self.clock(), value, size)
                self.bytes += size
            while self._d and (len(self._d) > self.max_entries or self.bytes > self.max_bytes):
                self.bytes -= self._d.popitem(last=False)[1][2]
            self.timings["miss"].append((time.perf_counter() - t0) * 1000)
        return value.model_copy(deep=True)

    def warm(self, calls, *, root: Path | None = None) -> dict:
        """`calls`: (fn, scope, args tuple). Failures are reported, not swallowed."""
        done, failed, t0 = 0, [], time.perf_counter()
        for fn, scope, args in calls:
            try:
                self.call(fn, scope, *args, root=root)
                done += 1
            except Exception as e:  # noqa: BLE001  warming must not stop at one bad query; every failure is returned
                failed.append(f"{fn.__name__}: {type(e).__name__}: {e}")
        return {"warmed": done, "failed": failed, "seconds": round(time.perf_counter() - t0, 3)}

    def stats(self) -> dict:
        pct = lambda xs: None if not xs else {"n": len(xs), "p50_ms": round(statistics.median(xs), 3), "p95_ms": round(sorted(xs)[int(0.95 * (len(xs) - 1))], 3)}  # noqa: E731
        return {"entries": len(self._d), "bytes": self.bytes, "max_bytes": self.max_bytes, "hits": self.hits, "misses": self.misses, "invalidations": self.invalidations,
                "hit_rate": round(self.hits / max(self.hits + self.misses, 1), 3), "hit_latency": pct(self.timings["hit"]), "miss_latency": pct(self.timings["miss"])}


CACHE = QueryCache()


def common_calls(as_of, root: Path | None = None) -> list:
    """The queries a director's morning needs (README 3): warm these after a snapshot or model publication."""
    from contracts.models import Scope
    from services import commercial, metrics, opportunities, predictions
    s = Scope(as_of_date=as_of)
    calls = [(metrics.get_sales_metrics, s, ()), (metrics.get_dealer_performance, s, ()), (metrics.get_inventory_health, s, ()),
             (predictions.predict_dealer_risk, s, ()), (commercial.rank_priorities, s, (3,)), (commercial.forecast_demand, s, ()),
             (commercial.get_crm_stage_metrics, s, ())]
    if (paths.read_active(root) or {}).get("opportunity_bundle_id"):
        calls += [(opportunities.list_growth_opportunities, s, (20,)), (opportunities.find_trade_candidates, s, (20,)),
                  (opportunities.get_market_summary, s, ())]
    return calls
