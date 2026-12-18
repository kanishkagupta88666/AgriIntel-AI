"""Interactive HTML evaluation report built only from saved experiment files.

    python -m models.study.report        -> <data root>/reports/ml_evaluation_v2.html
"""
import html
import json
from pathlib import Path

import numpy as np
import pandas as pd
from plotly.offline import get_plotlyjs

from database import paths
from models import candidate_run
from models.study import catalog
from models.study.classify import study_dir
from models.study.tasks import TASK_NAMES

E = candidate_run.REPORTS


def load(p: Path):
    return json.loads(p.read_text()) if p.exists() else None


def finite(v):
    """NaN and infinity become null: the browser's JSON.parse rejects them."""
    if isinstance(v, dict):
        return {k: finite(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [finite(x) for x in v]
    if isinstance(v, np.generic):
        v = v.item()
    return None if isinstance(v, float) and not np.isfinite(v) else v


class Page:
    def __init__(self):
        self.parts, self.toc, self.n = [], [], 0

    def section(self, title: str):
        k = f"s{len(self.toc) + 1}"
        self.toc.append(f'<li><a href="#{k}">{html.escape(title)}</a></li>')
        self.parts.append(f'<h2 id="{k}">{len(self.toc)}. {html.escape(title)}</h2>')

    def p(self, text: str):
        self.parts.append(f"<p>{html.escape(text)}</p>")

    def table(self, header, rows, task=None):
        cell = lambda v: "" if v is None else f"{v:.4g}" if isinstance(v, float) else str(v)  # noqa: E731
        body = "".join("<tr>" + "".join(f"<td>{html.escape(cell(v))}</td>" for v in r) + "</tr>" for r in rows)
        head = "".join(f"<th>{html.escape(str(h))}</th>" for h in header)
        self.parts.append(f'<div class="f" data-task="{task or ""}"><div class="scroll"><table><tr>{head}</tr>{body}</table></div></div>')

    def chart(self, title, traces, task=None, height=380, **layout):
        self.n += 1
        spec = {"data": traces, "layout": {"title": {"text": title, "font": {"size": 14}}, "height": height, "margin": {"l": 70, "r": 20, "t": 45, "b": 55},
                                           "paper_bgcolor": "rgba(0,0,0,0)", "plot_bgcolor": "rgba(0,0,0,0)", "legend": {"orientation": "h", "y": -0.25}} | layout}
        data = json.dumps(finite(spec), default=str, allow_nan=False).replace("</", "<\\/")
        self.parts.append(f'<div class="f" data-task="{task or ""}"><div class="c" id="c{self.n}"></div><script type="application/json" data-for="c{self.n}">{data}</script></div>')

    def sub(self, task, text):
        self.parts.append(f'<div class="f" data-task="{task}"><h3>{html.escape(text)}</h3></div>')

    def render(self, title) -> str:
        options = "".join(f'<option value="{t}">{t}</option>' for t in TASK_NAMES + ["revenue", "demand"])
        return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title}</title><style>
body{{font:14px/1.45 system-ui,sans-serif;margin:0 auto;max-width:1100px;padding:16px;color:#1c2024}}
table{{border-collapse:collapse;margin:8px 0;font-size:12px}}td,th{{border:1px solid #cfd4da;padding:3px 7px;text-align:left;vertical-align:top}}th{{background:#eef1f4}}
.scroll{{overflow:auto;max-height:420px}}#bar{{position:sticky;top:0;background:#fff;padding:8px 0;border-bottom:1px solid #cfd4da;z-index:5}}h2{{margin-top:36px}}
ul.toc{{columns:2}}</style></head><body><h1>{title}</h1>
<p><b>Synthetic data only.</b> No number here is AGCO or real-market performance. Test results of 2026 windows and seeds 7 and 2026 were inspected before this study: they are not fresh unseen evidence.</p>
<div id="bar">Task filter: <select id="task"><option value="">all tasks</option>{options}</select></div>
<ul class="toc">{''.join(self.toc)}</ul>{''.join(self.parts)}
<script>{get_plotlyjs()}</script><script>
const draw=d=>{{if(d.dataset.done||!d.offsetParent)return;const s=JSON.parse(document.querySelector('script[data-for="'+d.id+'"]').textContent);Plotly.newPlot(d,s.data,s.layout,{{responsive:true,displaylogo:false}});d.dataset.done=1}};
const io=new IntersectionObserver(es=>es.forEach(e=>e.isIntersecting&&draw(e.target)),{{rootMargin:'600px'}});document.querySelectorAll('.c').forEach(d=>{{d.style.minHeight='360px';io.observe(d)}});
document.getElementById('task').onchange=e=>{{const v=e.target.value;document.querySelectorAll('.f').forEach(f=>f.style.display=(!v||!f.dataset.task||f.dataset.task===v)?'':'none');document.querySelectorAll('.c').forEach(d=>{{io.unobserve(d);io.observe(d)}})}};
</script></body></html>"""


def lines(pairs, **kw):
    return [{"type": "scatter", "mode": "lines", "name": n, "x": x, "y": y, **kw} for n, x, y in pairs]


def bars(x, series, horizontal=False):
    return [{"type": "bar", "name": n, **({"y": x, "x": v, "orientation": "h"} if horizontal else {"x": x, "y": v})} for n, v in series]


def build() -> Path:
    sd = study_dir()
    T = {n: load(sd / f"{n}.json") for n in TASK_NAMES}
    missing = [n for n, v in T.items() if v is None]
    if missing:
        raise SystemExit(f"run the study first: missing {missing}")
    F, O = load(sd / "forecast.json"), load(sd / "operations.json")
    ev, rob = load(E / "evidence.json"), load(E / "opportunity_robustness.json")
    disp, extra = load(E / "dispositions.json"), load(E / "subgroups.json") or {}
    pg = Page()

    pg.section("Executive summary")
    pg.table(["capability", "disposition", "champion", "challenger", "evidence", "reason"], disp["rows"])
    pg.section("Research questions and business objectives")
    pg.table(catalog.COLUMNS, catalog.TASKS)
    pg.section("Dataset and feature profiles")
    for n, r in T.items():
        p = r["profile"]
        pg.table([n, "train", "validation", "test"], [[k, p[k]["train"], p[k]["validation"], p[k]["test"]] for k in ("rows", "positives", "prevalence", "entities", "origins")], n)
        miss = sorted(p["missing_share_train"].items(), key=lambda kv: -kv[1])[:10]
        pg.table(["feature (train)", "missing share", "skew", "share beyond 5 MAD"],
                 [[c, m, p["skew_train"].get(c), p["outlier_share_train_beyond_5_mad"].get(c)] for c, m in miss] or
                 [[c, 0.0, p["skew_train"][c], p["outlier_share_train_beyond_5_mad"].get(c)] for c in list(p["skew_train"])[:10]], n)
        pairs = r["explainability"]["highly_correlated_pairs"]
        pg.table(["correlated features (|r| > 0.8)", "", "|r|"], [[c["a"], c["b"], c["abs_corr"]] for c in pairs] or [["none above 0.8", "", None]], n)
    pg.p(f"Dealer x family monthly demand: {F['dealer_family_sparse']['series']} series, {F['dealer_family_sparse']['zero_share']:.0%} zero months.")
    pg.section("Label distributions")
    pg.chart("Positive share by split", bars(TASK_NAMES, [(s, [T[n]["profile"]["prevalence"][s] for n in TASK_NAMES]) for s in ("train", "validation", "test")]))
    pg.section("Chronological split")
    pg.chart("Outcome windows: train 2022-2024, validation 2025, test 2026; crossing windows purged",
             [{"type": "bar", "orientation": "h", "name": s, "y": ["all tasks"], "x": [d], "base": b} for s, b, d in
              (("train", "2022-01-01", 1095 * 864e5), ("validation", "2025-01-01", 365 * 864e5), ("test", "2026-01-01", 304 * 864e5))], height=200, barmode="stack", xaxis={"type": "date"})

    pg.section("Model suitability")
    pg.table(["family", "why it is or is not a candidate"], [
        ["dummy / rules", "the bar every learned model must clear; transparent"], ["logistic regression", "near-linear, small dealer panel, calibrated by construction"],
        ["decision tree", "interpretable interactions; unstable"], ["random forest / boosting", "non-linear interactions, large customer panels, missing values"],
        ["hist gradient boosting", "stands in for LightGBM (not in the lock file)"], ["SARIMA", "not run: statsmodels not in the lock file; 58 monthly points per series"],
        ["survival analysis", "not run: no survival library in the lock file; quarterly fixed-horizon panel used instead"],
        ["Croston / SBA", "intermittent demand"], ["Poisson / Tweedie", "counts with many zeros"]])

    pg.section("Candidate algorithm comparisons")
    for n, r in T.items():
        names = list(r["results"])
        pg.sub(n, f"{n}: champion {r['champion']}, challenger {r['challenger']} (highest validation: {r['best_validation']})")
        pg.chart(f"{n}: PR-AUC (average precision)", bars(names, [("validation", [r["results"][m]["validation_pr_auc"] for m in names]), ("test (inspected)", [r["results"][m]["test"]["pr_auc"] for m in names])], True), n, yaxis={"automargin": True})
        rows = []
        for m in names:
            x, info = r["results"][m], r["models"].get(m, {})
            k = x["ranking"][str(r["review_capacity_k"])]
            rows.append([m, x["validation_pr_auc"], x["test"]["pr_auc"], x["test"]["roc_auc"], x["test"]["brier"], x["test"]["log_loss"], x["test"]["ece"],
                         k["precision"], k["recall"], k["lift"], k["ndcg"], k["map"], info.get("train_pr_auc"), info.get("fit_seconds"), info.get("inference_ms_per_1000_rows"), info.get("artifact_bytes")])
        pg.table(["model", "val AP", "test AP", "ROC", "Brier", "log loss", "ECE", f"P@{r['review_capacity_k']}", "R@K", "lift@K", "NDCG@K", "MAP@K", "train AP", "fit s", "ms/1000", "bytes"], rows, n)
        ci = r["confidence_intervals_test"]
        pg.table(["cluster-bootstrap 95% interval (test)", "estimate", "low", "high"], [[k, v["estimate"], v["lo"], v["hi"]] for k, v in ci.items()], n)
        pg.table(["test ranking at capacity", "K", "precision", "recall", "lift", "NDCG", "MAP", "value captured"],
                 [[r["champion"], k, v["precision"], v["recall"], v["lift"], v["ndcg"], v["map"], v.get("value_captured")] for k, v in r["results"][r["champion"]]["ranking"].items()], n)

    pg.section("Hyperparameter experiments")
    for n, r in T.items():
        pg.table(["family", "parameters", "time-CV AP inside train", "sd", "folds", "seconds", "selected"],
                 [[f, json.dumps(t["params"]), t["cv_pr_auc"], t["cv_sd"], t["folds"], t["seconds"], "yes" if t["params"] == m["params"] else ""] for f, m in r["models"].items() for t in m["trials"]], n)

    pg.section("Confusion matrices")
    for n, r in T.items():
        for m, ths in r["test_at_validation_thresholds"].items():
            t = ths["f1_optimal"]
            pg.chart(f"{n}: {m}, test, F1 threshold chosen on validation", [{"type": "heatmap", "z": [[t["tn"], t["fp"]], [t["fn"], t["tp"]]], "x": ["predicted no", "predicted yes"],
                     "y": ["actual no", "actual yes"], "text": [[t["tn"], t["fp"]], [t["fn"], t["tp"]]], "texttemplate": "%{text}", "colorscale": "Blues", "showscale": False}], n, height=280)
    for title, key, x, y in (("ROC curves", "roc", "fpr", "tpr"), ("Precision-recall curves", "pr", "recall", "precision")):
        pg.section(title)
        for n, r in T.items():
            pg.chart(f"{n}: {title} (test)", lines([(m, c[key][x], c[key][y]) for m, c in r["curves"].items()]), n, xaxis={"title": {"text": x}}, yaxis={"title": {"text": y}})

    pg.section("Calibration")
    for n, r in T.items():
        pg.chart(f"{n}: reliability on test", lines([(m, [b["mean_predicted"] for b in c["reliability"]], [b["observed"] for b in c["reliability"]]) for m, c in r["curves"].items()]
                 + [("perfect", [0, 1], [0, 1])]), n, xaxis={"title": {"text": "mean predicted"}}, yaxis={"title": {"text": "observed"}})
        pg.table(["model", "method chosen on validation", "OOF method", "Brier", "log loss", "ECE"],
                 [[m, c["chosen"], h, v["brier"], v["log_loss"], v["ece"]] for m, c in r["calibration"].items() for h, v in c["out_of_fold_validation"].items()], n)
        pg.table(["test", "raw Brier", "calibrated Brier", "raw log loss", "calibrated log loss", "raw ECE", "calibrated ECE"],
                 [[m, x["test_raw_probability"]["brier"], x["test"]["brier"], x["test_raw_probability"]["log_loss"], x["test"]["log_loss"], x["test_raw_probability"]["ece"], x["test"]["ece"]]
                  for m, x in r["results"].items() if x.get("test_raw_probability")], n)

    pg.section("Threshold trade-offs")
    for n, r in T.items():
        for m, t in r["thresholds_validation"].items():
            c = t["curve"]
            pg.chart(f"{n}: {m}, validation", lines([(k, [x["threshold"] for x in c], [x[k] for x in c]) for k in ("precision", "recall", "flagged_share")]), n, xaxis={"title": {"text": "threshold"}})
            pg.chart(f"{n}: {m}, net-benefit proxy (validation)", lines([(k, [x["threshold"] for x in c], [max(x[k], -0.2) for x in c]) for k in ("net_benefit", "net_benefit_flag_all")]), n, height=280)
            pg.table(["threshold rule (set on validation)", "threshold", "test accuracy", "balanced", "precision", "recall", "F1", "F2", "specificity", "FPR", "FNR", "TP", "FP", "FN", "TN"],
                     [[k] + [v[x] for x in ("threshold", "accuracy", "balanced_accuracy", "precision", "recall", "f1", "f2", "specificity", "fpr", "fnr", "tp", "fp", "fn", "tn")]
                      for k, v in r["test_at_validation_thresholds"][m].items()], n)

    pg.section("Lift and cumulative gains")
    for n, r in T.items():
        pg.chart(f"{n}: cumulative gains (test)", lines([(m, [g["share_contacted"] for g in c["gains"]], [g["share_of_positives"] for g in c["gains"]]) for m, c in r["curves"].items()]), n)
        pg.chart(f"{n}: lift by share contacted (test)", lines([(m, [g["share_contacted"] for g in c["gains"]], [g["share_of_positives"] / g["share_contacted"] for g in c["gains"]]) for m, c in r["curves"].items()]), n, height=280)
    pg.section("Learning curves")
    for n, r in T.items():
        c = r["learning_curve"]
        pg.chart(f"{n}: {r['ablation']['family']} learning curve", lines([(k, [x["train_rows"] for x in c], [x[k] for x in c]) for k in ("train_pr_auc", "validation_pr_auc")]), n, xaxis={"title": {"text": "training rows"}})

    rv = pd.read_parquet(sd / "revenue_test_predictions.parquet")
    dm = pd.read_parquet(sd / "demand_test_predictions.parquet")
    g = rv.groupby("as_of")[["y", "p", "low", "high"]].sum()
    d = dm[dm.horizon == 1].assign(month=lambda x: (pd.to_datetime(x.as_of) + pd.offsets.MonthEnd(1)).dt.strftime("%Y-%m")).groupby("month")[["y", "p"]].sum()
    pg.section("Actual versus forecast")
    pg.chart("Dealer retail revenue, sum over dealers, next 3 months (test origins)", lines([("actual", [str(i)[:10] for i in g.index], g.y.tolist()), ("forecast", [str(i)[:10] for i in g.index], g.p.tolist())]), "revenue")
    pg.chart("Unit demand one month ahead, all territories and families (test)", lines([("actual", list(d.index), d.y.tolist()), ("forecast", list(d.index), d.p.tolist())]), "demand")
    for k in ("revenue", "demand"):
        res = F[k]["results"]
        cols = ["mae", "median_ae", "rmse", "wape", "smape", "mase", "r2", "mean_error", "aggregate_bias", "coverage_80", "mean_width", "pinball_q10", "pinball_q90"]
        pg.table([f"{k}: model", "split", *cols], [[m, s, *[res[m][s][c] for c in cols]] for m in res for s in ("validation", "test")], k)
    pg.table(["revenue target measure (test)", "value"], list(F["revenue"]["target_errors_test"].items()), "revenue")
    pg.table(["dealer x family method", "split", "WAPE", "MAE", "RMSE"], [[m, s, v["wape"], v["mae"], v["rmse"]] for s in ("validation", "test") for m, v in F["dealer_family_sparse"][s].items()], "demand")

    pg.section("Forecast uncertainty intervals")
    one = rv[rv.dealer_id == rv.dealer_id.iloc[0]].sort_values("as_of")
    x = [str(i)[:10] for i in one.as_of]
    pg.chart(f"Revenue 80% interval, one dealer ({one.dealer_id.iloc[0]})", lines([("low", x, one.low.tolist()), ("high", x, one.high.tolist()), ("forecast", x, one.p.tolist()), ("actual", x, one.y.tolist())]), "revenue")
    pg.p("Intervals are empirical validation residual quantiles. Coverage is reported above; they are not a validated predictive distribution.")
    pg.section("Residual diagnostics")
    for k, f in (("revenue", rv), ("demand", dm)):
        s = f.sample(min(len(f), 1500), random_state=0)
        pg.chart(f"{k}: residual vs forecast (test)", [{"type": "scatter", "mode": "markers", "x": s.p.tolist(), "y": (s.p - s.y).tolist(), "marker": {"size": 4, "opacity": 0.5}}], k, xaxis={"title": {"text": "forecast"}})
        pg.chart(f"{k}: residual distribution (test)", [{"type": "histogram", "x": (f.p - f.y).tolist(), "nbinsx": 60}], k, height=280)

    pg.section("Feature importance")
    for n, r in T.items():
        x = r["explainability"]
        imp = x["permutation_importance_validation"]
        pg.chart(f"{n}: permutation importance on validation ({x['model']}); AP drop", bars(list(imp)[::-1], [("drop", [imp[k][0] for k in imp][::-1])], True), n, yaxis={"automargin": True})
    pg.section("SHAP")
    for n, r in T.items():
        x = r["explainability"]
        pg.sub(n, f"{n}: {x['model']}, scale {x['scale']}, additivity max error {x['additivity_max_error']:.2g}. {x['note'] or ''} Associations in the model, not causes.")
        pg.chart(f"{n}: mean |SHAP| (summary)", bars(list(x["shap_mean_abs"])[::-1], [("mean |SHAP|", list(x["shap_mean_abs"].values())[::-1])], True), n, yaxis={"automargin": True})
        rng = np.random.default_rng(0)
        pg.chart(f"{n}: beeswarm (colour = feature value percentile)", [{"type": "scattergl", "mode": "markers", "name": c, "showlegend": False, "x": v["shap"],
                 "y": (i + rng.uniform(-0.3, 0.3, len(v["shap"]))).tolist(), "marker": {"size": 3, "color": v["value_pct"], "colorscale": "Viridis"}} for i, (c, v) in enumerate(x["beeswarm"].items())],
                 n, yaxis={"tickvals": list(range(len(x["beeswarm"]))), "ticktext": list(x["beeswarm"]), "automargin": True, "autorange": "reversed"})
        for c, v in list(x["beeswarm"].items())[:3]:
            pg.chart(f"{n}: dependence on {c}", [{"type": "scatter", "mode": "markers", "x": v["value"], "y": v["shap"], "marker": {"size": 3}}], n, height=260, xaxis={"title": {"text": c}})
        for case in x["local_cases"]:
            names = ["base", *case["contributions"], "all other"]
            vals = [case["base"], *case["contributions"].values(), case["other"]]
            pg.chart(f"{n}: {case['case']}: p={case['probability']:.3g}, actual={case['actual']} ({', '.join(case['id'].values())})",
                     [{"type": "waterfall", "x": names, "y": vals, "measure": ["absolute"] + ["relative"] * (len(vals) - 1)}], n, height=300)

    pg.section("Feature-group ablations")
    for n, r in T.items():
        a = r["ablation"]
        keys = ["all features", *a["cumulative"], *[f"without {k}" for k in a["leave_one_out"]]]
        vals = [a["all_features"], *a["cumulative"].values(), *a["leave_one_out"].values()]
        pg.chart(f"{n}: {a['family']}, validation AP", bars(keys[::-1], [("AP", vals[::-1])], True), n, yaxis={"automargin": True})
    pg.p("F6 public macro features: blocked, the approved candidate holds no eligible public observations.")

    pg.section("Subgroup performance")
    for n, r in T.items():
        rows = [s for s in r["segments_test"] if s["segment"] != "as_of"] + extra.get(n, [])
        pg.table(["segment", "value", "n", "positives", "prevalence", "AP", "ROC", "ECE", "mean predicted"],
                 [[s["segment"], s["value"], s["n"], s["positives"], s["prevalence"], s.get("pr_auc"), s.get("roc_auc"), s.get("ece"), s.get("mean_predicted")] for s in rows], n)
        have = [s for s in rows if "pr_auc" in s]
        pg.chart(f"{n}: AP minus prevalence by subgroup", [{"type": "heatmap", "z": [[s["pr_auc"] - s["prevalence"] for s in have]], "x": [f"{s['segment']}={s['value']}" for s in have], "y": [n], "colorscale": "Blues"}], n, height=260)
    for k in ("revenue", "demand"):
        pg.table([f"{k} segment", "value", "n", "WAPE", "MAE", "bias", "MASE"], [[s["segment"], s["value"], s["n"], s["wape"], s["mae"], s["aggregate_bias"], s["mase"]] for s in F[k]["segments_test"]], k)

    for n, r in load(E / "drift.json").items():
        pg.table([f"{n}: drift, train to test", "PSI", "test share outside train range"], [[x["feature"], x["psi"], x["test_share_outside_train_range"]] for x in r["features"][:10]], n)
        pg.p(f"{n}: {r['rows_with_any_value_outside_train_range']:.1%} of test rows have some value outside the training range.")

    for task, v in load(E / "applicability.json").items():
        pg.table([f"{task}: applicability", "rows", "statuses", "actions", "covered share"], [[s, v[s]["rows"], json.dumps(v[s]["status"]), json.dumps(v[s]["action"]), v[s]["covered_share"]] for s in v if s in ("validation", "test", "inference")], task)

    pg.section("Temporal and seed robustness")
    for n, r in T.items():
        rows = [s for s in r["segments_test"] if s["segment"] == "as_of" and "pr_auc" in s]
        pg.chart(f"{n}: champion by test origin", lines([(k, [s["value"] for s in rows], [s[k] for s in rows]) for k in ("pr_auc", "prevalence", "ece")]), n, height=300)
    seeds = [[task, seed, json.dumps(v.get(task))] for seed, v in rob["seeds"].items() for task in ("replacement", "aftermarket", "ptx", "conversion", "winback") if task in v]
    pg.table(["task", "seed", "frozen served model on an inspected seed"], seeds)
    pg.table(["seed", "risk AP", "risk Brier", "revenue WAPE", "naive WAPE", "demand WAPE", "demand coverage"],
             [[s, v["risk"]["pr_auc"], v["risk"]["brier"], v["revenue"]["wape"], v["revenue"]["seasonal_naive_wape"], v["demand"]["wape"], v["demand"]["coverage_80"]] for s, v in ev["robustness"].items()])
    pg.p("Blocked, needing authorised new stress datasets: interest-rate shock, supply constraint, weak demand, boom and downturn, new product launch and missing-public-observation scenarios for the models.")

    an = O["anomaly"]
    pg.section("Anomaly detection")
    ex = an["timeline_example"]
    pg.chart(f"Lead count, dealer {ex['dealer_id']} (seed {ex['seed']}); injected demand months {', '.join(ex['injected_demand_months'])}", lines([("leads", ex["months"], ex["leads"])]))
    pg.table(["detector", "alerts/month", "precision", "recall", "F1", "false alerts per dealer-month", "median lead months"],
             [[n, b, v[b]["event_precision"], v[b]["event_recall"], v[b]["event_f1"], v[b]["false_alerts_per_dealer_month"], v[b]["median_lead_months_before_demand"]]
              for n, v in an["detectors"].items() for b in ("0.25", "0.5", "1.0")])
    pg.p(f"{an['role']}. Confirmation: {an['confirmation']}.")

    pg.section("Ranking and optimisation comparisons")
    for split in ("validation", "test"):
        r = O["ranking"][split]
        pg.table([f"{split}: dealer ranking", "capture@3", "capture@10", "capture@20", "precision@10", "NDCG@10", "top-10 stability"],
                 [[n, v["top3"]["shortfall_capture"], v["top10"]["shortfall_capture"], v["top20"]["shortfall_capture"], v["top10"]["precision"], v["top10"]["ndcg"], v["top10_stability_jaccard"]] for n, v in r.items() if n != "origins"])
    m = O["optimisation"]["methods"]
    pg.chart("Trade optimisation objective (assumption-based USD)", bars(list(m), [("objective", [v["objective_usd"] for v in m.values()])]))
    pg.table(["method", "objective", "moves", "violations", "seconds", "gap to MILP"], [[n, v["objective_usd"], v["moves"], v["constraint_violations"], v["seconds"], v["gap_to_milp"]] for n, v in m.items()])
    s = O["optimisation"]["sensitivity"]
    pg.chart("Sensitivity of the trade benefit to assumptions", bars(list(s), [("benefit", [v["benefit_usd"] for v in s.values()])]))
    sc = O["scenarios"]
    pg.chart("Scenario revenue by price change (lines: rate change in points); hypothetical",
             lines([(f"rate {q:+}", [g["price_change_pct"] for g in sc["grid"] if g["rate_change_points"] == q], [g["scenario_revenue_usd"] for g in sc["grid"] if g["rate_change_points"] == q]) for q in (-3, -1.5, 0, 1.5, 3)]))
    pg.table(["scenario check", "passed"], list(sc["checks"].items()))
    pg.table(["Monte Carlo (assumed elasticity ranges)", "measure", "p10", "p50", "p90"], [[n, k, v[k]["p10"], v[k]["p50"], v[k]["p90"]] for n, v in sc["monte_carlo"]["scenarios"].items() for k in v])

    pg.section("Runtime, latency and memory")
    pg.table(["task", "study seconds"], [[n, r["seconds"]] for n, r in T.items()])
    pg.table(["service", "cold p50 ms", "cold p95 ms", "warm p50 ms", "warm p95 ms"], [[n, v["cold_p50_ms"], v["cold_p95_ms"], v["warm_p50_ms"], v["warm_p95_ms"]] for n, v in ev["latency"].items() if isinstance(v, dict) and "cold_p50_ms" in v])
    pg.p(f"Peak resident memory of the robustness run: {rob['peak_rss_mb']} MB.")

    pg.section("Commercial error analysis")
    for n, r in T.items():
        t = r["test_at_validation_thresholds"][r["champion"]]["review_capacity"]
        pg.table([f"{n} at review capacity (test)", "value"], [["correct alerts", t["tp"]], ["false alerts", t["fp"]], ["missed cases", t["fn"]], ["precision", t["precision"]], ["recall", t["recall"]]], n)
    worst = rv.assign(err=(rv.p - rv.y).abs()).nlargest(10, "err")
    pg.table(["largest revenue errors: dealer", "origin", "actual", "forecast"], [[a.dealer_id, str(a.as_of)[:10], a.y, a.p] for a in worst.itertuples()], "revenue")
    worst = dm.assign(err=(dm.p - dm.y).abs()).nlargest(10, "err")
    pg.table(["largest demand errors: territory", "family", "origin", "horizon", "actual", "forecast"], [[a.territory_id, a.product_family, str(a.as_of)[:10], a.horizon, a.y, a.p] for a in worst.itertuples()], "demand")

    pg.section("Champion and challenger selections")
    pg.table(["capability", "disposition", "champion", "challenger", "evidence", "reason"], disp["rows"])
    pg.p(disp["rule"])
    pg.section("Rejected models and failed experiments")
    pg.table(["experiment", "outcome"], disp["failed"])
    pg.section("Limitations and readiness decisions")
    pg.table(["limitation or open item"], [[x] for x in disp["limitations"]])
    pg.p("Readiness gate: NOT APPROVED. Only independent review can approve it.")

    out = paths.data_root() / "reports" / "ml_evaluation_v2.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(pg.render("AgriIntel ML evaluation, schema v2 (synthetic data)"))
    print(out, f"{out.stat().st_size / 1e6:.1f} MB, {len(pg.toc)} sections, {pg.n} figures")
    return out


if __name__ == "__main__":
    build()
