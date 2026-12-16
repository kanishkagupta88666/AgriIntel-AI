"""Train, evaluate and publish the dealer risk and revenue-forecast models for the active snapshot.

    python -m models.train [--root DIR] [--bootstrap 1000] [--report-dir artifacts/evaluation/ml]

Reads the active Gold snapshot (read-only), builds the point-in-time panel, trains with chronological splits, evaluates the
test split once, and writes two immutable folders under `<root>/models/` plus the pointer IDs in `gold/active.json`:
  risk-<family>-<build>-<hash>/      model.joblib, card.json, predictions.parquet, contributions.parquet, feature_values.parquet
  forecast-<system>-<build>-<hash>/  model.joblib, card.json, residuals.json
A model ID is never overwritten. All data is SYNTHETIC; metrics describe the pipeline on simulated data.
"""
import argparse
import hashlib
import json
import os
import platform
import shutil
import stat
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost

from database import paths
from models import data, explain, features, revenue, risk

SEED = 42
PIPELINE_VERSION = "2.0"  # schema v2 features, checksummed model folders
ID_SPEC_NOTE = f"pipeline {PIPELINE_VERSION}"
TRAINING = {"seed": SEED, "splits": "train 2022-2024, validation 2025, test 2026; boundary-crossing windows purged", "selection": "validation only",
            "environment": {"python": platform.python_version(), "xgboost": xgboost.__version__, "scikit-learn": sklearn.__version__, "pandas": pd.__version__}}


class ModelPublishError(RuntimeError):
    pass


def model_id(prefix: str, family: str, build_id: str, spec: dict) -> str:
    h = hashlib.sha256(json.dumps({"build": build_id, "spec": spec, "pipeline": PIPELINE_VERSION}, sort_keys=True, default=str).encode()).hexdigest()[:8]
    return f"{prefix}-{family}-{build_id.rsplit('-', 1)[-1]}-{h}"


def expected_shortfall(target, forecast, base, residuals) -> np.ndarray:
    """E[max(target - revenue, 0)] over the validation residual distribution (revenue = forecast + residual * base).

    Unconditional expectation of the shortfall in USD; it is NOT multiplied by the miss probability."""
    t, f, b = (np.asarray(x, float) for x in (target, forecast, base))
    rev = np.maximum(f[:, None] + b[:, None] * np.asarray(residuals)[None, :], 0.0)
    es = np.maximum(t[:, None] - rev, 0.0).mean(axis=1)
    return np.where(np.isnan(t), np.nan, es)


