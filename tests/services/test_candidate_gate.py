"""Fast integrity regressions and optional isolated release rehearsal."""

import json
import os
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from contracts.models import Scope
from database import paths
from pipelines.gold import marts
from services import commercial as c, opportunities as o, predictions as p, integrity
from services.cache import QueryCache, common_calls
from services.metrics import ModelUnavailable


def test_version_and_budget(monkeypatch):
    a = {}
    monkeypatch.setattr(paths, "read_active", lambda root: a)
    cache = QueryCache()
    v = cache._ver(None)
    for key in ["applicability_id", "policy_sha256"]:
        a[key] = "new"
        assert cache._ver(None) != v
        v = cache._ver(None)
    for history in cache.timings.values():
        history.extend(range(2000))
        assert len(history) == 512


@pytest.mark.parametrize("change", ["missing", "altered", "incompatible", "dependency"])
def test_fail_closed(tmp_path, monkeypatch, change):
    a = {k: k for k in integrity.KEYS} | dict(data_build_id=integrity.BUILD, policy_sha256="abc")
    pin = a.copy()
    pin["files"] = {}
    for k in integrity.KEYS:
        d = tmp_path / "models" / k
        d.mkdir(parents=True)
        card = dict(
            model_id=k,
            data_build_id=integrity.BUILD,
            compatible_data_build_ids=[integrity.BUILD],
            models={i: i for i in integrity.KEYS[:-1]},
        )
        f = d / "card.json"
        if k == "applicability_id":
            if change == "incompatible":
                card["compatible_data_build_ids"] = ["other"]
            if change == "dependency":
                card["models"]["risk_model_id"] = "wrong"
        f.write_text(json.dumps(card))
        pin["files"][str(f.relative_to(tmp_path))] = integrity.sha(f)
    monkeypatch.setattr(integrity, "PIN", tmp_path / "pin")
    integrity.PIN.write_text(json.dumps(pin))
    if change == "missing":
        del a["applicability_id"]
    if change == "altered":
        f.write_text("{}")
    with pytest.raises(ModelUnavailable):
        p.applicable(pd.DataFrame(), a, tmp_path)


@pytest.mark.skipif(not os.environ.get("ML_PREVIEW"), reason="requires isolated S42 preview")
def test_release(tmp_path, monkeypatch):
    root = Path(os.environ["ML_PREVIEW"]).resolve()
    a = paths.read_active(root)
    s = Scope(as_of_date=a["as_of_date"])
    cache = QueryCache()
    queue = o.historical_review(s, 2000, root=root)
    assert len(queue.rows) == 444
    assert queue.rows == sorted(queue.rows, key=lambda r: (-r["value_36m_usd"], r["customer_id"]))
    assert "probability" not in queue.model_dump_json() and "contribution" not in queue.model_dump_json()
    first = queue.rows[0]
    assert o.historical_review(s.model_copy(update={"dealer_id": first["dealer_id"]}), 1, root=root).rows == [first]
    assert o.explain_score(s, "winback", first["customer_id"], root=root).error
    for pop, col in [("no_open", "open_opps"), ("no_family", "family_open_quotes")]:
        q = o.list_scores(s, "replacement", population=pop, root=root)
        assert q.evidence[0].evidence_class == "prediction"
        assert all(r[col] == 0 and r["ranker"] == "random_forest" for r in q.rows)
    risk = p.predict_dealer_risk(s, root=root)
    pid = risk.rows[0]["prediction_id"]
    demand = c.forecast_demand(s, root=root).rows[0]
    key = f"{s.as_of_date}|{demand['territory_id']}|{demand['product_family']}|{demand['horizon']}"
    calls = common_calls(s.as_of_date, root) + [
        (fn, s, ())
        for fn in [
            p.rank_risks,
            o.historical_review,
            o.list_inactive_customers,
            o.list_anomalies,
            o.review_allocation,
            o.simulate_scenario,
        ]
    ]
    calls += [
        (p.explain_prediction, pid, ()),
        (c.explain_forecast, "revenue", (pid,)),
        (c.explain_forecast, "demand", (key,)),
        (o.explain_score, s, ("winback", first["customer_id"])),
    ]
    for k in o.KINDS:
        calls.append((o.list_scores, s, (k,)))
    for k in o.EXPLAINABLE:
        row = (o.list_inactive_customers(s, root=root) if k == "winback" else o.list_scores(s, k, root=root)).rows[0]
        calls.append((o.explain_score, s, (k, "|".join(row[c] for c in o_keys(k)))))
    for fn, scope, args in calls:
        result = cache.call(fn, scope, *args, root=root)
        assert cache.call(fn, scope, *args, root=root).model_dump_json() == result.model_dump_json()
    for name in ["gold", "models"]:
        (tmp_path / name).symlink_to(root / name)
    rebuilt = marts.build(tmp_path)
    original = root / "marts" / rebuilt.name
    with duckdb.connect(str(original / "marts.duckdb"), read_only=True) as db:
        db.execute(f"ATTACH '{rebuilt}/marts.duckdb' AS replay (READ_ONLY)")
        names = json.loads((original / "manifest.json").read_text())["rows"]
        assert len(names) == 10
        for name in names:
            left = db.table(name).df()
            right = db.table("replay." + name).df()
            keys = list(left.columns)
            pd.testing.assert_frame_equal(
                left.sort_values(keys).reset_index(drop=True), right.sort_values(keys).reset_index(drop=True)
            )
    for field in ["policy_sha256", "applicability_id"]:
        monkeypatch.setattr(paths, "read_active", lambda root: a | {field: "changed"})
        with pytest.raises(ModelUnavailable):
            marts.build(root)
        for fn, scope, args in calls:
            with pytest.raises(ModelUnavailable):
                cache.call(fn, scope, *args, root=root)


