"""Targeted frozen-artifact replay on approved synthetic development data only."""

import json
from pathlib import Path
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn import metrics as m

from models import data, operations, demand, revenue, evaluation
from models.opportunity_run import operating_frames, growth_list, O_KEYS
from models.study.classify import calibrators, logit
from models.study.package import verify
from models.study.tasks import spec
from pipelines.gold.package_candidate import sha


def prospects(d):
    out = {}
    for name, q in [("all", d), ("no_family", d[d.family_open_quotes == 0]), ("no_open", d[d.open_opps == 0])]:
        base = q.y.mean()
        r = out[name] = dict(n=len(q), prevalence=base, coverage=len(q) / len(d))
        for k in ["model", "rule"]:
            top = (
                q.sort_values([k, "customer_id", "product_family"], ascending=[False, True, True])
                .drop_duplicates(["as_of", "customer_id"])
                .groupby("as_of")
                .head(100)
            )
            r[k] = dict(
                ap=m.average_precision_score(q.y, q[k]),
                precision=top.y.mean(),
                lift=top.y.mean() / base,
                reviewed=len(top),
            )
    return out


def calibration(d):
    return (
        d.assign(year=pd.to_datetime(d.as_of).dt.year, error=(d.y - d.prob) ** 2)
        .groupby("year")
        .agg(n=("y", "size"), observed=("y", "mean"), predicted=("prob", "mean"), brier=("error", "mean"))
        .to_dict("index")
    )


def replay(src, root, out):
    if verify(src):
        raise ValueError("untrusted source package")
    a = json.loads((src / "preview_pointer.json").read_text())
    t, info = data.load_tables(root)
    assert info["data_build_id"] == a["data_build_id"]
    end = info["as_of_date"]
    rd, fd, dd, od, policy = [
        src / "models" / a[k]
        for k in ("risk_model_id", "forecast_model_id", "demand_model_id", "opportunity_bundle_id", "applicability_id")
    ]
    report = {"build": a["data_build_id"], "digests": {p.parent.name: sha(p) for p in src.glob("models/*/*joblib")}}
    models = joblib.load(od / "models.joblib")
    for k in ["replacement", "conversion", "aftermarket", "winback"]:
        print(k, flush=True)
        obj = models[k]
        model = obj["model"]
        s = spec(k)
        panel = s["panel"](t, end)
        v, test, now = [panel[panel.split == split].copy() for split in ("validation", "test", "inference")]
        stored = pd.read_parquet(od / ("winback.parquet" if k == "winback" else f"scores_{k}.parquet"))
        if k == "replacement":
            now[O_KEYS[k] + ["open_opps"]].to_parquet(out / "open.parquet", index=False)
        raw = model.score(v)
        how = obj["calibration"]
        cal = calibrators(raw, v.y.astype(int).to_numpy())[how]
        if how == "platt":
            platt = evaluation.fit_platt(logit(raw), v.y)
            obj["coefficients"] = [platt.a, platt.b]
        elif how == "isotonic":
            obj["isotonic"] = cal.__self__
        now["replayed"] = cal(model.score(now))
        check = stored.merge(now[O_KEYS[k] + ["replayed"]], on=O_KEYS[k], validate="1:1").dropna(subset=["probability"])
        assert len(check) == stored.probability.count()
        np.testing.assert_allclose(check.probability, check.replayed, atol=1e-10, rtol=0)
        v["prob"], test["prob"] = cal(raw), cal(model.score(test))
        r = report[k] = dict(
            checked=len(check),
            calibration=how,
            period=calibration(test),
            validation_ap=m.average_precision_score(v.y, raw),
        )
        if k == "replacement":
            for split, d in [("validation", v), ("inspected_test", test)]:
                d["model"] = d.prob
                d["rule"] = s["rules"]["rule: age and hours"](d, panel[panel.split == "train"])
                r[split] = prospects(d)
        (out / "partial.json").write_text(json.dumps(report, indent=2))
    joblib.dump(models, out / "models.joblib")
    forecast = pd.read_parquet(dd / "predictions.parquet")
    frames = operating_frames(t, end, forecast)
    report["trade"] = operations.check_trades(
        pd.read_parquet(od / "trades.parquet"), frames["stock"], frames["need"], frames["brands"]
    )
    assert not any(v for k, v in report["trade"].items() if k != "moves")
    allocation = operations.allocation_review(frames["stock"], frames["need"], frames["planned"])
    pd.testing.assert_frame_equal(
        allocation.reset_index(drop=True), pd.read_parquet(od / "allocation.parquet").reset_index(drop=True)
    )
    scores = {"aftermarket": pd.read_parquet(od / "scores_aftermarket.parquet")}
    gates = json.loads((od / "card.json").read_text())["report"]["growth"]["probability_gates"]
    growth = growth_list(scores, gates, {"aftermarket": lambda d: d.parts_net_12m / 4})
    pd.testing.assert_frame_equal(
        growth, pd.read_parquet(od / "growth.parquet").query("kind=='aftermarket'").reset_index(drop=True)
    )
    report.update(allocation=len(allocation), growth=len(growth))
    (out / "checks.json").write_text(json.dumps(report, indent=2, default=int))