def _publish_dir(root: Path, mid: str, write) -> Path:
    mroot = root / "models"
    final = mroot / mid
    if final.exists():
        raise ModelPublishError(f"{mid} is already published; published models are immutable")
    mroot.mkdir(parents=True, exist_ok=True)
    staging = mroot / f".staging-{mid}-{os.getpid()}"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir()
    try:
        write(staging)
        card_path = staging / "card.json"
        card = json.loads(card_path.read_text()) if card_path.exists() else {}
        protected = [f for f in staging.iterdir() if f.is_file() and f.name not in ("SHA256SUMS", "INTEGRITY_MANIFEST.json")]
        integrity = {"model_id": card.get("model_id"), "data_build_id": card.get("data_build_id"),
                     "compatible_data_build_ids": card.get("compatible_data_build_ids", []),
                     "artifacts": {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(protected)}}
        (staging / "INTEGRITY_MANIFEST.json").write_text(json.dumps(integrity, indent=2))
        covered = [f for f in staging.iterdir() if f.is_file() and f.name != "SHA256SUMS"]
        (staging / "SHA256SUMS").write_text("".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in sorted(covered)))
        for f in staging.iterdir():
            f.chmod(f.stat().st_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
        os.replace(staging, final)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return final


def set_model_ids(root: Path, build_id: str, risk_id: str | None, forecast_id: str | None) -> dict:
    p = paths.gold_dir(root) / "active.json"
    a = json.loads(p.read_text())
    if a["data_build_id"] != build_id:
        raise ModelPublishError(f"active snapshot is {a['data_build_id']}, models were trained on {build_id}")
    a["risk_model_id"] = risk_id or a["risk_model_id"]
    a["forecast_model_id"] = forecast_id or a["forecast_model_id"]
    tmp = p.with_name(".active.json.tmp")
    tmp.write_text(json.dumps(a, indent=2))
    os.replace(tmp, p)
    return a


def run(root: Path | None = None, bootstrap: int = 1000, publish: bool = True, report_dir: Path | None = None) -> dict:
    t0 = time.perf_counter()
    root = Path(root) if root else paths.data_root()
    tables, info = data.load_tables(root)
    build_id, data_end = info["data_build_id"], info["as_of_date"]
    origins = pd.date_range(features.FIRST_ORIGIN, data_end, freq="ME")
    panel = features.build_panel(tables, origins, data_end)
    t_panel = time.perf_counter() - t0

    rk = risk.train_and_evaluate(panel, bootstrap)
    rv = revenue.train_and_evaluate(panel, bootstrap)
    fam, sysname = rk["chosen"], rv["chosen"]
    best = rk["best"][fam]
    risk_id = model_id("risk", fam, build_id, {"hyper": best["hyper"], "features": features.FEATURE_COLUMNS, "seed": SEED})
    fc_id = model_id("forecast", sysname, build_id, {"hyper": rv["report"]["selected_xgboost"]["hyper"], "system": sysname, "seed": SEED})

    # predictions for every origin: out-of-sample status is carried in `evaluation_role`
    p = panel.copy()
    m = risk.margin(fam, best["pre"], best["clf"], p)
    prob = best["cal"](m)
    point = rv["forecast"][sysname](p)
    base = revenue.base_of(p)
    q10, q90 = rv["report"]["interval_80"]["residual_q10_over_base"], rv["report"]["interval_80"]["residual_q90_over_base"]
    role = p.split.map({"train": "train (in-sample)", "validation": "validation (used for selection)", "test": "test",
                        "purged": "purged (excluded from training and evaluation)", "unlabeled": "unlabeled (outcome not yet observed)",
                        "inference": "inference (outcome not yet observed)"})
    preds = pd.DataFrame({
        "prediction_id": ["pred_" + hashlib.sha256(f"{risk_id}|{d}|{a.date()}".encode()).hexdigest()[:16] for d, a in zip(p.dealer_id, p.as_of)],
        "dealer_id": p.dealer_id, "territory_id": p.territory_id, "size_band": p.size_band, "as_of": p.as_of,
        "window_start": (p.as_of + pd.Timedelta(days=1)), "window_end": p.as_of + pd.offsets.MonthEnd(3),
        "evaluation_role": role, "risk_model_family": fam, "risk_margin": m, "risk_probability": prob,
        "forecast_system": sysname, "forecast_revenue_usd": point,
        "forecast_low_80_usd": np.maximum(point + q10 * base, 0), "forecast_high_80_usd": point + q90 * base,
        "target_usd": p.target_next3m,
        "projected_shortfall_usd": np.where(p.target_next3m.isna(), np.nan, np.maximum(p.target_next3m - point, 0.0)),
        "expected_shortfall_usd": expected_shortfall(p.target_next3m, point, base, rv["residuals"]),
        "realized_revenue_usd": p.label_revenue_next3m, "realized_shortfall_usd": p.label_realized_shortfall_usd,
        "realized_miss": p.label_miss_3m}).reset_index(drop=True)

    train_rows = rk["frames"]["train"]
    a = explain.attributions(fam, best["pre"], best["clf"], p, train_rows)
    err = explain.additivity_error(a)
    g = explain.by_feature(a)
    contrib = pd.concat([preds[["prediction_id"]], pd.DataFrame({"base_value": a["base"], "margin": a["margin"]}),
                         g.add_prefix("c__")], axis=1)
    fvals = pd.concat([preds[["prediction_id"]], p[features.FEATURE_COLUMNS].reset_index(drop=True)], axis=1)

    cards = {
        "risk": {"model_id": risk_id, "kind": "dealer 3-month target-miss risk", "family": fam, "data_build_id": build_id,
                 "source_kind": "synthetic", "features": features.FEATURE_COLUMNS, "hyperparameters": best["hyper"],
                 "calibration": "Platt, fitted on validation margins of the train-fitted model", "threshold": best["threshold"],
                 "shap_additivity_max_abs_error_all_rows": err, "report": rk["report"], "trained_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "compatible_data_build_ids": [build_id], "feature_definitions": "docs/ml/FEATURES.md", "training": TRAINING,
                 "global_shap_mean_abs_logodds": {k: float(v) for k, v in g.abs().mean().sort_values(ascending=False).head(20).items()},
                 "limitations": ["Synthetic data: scores show the pipeline works, not external validity.",
                                 "Targets are backward-looking and the macro path is scripted: miss prevalence shifts between train, validation and test.",
                                 "Pipeline coverage (about 69% of next-quarter sales already open) and extreme farm-size concentration are simulator properties.",
                                 "The shipped model is the train-fitted model, not a train+validation refit, so the calibrator matches what was tested.",
                                 "No synthetic macro or public observations are used."]},
        "forecast": {"model_id": fc_id, "kind": "dealer 3-month revenue forecast", "system": sysname, "data_build_id": build_id,
                     "source_kind": "synthetic", "compatible_data_build_ids": [build_id], "features": revenue.FEATURES, "training": TRAINING, "report": rv["report"], "trained_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "limitations": ["Synthetic data; interval and expected shortfall use empirical validation residuals and assume they stay stable."]}}

    result = {"risk_model_id": risk_id, "forecast_model_id": fc_id, "data_build_id": build_id, "panel_rows": len(panel),
              "panel_seconds": round(t_panel, 2), "total_seconds": None, "reports": {"risk": rk["report"], "forecast": rv["report"]},
              "shap_additivity_max_abs_error": err, "predictions": preds}
    if publish:
        def w_risk(d):
            joblib.dump({"kind": fam, "pre": best["pre"], "clf": best["clf"], "platt": [best["cal"].a, best["cal"].b]}, d / "model.joblib")
            (d / "card.json").write_text(json.dumps(cards["risk"], indent=2, default=str))
            preds.to_parquet(d / "predictions.parquet", index=False)
            contrib.to_parquet(d / "contributions.parquet", index=False)
            fvals.to_parquet(d / "feature_values.parquet", index=False)

        def w_fc(d):
            joblib.dump({"system": sysname, "pre": rv["pre"], "model": rv["model"]}, d / "model.joblib")
            (d / "card.json").write_text(json.dumps(cards["forecast"], indent=2, default=str))
            (d / "residuals.json").write_text(json.dumps({"unit": "residual / size base, validation split", "values": [float(x) for x in rv["residuals"]]}))
        _publish_dir(root, risk_id, w_risk)
        _publish_dir(root, fc_id, w_fc)
        set_model_ids(root, build_id, risk_id, fc_id)
    if report_dir:
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / f"{build_id}__{risk_id}__{fc_id}.json").write_text(json.dumps(
            {k: cards[k] for k in cards} | {"panel_rows": len(panel), "panel_seconds": round(t_panel, 2)}, indent=2, default=str))
    result["total_seconds"] = round(time.perf_counter() - t0, 1)
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path)
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--no-publish", action="store_true")
    ap.add_argument("--report-dir", type=Path, default=Path("artifacts/evaluation/ml"))
    a = ap.parse_args(argv)
    r = run(a.root, a.bootstrap, publish=not a.no_publish, report_dir=a.report_dir)
    print(json.dumps({k: r[k] for k in ("risk_model_id", "forecast_model_id", "data_build_id", "panel_rows", "panel_seconds", "total_seconds",
                                        "shap_additivity_max_abs_error")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
