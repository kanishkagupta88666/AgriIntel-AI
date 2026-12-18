"""Train and evaluate on the approved seed-42 candidate into a private preview root. Nothing shared is published or activated.

    python -m models.candidate_run [--root DATA_ROOT] [--bootstrap 1000]

Preview root: <data root>/model_candidates/<bundle>/ with gold/<build>/warehouse.duckdb (link to the verified package),
gold/active.json (private to this folder) and models/<model_id>/. Every service accepts `root=` this folder.
"""
import argparse
import json
import os
import resource
import sys
import time
from pathlib import Path

import joblib
import pandas as pd

from database import paths
from models import candidates, data, demand, train
from models.candidates import CONFIG

REPORTS = Path(__file__).resolve().parents[2] / "artifacts" / "evaluation" / "ml" / "v2"


def preview_root(data_root: Path | None = None) -> Path:
    return (data_root or paths.data_root()) / CONFIG["model_candidates_dir"] / CONFIG["bundle"]


def setup_preview(build_id: str, data_root: Path | None = None) -> Path:
    check = candidates.verify(build_id, data_root)
    root = preview_root(data_root)
    snap = root / "gold" / build_id
    snap.mkdir(parents=True, exist_ok=True)
    link = snap / "warehouse.duckdb"
    if not link.exists():
        os.symlink(candidates.package_dir(build_id, data_root) / "warehouse.duckdb", link)
    active = root / "gold" / "active.json"
    if not active.exists():
        active.write_text(json.dumps({"data_build_id": build_id, "as_of_date": check["history"][1], "risk_model_id": None,
                                      "forecast_model_id": None, "index_id": None, "published_at": None, "status": "preview: not published"}, indent=2))
    (root / "checksums.json").write_text(json.dumps(check, indent=2))
    return root


def peak_mb() -> float:
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)


def run_demand(root: Path, tables: dict, info: dict, bootstrap: int) -> dict:
    t0 = time.perf_counter()
    p = demand.panel(tables, info["as_of_date"])
    t_panel = time.perf_counter() - t0
    obj, report = demand.train_and_evaluate(p, bootstrap)
    mid = train.model_id("demand", obj["name"], info["data_build_id"], {"features": demand.F.NUMERIC + demand.F.CATEGORICAL, "seed": demand.SEED})
    point = demand.predict(obj, p)
    lo, hi = demand.interval(obj, p, point)
    preds = p[["as_of", "territory_id", "product_family", "horizon", "split", "units"]].assign(
        month=(p.as_of.dt.to_period("M") + p.horizon.to_numpy()).dt.to_timestamp(), forecast_units=point, low_80_units=lo, high_80_units=hi,
        seasonal_naive_units=demand.predict({"system": "seasonal_naive"}, p))
    card = {"model_id": mid, "kind": "territory x family monthly unit demand, horizons 1 to 3", "system": obj["name"], "data_build_id": info["data_build_id"],
            "compatible_data_build_ids": [info["data_build_id"]], "source_kind": "synthetic", "features": demand.F.NUMERIC + demand.F.CATEGORICAL,
            "training": train.TRAINING, "report": report, "panel_seconds": round(t_panel, 2), "train_seconds": round(time.perf_counter() - t0 - t_panel, 2),
            "limitations": ["Synthetic data.", "Demand is retail sales, so stock-outs censor true demand.", "Intervals assume validation residuals stay representative."]}

    def write(d):
        joblib.dump({k: obj[k] for k in obj}, d / "model.joblib")
        (d / "card.json").write_text(json.dumps(card, indent=2, default=str))
        preds.to_parquet(d / "predictions.parquet", index=False)
    if not (root / "models" / mid).exists():
        train._publish_dir(root, mid, write)
    active = root / "gold" / "active.json"
    a = json.loads(active.read_text())
    a["demand_model_id"] = mid
    active.write_text(json.dumps(a, indent=2))
    return card


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path)
    ap.add_argument("--bootstrap", type=int, default=1000)
    a = ap.parse_args(argv)
    build = CONFIG["primary"]["build_id"]
    root = setup_preview(build, a.root)
    REPORTS.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    r = train.run(root, a.bootstrap, publish=True, report_dir=REPORTS)
    core = {"risk_model_id": r["risk_model_id"], "forecast_model_id": r["forecast_model_id"], "panel_rows": r["panel_rows"],
            "panel_seconds": r["panel_seconds"], "total_seconds": r["total_seconds"], "shap_additivity_error": r["shap_additivity_max_abs_error"], "peak_rss_mb": peak_mb()}
    print(json.dumps(core))
    tables, info = data.load_tables(root)
    card = run_demand(root, tables, info, a.bootstrap)
    core.update(demand_model_id=card["model_id"], demand_train_seconds=card["train_seconds"], peak_rss_mb=peak_mb(), wall_seconds=round(time.perf_counter() - t0, 1))
    (REPORTS / "run_core.json").write_text(json.dumps(core, indent=2))
    (REPORTS / "demand_report.json").write_text(json.dumps(card, indent=2, default=str))
    print(json.dumps(core, indent=2))


if __name__ == "__main__":
    main()