def forecasts(src, out):
    from models import explain
    from models.study.report import Page

    if verify(src):
        raise ValueError("untrusted source package")
    a = json.loads((src / "preview_pointer.json").read_text())
    rd, fd, dd, policy = [
        src / "models" / a[k] for k in ("risk_model_id", "forecast_model_id", "demand_model_id", "applicability_id")
    ]
    x = pd.read_parquet(rd / "feature_values.parquet")
    p = pd.read_parquet(rd / "predictions.parquet")
    assert x.prediction_id.equals(p.prediction_id)
    obj = joblib.load(rd / "model.joblib")
    assert obj["clf"].C == 1
    attr = explain.attributions(
        "logistic", obj["pre"], obj["clf"], x, x[p.evaluation_role.str.startswith("train")].reset_index(drop=True)
    )
    g = explain.by_feature(attr).add_prefix("c__")
    stored = pd.read_parquet(rd / "contributions.parquet")
    np.testing.assert_allclose(g, stored[g.columns], atol=1e-12)
    slope, intercept = obj["platt"]
    p["prob"] = 1 / (1 + np.exp(-(slope * attr["margin"] + intercept)))
    np.testing.assert_allclose(p.prob, p.risk_probability, rtol=0, atol=1e-12)
    p["y"] = p.realized_miss
    v = p[p.evaluation_role.str.startswith("validation")]
    ap = m.average_precision_score(v.y, v.prob)
    precision = v.sort_values("prob", ascending=False).groupby("as_of").head(10).y.mean()
    assert ap >= 0.8222309512091888 - 0.01 and precision >= 0.96 - 0.05
    test = p[p.evaluation_role == "test"]
    y, z = test.y, test.prob
    threshold = json.loads((rd / "card.json").read_text())["threshold"]
    risk = dict(
        sha256=sha(rd / "model.joblib"),
        threshold=threshold,
        checked=len(p),
        validation_ap=ap,
        validation_p10=precision,
        period=calibration(test),
        ap=m.average_precision_score(y, z),
        roc=m.roc_auc_score(y, z),
        brier=m.brier_score_loss(y, z),
        logloss=m.log_loss(y, z),
        confusion=m.confusion_matrix(y, z >= threshold).tolist(),
        additivity=explain.additivity_error(attr),
    )
    page = Page()
    page.section("Dealer miss risk · inspected test")
    page.p(json.dumps(risk))
    pr, rec, _ = m.precision_recall_curve(y, z)
    fpr, tpr, _ = m.roc_curve(y, z)
    bins = test.groupby(pd.cut(z, np.linspace(0, 1, 11)), observed=True)[["prob", "y"]].mean()
    for title, u, w in [
        ("Recall vs precision", rec, pr),
        ("False positive vs true positive rate", fpr, tpr),
        ("Predicted vs observed", bins.prob, bins.y),
    ]:
        page.chart(title, [dict(x=list(u), y=list(w), mode="lines+markers")], "risk")
    imp = g.loc[test.index].abs().mean().nlargest(12)
    page.chart("Mean absolute contribution in log odds", [dict(type="bar", x=list(imp.index), y=list(imp))], "risk")
    (out / "risk.html").write_text(page.render("Frozen logistic C=1 · synthetic review only"))
    fc = joblib.load(fd / "model.joblib")
    np.testing.assert_allclose(
        revenue.xgb_forecast(fc["pre"], fc["model"], x), p.forecast_revenue_usd, rtol=0, atol=1e-8
    )
    np.testing.assert_allclose((p.target_usd - p.forecast_revenue_usd).clip(lower=0), p.projected_shortfall_usd)
    d = pd.read_parquet(dd / "predictions.parquet").merge(
        pd.read_parquet(policy / "demand_inputs.parquet"),
        on=["as_of", "territory_id", "product_family", "horizon"],
        validate="1:1",
    )
    assert len(d) == 4935
    np.testing.assert_allclose(demand.predict(joblib.load(dd / "model.joblib"), d), d.forecast_units, rtol=0, atol=1e-8)
    q = d[d.split == "test"]

    def coverage(frame, hit, keys):
        return frame.assign(hit=hit).groupby(keys).hit.agg(["size", "mean"]).reset_index().to_dict("records")

    def metrics(y, point, low, high):
        return dict(
            n=len(y),
            wape=(y - point).abs().sum() / y.sum(),
            mae=(point - y).abs().mean(),
            bias=(point - y).mean(),
            coverage=y.between(low, high).mean(),
        )

    results = dict(
        digests={d.name: sha(d / "model.joblib") for d in (fd, dd, rd)},
        revenue_test=metrics(
            test.realized_revenue_usd, test.forecast_revenue_usd, test.forecast_low_80_usd, test.forecast_high_80_usd
        ),
        demand_test=metrics(q.units, q.forecast_units, q.low_80_units, q.high_80_units),
        risk=risk,
        revenue=coverage(
            test,
            test.realized_revenue_usd.between(test.forecast_low_80_usd, test.forecast_high_80_usd),
            ["territory_id", "size_band"],
        ),
        demand=coverage(
            q, q.units.between(q.low_80_units, q.high_80_units), ["territory_id", "product_family", "horizon"]
        ),
    )
    (out / "forecast.json").write_text(json.dumps(results, indent=2))
    print(risk)


if __name__ == "__main__":
    replay(*map(Path, sys.argv[1:]))
