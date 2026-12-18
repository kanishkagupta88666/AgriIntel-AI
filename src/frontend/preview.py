"""Read an already rehearsed isolated preview with the approved data checkout's Python."""

import hashlib
import json
import os
import atexit
import socket
import subprocess
import threading
import sys
from pathlib import Path

BUILD = "syn-interview-s42-v2.0-3a0ed2a85d"
PACKAGE = "s42-v2-a3ef88e10f7e"
INVENTORY = "a3ef88e10f7e4d128d5054c1cc70c9a00acc0a3015e8127c7646a292e57cafd1"
MART = "marts-3a0ed2a85d-3dbd6594"
RUNTIME = "597295276d158af0c272758a677378f5c03f1566"
WAREHOUSE = "0f4da32705bb35c4add152f02862ed2e6a1e6b807c90da98bd5531b7480029c5"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate(root: Path, repo: Path):
    """Fail before importing services if the runtime, inventory or warehouse differs."""
    package = repo / "data/models" / PACKAGE
    sealed = repo == Path("/opt/runtime") and Path(__file__).resolve().is_relative_to("/opt")
    if sealed:
        from frontend.sealed import verify
        verify(repo, RUNTIME)
    elif subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=repo, text=True
    ).strip() not in (
        RUNTIME,
        "ac5770c0a0f00a60b6500ec0b8e4f6b945ce2cdc",
    ) or subprocess.check_output(
        [
            "git",
            "status",
            "--porcelain",
            "--",
            "services",
            "models",
            "contracts",
            "database",
            "pipelines",
        ],
        cwd=repo,
    ):
        raise ValueError("Use the clean reviewed Data runtime from the closure report.")
    sums = package / "SHA256SUMS"
    if (
        digest(sums) != INVENTORY
        or digest(root / "gold" / BUILD / "warehouse.duckdb") != WAREHOUSE
    ):
        raise ValueError("Unapproved warehouse or model inventory.")
    for line in sums.read_text().splitlines():
        sha, name = line.split("  ", 1)
        # Only runtime files travel. The full inventory is verified before packaging.
        if sealed and name != "preview_pointer.json" and not name.startswith(("models/", "marts/")):
            continue
        if digest(package / name) != sha:
            raise ValueError("Candidate changed.")
        if name.startswith(("models/", "marts/")) and digest(root / name) != sha:
            raise ValueError("Unrecognized isolated copy.")
    pointer = root / "gold/active.json"
    if pointer.is_symlink() or json.loads(pointer.read_text()) != json.loads(
        (package / "preview_pointer.json").read_text()
    ):
        raise ValueError("Use only the isolated candidate pointer.")


class Reader:
    """Serialize reads in one isolated runtime. Keep its imports and immutable model caches warm."""

    def __init__(self):
        self.lock = threading.Lock()
        self.process = None

    def close(self):
        if self.process is not None:
            self.stream.close()
            self.socket.close()
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait()
            self.process = None

    def read(self, repo, root, request):
        if not self.lock.acquire(timeout=5):
            raise TimeoutError("Analytics service busy")
        try:
            if self.process is None or self.process.poll() is not None or self.location != (repo, root):
                self.close()
                self.location = repo, root
                self.socket, child = socket.socketpair()
                with child:
                    self.process = subprocess.Popen(
                        [repo / ".venv/bin/python", "-I", Path(__file__).resolve()],
                        cwd=repo, stdin=child, stdout=child, stderr=subprocess.DEVNULL,
                        env={**{k: os.environ[k] for k in ("HOME", "PATH", "TMPDIR", "LANG") if k in os.environ},
                             "AGRIINTEL_DATA_ROOT": str(root), "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
                    )
                self.socket.settimeout(90 if repo == Path("/opt/runtime") else 15)
                self.stream = self.socket.makefile("rb")
            self.socket.sendall(json.dumps(request).encode() + b"\n")
            data = json.loads(self.stream.readline())
            self.socket.settimeout(15)
            return data
        except Exception:
            self.close()
            raise
        finally:
            self.lock.release()


_reader = Reader()
atexit.register(_reader.close)


def read(repo, root, scope, *, scenario=None, crm_only=False):
    return _reader.read(repo, root, {"scope": scope.model_dump(mode="json"), "scenario": scenario, "crm_only": crm_only})


def collect(request):
    # Import the reviewed runtime's own contracts and services before Product presentation helpers.
    from contracts.models import Scope
    from services import commercial, metrics, opportunities, predictions
    from ui import data

    scope = Scope.model_validate(request["scope"])
    point = scope.model_copy(update={"period_start": None, "period_end": None})
    if request.get("crm_only"):
        print(commercial.get_crm_stage_metrics(point).model_dump_json())
        return
    if request["scenario"] is not None:
        result = opportunities.simulate_scenario(point, *request["scenario"])
        print(result.model_dump_json())
        return
    feeds = {}

    def add(key, fn, *args):
        try:
            result = fn(*args)
            if result.data_build_id == BUILD and not result.error:
                feeds[key] = result.model_dump(mode="json")
        except (ValueError, RuntimeError, OSError, KeyError):
            pass  # Missing feed is surfaced explicitly by the UI.

    add("sales", metrics.get_sales_metrics, scope, "month")
    add("kpis", data.kpis, scope)
    # Trailing twelve complete months in the current territory and dealer scope, for the revenue outlook.
    last = data.last_complete_month_end(scope.as_of_date)
    history = scope.model_copy(
        update={
            "period_start": data.add_months(last.replace(day=1), -11),
            "period_end": last,
            "product_family": None,
            "hp_band": None,
        }
    )
    add("history", metrics.get_sales_metrics, history, "month")
    add("dealers", data.dealers, scope)
    add("inventory", data.inventory, point)
    add("risks", predictions.rank_risks, point, 120)
    add("priorities", commercial.rank_priorities, point, 120)
    add("crm", commercial.get_crm_stage_metrics, point)
    add("demand", commercial.forecast_demand, point)
    add("growth", opportunities.list_growth_opportunities, point)
    for kind in ("ptx", "replacement", "conversion"):
        add(kind, opportunities.list_scores, point, kind)
    for population in ("no_family", "no_open"):
        add(f"replacement_{population}", lambda population=population: opportunities.list_scores(
            point, "replacement", population=population
        ))
    add("inactive", opportunities.list_inactive_customers, point)
    add("historical", opportunities.historical_review, point)
    add("market", opportunities.get_market_summary, point)
    if point.dealer_id and not point.product_family:
        add("forecast", predictions.predict_dealer_risk, point)
        for row in feeds.get("forecast", {}).get("rows", []):
            if row["dealer_id"] == point.dealer_id:
                add("drivers", predictions.explain_prediction, row["prediction_id"])
                break
    # Never label unsupported growth kinds as approved opportunities.
    if any(
        row["kind"] != "aftermarket" for row in feeds.get("growth", {}).get("rows", [])
    ):
        feeds.pop("growth")
    print(json.dumps(feeds, allow_nan=False))


if __name__ == "__main__":
    # The runtime checkout may use the src/ layout or the older flat layout.
    sys.path[:0] = [str(Path.cwd() / "src"), str(Path.cwd()), str(Path(__file__).resolve().parents[1])]
    for line in sys.stdin:
        collect(json.loads(line))
        sys.stdout.flush()