def o_keys(kind):
    from models.opportunity_run import O_KEYS

    return O_KEYS[kind]


@pytest.mark.skipif(not os.environ.get("ML_PREVIEW"), reason="requires isolated S42 preview")
def test_frozen_scores():
    import joblib
    import numpy as np
    from models.study.classify import logit

    root = Path(os.environ["ML_PREVIEW"]).resolve()
    a = paths.read_active(root)
    integrity.verify(a, root)
    folder = root / "models" / a["opportunity_bundle_id"]
    models = joblib.load(folder / "models.joblib")
    s = Scope(as_of_date=a["as_of_date"])
    for kind in ("replacement", "conversion", "aftermarket", "winback"):
        obj = models[kind]
        features = pd.read_parquet(folder / f"features_{kind}.parquet")
        scores = pd.read_parquet(folder / ("winback.parquet" if kind == "winback" else f"scores_{kind}.parquet"))
        scores = scores.set_index(scores[o_keys(kind)].astype(str).agg("|".join, axis=1))
        withheld = features.action == "withhold"
        assert scores.loc[features.record_key[withheld], ["score", "probability"]].isna().all().all()
        allowed = features[~withheld]
        prob = obj["model"].score(allowed)
        if obj["calibration"] == "platt":
            slope, bias = obj["coefficients"]
            prob = 1 / (1 + np.exp(-(slope * logit(prob) + bias)))
        np.testing.assert_allclose(prob, scores.loc[allowed.record_key, "probability"], atol=1e-10, rtol=0)
        served = o.list_inactive_customers(s, root=root) if kind == "winback" else o.list_scores(s, kind, root=root)
        for row in served.rows:
            assert row["probability"] == scores.loc["|".join(row[k] for k in o_keys(kind)), "probability"]
    risk = pd.read_parquet(root / "models" / a["risk_model_id"] / "predictions.parquet")
    offline = p.applicable(risk, a, root).set_index("prediction_id")
    for row in p.predict_dealer_risk(s, root=root).rows:
        r = offline.loc[row["prediction_id"]]
        assert row["risk_probability"] == (None if pd.isna(r.risk_probability) else round(r.risk_probability, 4))
        assert row["forecast_revenue_usd"] == round(r.forecast_revenue_usd, 2)
    demand = pd.read_parquet(root / "models" / a["demand_model_id"] / "predictions.parquet")
    d = c._demand_applicability(demand, a, root)[0]
    d = d[pd.to_datetime(d.as_of).dt.date == s.as_of_date].set_index(["territory_id", "product_family", "horizon"])
    served = c.forecast_demand(s, root=root)
    assert len(served.rows) == len(d)
    for row in served.rows:
        assert row["forecast_units"] == round(
            float(d.loc[(row["territory_id"], row["product_family"], row["horizon"]), "forecast_units"]), 2
        )
