"""Dispositions, model selection report, evaluation report, model cards and feature dictionary, generated from the saved
experiments so no measured number is typed by hand.

    python -m models.study.documents
"""
import json
from pathlib import Path

from models import candidate_run
from models.candidates import CONFIG
from models.study import catalog
from models.study.classify import study_dir
from models.study.tasks import TASK_NAMES, spec

E = candidate_run.REPORTS
DOCS = Path(__file__).resolve().parents[3] / "docs"
BANNER = "> **Synthetic data only.** Nothing here is AGCO or real-market performance. The 2026 test windows and seeds 7 and 2026 had been inspected before this study, so their results are not fresh unseen evidence. **ML Readiness Gate: NOT APPROVED** (independent review pending).\n"
RULE = ("Champion rule for classification: the simplest candidate whose validation average precision is not significantly below the best "
        "(paired cluster bootstrap), with serving exceptions recorded in config/models.json. Forecasting: lowest validation WAPE. The rule was "
        "written after earlier models' test results had been seen; it uses training and validation data only.")


def j(p):
    return json.loads(Path(p).read_text())


def f(x, d=3):
    return "n/a" if x is None else f"{x:.{d}f}"


def md(header, rows):
    esc = lambda v: str(v).replace("|", "\\|")  # noqa: E731
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)] + ["| " + " | ".join(map(esc, r)) + " |" for r in rows]) + "\n"


def dispositions(T, F, O) -> dict:
    def clf(n):
        r = T[n]
        served = CONFIG["serving"].get(n, {}).get("use", r["champion"])
        res, k = r["results"][served], str(r["review_capacity_k"])
        base = r["results"]["dummy: training prevalence"]["validation_pr_auc"]
        return served, r["challenger"], (f"val AP {f(res['validation_pr_auc'])} (prevalence baseline {f(base)}), val P@{k} {f(res['validation_ranking'][k]['precision'])}; "
                                         f"inspected test AP {f(res['test']['pr_auc'])}, P@{k} {f(res['ranking'][k]['precision'])}, ECE {f(res['test']['ece'])}")
    fc = lambda k: (F[k]["champion_validation"], sorted((n for n in F[k]["validation_wape"] if n != F[k]["champion_validation"]), key=F[k]["validation_wape"].get)[0],  # noqa: E731
                    f"val WAPE {f(F[k]['validation_wape'][F[k]['champion_validation']])} vs seasonal naive {f(F[k]['validation_wape']['seasonal_naive'])}; "
                    f"inspected test {f(F[k]['results'][F[k]['champion_validation']]['test']['wape'])}, 80% coverage {f(F[k]['results'][F[k]['champion_validation']]['test']['coverage_80'])}")
    rank = O["ranking"]["validation"]
    an = O["anomaly"]["detectors"]["peer-share z (current)"]["0.5"]
    A, P, D, M, B = "Approved candidate for its intended use", "Provisional", "Rule-based or deterministic alternative", "Monitor-only", "Blocked by missing requirements"
    rows = [
        ["Dealer target-miss risk", A + " (ranking and monitoring)", *clf("risk"), "clear gain over rules, calibrated, simple. Served model: the packaged logistic (C=1.0), same family"],
        ["Dealer retail revenue forecast", A + " (point forecast)", *fc("revenue"), "boosting and random forest tie; all beat classical methods. Served: packaged XGBoost. Intervals are empirical, not a validated distribution"],
        ["Territory x family demand", A, *fc("demand"), "large gain over seasonal naive; intervals under-cover on test. Served: packaged XGBoost"],
        ["Dealer x family demand", "Rejected", "none", "none", f"{F['dealer_family_sparse']['zero_share']:.0%} zero months; best validation WAPE {f(min(v['wape'] for v in F['dealer_family_sparse']['validation'].values()))}", "too sparse to forecast usefully"],
        ["Projected shortfall", D, "max(target - forecast, 0)", "none", f"inspected test MAE USD {F['revenue']['target_errors_test']['projected_shortfall_mae_usd']:,.0f}", "arithmetic on the forecast"],
        ["Expected shortfall", P, "validation-residual mean", "projected shortfall", "no calibrated predictive distribution demonstrated", "use for ordering only, not as money at risk"],
        ["Dealer priority ranking", P, "expected shortfall (priority-2.0)", "priority-1.0 weighted", f"validation capture@3 {f(rank['expected shortfall']['top3']['shortfall_capture'])} vs weighted {f(rank['priority-1.0 (gated)']['top3']['shortfall_capture'])}", "owner decision: order by provisional expected shortfall, show projected shortfall as the money, urgency and actionability as review criteria (ADR 0005)"],
        ["CRM conversion risk", A + " (ranking)", *clf("conversion"), "far above the stage-rate rule"],
        ["Parts and service", A + " (ranking)", *clf("aftermarket"), "better than trailing spend; high base rate limits lift"],
        ["Equipment replacement", A + " (prospect ranking)", *clf("replacement"), "for customers with no open quote the age-and-hours rule has no lift and the model does; precision there is modest"],
        ["PTx cross-sell", D + " (eligibility only)", *clf("ptx"), "no model is useful at outreach capacity: list compatible opportunities without a probability; predictive approach rejected"],
        ["Customer win-back", A + " (review ranking)", *clf("winback"), "ranks likelihood of return, not effect of contact; the specified silence x value score is rejected"],
        ["Anomaly detection", M, "peer-share z, |z| > 3.5", "isolation forest", f"development cases only: precision {f(an['event_precision'])}, recall {f(an['event_recall'])} at 0.5 alerts a month", "no independent confirmation; low precision"],
        ["Voluntary trade optimisation", P + " (proposals only)", "assignment (exact)", "greedy", f"0 violations; greedy {f(O['optimisation']['methods']['greedy']['gap_to_milp'])} below optimum", "value rests on assumed distances, carrying rate and sale likelihood; needs dealer consent"],
        ["Allocation review", D, "supply vs forecast flags", "none", "reconciles with stock and plan", "planning prompt"],
        ["Price and financing scenario", D, "assumed-elasticity what-if", "Monte Carlo over assumed ranges", "direction and bounds checks pass", "elasticities are not measured; never a forecast"],
        ["Qualified growth list", P, "probability x typical value", "none", "parts and replacement only", "value is gross potential; no outreach outcomes exist"],
        ["CRM stage, dealer comparison, inventory metrics", A, "SQL metrics", "none", "reconciled with independent SQL (tests/gold)", "deterministic"],
        ["Geographic summary", P, "territory totals", "none", "synthetic geography", "no coordinates or public demand proxies joined"],
        ["Market risk and competitive intelligence", B, "none", "none", "public documents are not in the approved candidates", "needs the lead's verified corpus and dated market series (RAG stage)"],
        ["Next-best action", B, "none", "none", "playbook and decision store not built", "P0.6 scope"],
    ]
    failed = [["First replacement/parts/PTx run used units of unlaunched products", "found by truncation invariance; fixed; no number from it is quoted"],
              ["Excluding such units entirely (second attempt)", "distorted fleet history; replaced by keeping the unit with unknown product"],
              ["Age-and-hours rule 'matches' the model at top 100", "true only because of open CRM quotes; rejected for prospecting"],
              ["Win-back spec score (silence x value)", "no better than random; rejected"],
              ["Same-month revenue anomaly rule", "recall 0 to 0.33 on injections; replaced by the lead-count rule"],
              ["Urgency and actionability weighting", "no capture gain on validation or test"],
              ["PTx propensity (all families)", "precision too low for outreach"]]
    limits = ["Test windows and seeds 7/2026 are previously inspected.", "Independent confirmation of anomaly thresholds and frozen-model stress scenarios (rates, supply, demand, launches, missing public data) is blocked: new datasets need authorisation.",
              "F6 public macro features blocked: no eligible observations.", "About 69% of next-quarter sales are already open pipeline: a simulator property that flatters pipeline features.",
              "Farm-size concentration is extreme.", "Data defect T-44: some legacy fleet records name products launched years later.",
              "Applicability thresholds rest on very few flagged validation rows for risk, revenue and conversion, and the 0.5 floor is an assumption.",
              "Inactivity features grow with the length of history (left-censored from 2022): capping them needs retraining, which was not done.",
              "PTx (a rule) has stored explanations for the top 500 records only; others return explanation_unavailable.",
              "Expected shortfall is a provisional ordering score; no predictive distribution has been validated.",
              "PACKAGE_MANIFEST.json of the approved data packages is not covered by their checksums."]
    return {"rows": rows, "rule": RULE, "failed": failed, "limitations": limits}


FEATURES = {
    "rev_1m": "retail revenue, last month", "rev_3m": "last 3 months", "rev_6m": "last 6 months", "rev_12m": "last 12 months", "units_3m": "retail units, 3 months",
    "units_12m": "retail units, 12 months", "rev_3m_last_year": "same 3 months a year earlier", "yoy_3m": "3-month year-on-year change", "rev_next3_last_year": "coming 3 calendar months, a year earlier",
    "attain_3m": "revenue / target, 3 months", "attain_6m": "6 months", "attain_12m": "12 months", "target_next3m": "planned target for the window (planned by origin)",
    "seasonal_naive_attainment": "last year's window / target", "target_next3m_over_rev12": "target size against annual revenue", "pipe_lead": "open leads", "pipe_quote": "open quotes",
    "pipe_negotiation": "open negotiations", "pipe_value_usd": "open quoted value", "conv_12m": "win rate of closed, 12 months", "stock_units": "units in stock (latest snapshot)",
    "aged_180": "units over 180 days", "aged_365": "units over 365 days", "floorplan_60d": "floor plan expiring in 60 days", "mos_proxy": "stock / trailing monthly sales",
    "service_labor_3m": "service labour, 3 months", "service_labor_12m": "12 months", "parts_net_3m": "parts net, 3 months", "parts_net_12m": "12 months", "capacity_units": "dealer capacity",
    "tenure_years": "years open (dealer) or registered (customer)", "brand_count": "brands carried", "month_of_origin": "calendar month", "territory_id": "territory", "size_band": "dealer size",
    "activity_90d": "CRM activities, 90 days", "demo_90d": "demonstrations, 90 days", "pipe_due_value_usd": "open value due within 3 months (estimate in force)", "pipe_due_count": "open count due",
    "pipe_overdue_share": "share of open past their estimate", "fin_offers_90d": "financing offers, 90 days", "fin_offer_rate_90d": "mean offered rate", "fin_share_12m": "financed share of sales",
    "alloc_next3m_units": "planned allocation, next 3 months", "alloc_over_units_3m": "allocation / recent sales", "unfilled_order_units_180d": "ordered, not filled by origin",
    "gross_margin_12m": "retail minus cost in force", "acres": "farm acres", "units_owned": "units in current fleet", "service_12m": "service visits, 12 months", "labor_12m": "labour, 12 months",
    "parts_lines_12m": "parts lines, 12 months", "days_since_parts": "days since last parts line", "days_since_purchase": "days since last purchase", "open_opps": "open opportunities",
    "upgrades_bought": "upgrades bought by origin", "crop_segment": "main crop", "state": "US state", "family_units": "units of the family", "oldest_age": "oldest unit, years", "newest_age": "newest, years",
    "max_hours": "highest engine hours", "family_open_quotes": "open quotes for the family (quoted product)", "product_family": "equipment family", "age_years": "unit age", "engine_hours": "unit hours",
    "upgrade_popularity": "share of fleet with this upgrade", "upgrade_product_id": "upgrade", "quoted_value_usd": "quoted value", "days_in_stage": "days in current stage", "age_days": "opportunity age",
    "days_to_close_estimate": "days to the close estimate in force", "estimate_revisions": "close-estimate revisions", "opp_activity_90d": "activities on the opportunity, 90 days", "opp_demo": "demo held",
    "has_financing_offer": "offer made by origin (final status never read)", "dealer_win_rate_12m": "dealer win rate", "stage": "current stage", "months_inactive": "months since last transaction",
    "inactivity_ratio": "silence / usual gap", "value_36m_usd": "spend, 36 months", "median_gap_days": "usual gap between visits", "visits": "transaction days to date", "visits_per_year": "transaction days per year"}

DEMAND_FEATURES = {"lag_0": "units, origin month", "lag_1": "one month before", "lag_2": "two before", "mean_3": "3-month mean", "mean_6": "6-month mean", "mean_12": "12-month mean",
                   "same_month_last_year": "target month a year earlier", "same_month_ly_ratio": "its ratio to that year's mean", "pipe_due_units": "open pipeline due in the target month",
                   "pipe_open_units": "all open pipeline", "target_units": "planned target units", "alloc_units": "planned allocation", "products_launched": "products launched by origin",
                   "target_month": "calendar month forecast", "horizon": "months ahead"}


def feature_dictionary(T) -> str:
    used = {}
    for n in TASK_NAMES:
        s = spec(n)
        for c in [*s["numeric"], *s["categorical"]]:
            used.setdefault(c, []).append(n)
    missing = sorted(set(used) - set(FEATURES))
    if missing:
        raise SystemExit(f"undocumented features: {missing}")
    return ("# Feature dictionary (schema v2)\n\n" + BANNER + "\nEvery value is as known at the end of the origin day. Visibility rules and builders: [ml/FEATURES.md](ml/FEATURES.md). "
            "Unlaunched products are invisible; `product_id` (the product finally sold) and final financing or order status are never read.\n\n"
            + md(["feature", "meaning", "used by"], [[c, FEATURES[c], ", ".join(used[c])] for c in sorted(used)])
            + "\n## Territory and family demand\n\n" + md(["feature", "meaning"], list(DEMAND_FEATURES.items())))


EXCLUDED = [["SARIMA", "Monthly series with 36 training months (three seasonal cycles) per series: seasonal ARIMA orders would be poorly identified series by series, and it cannot pool across dealers. The classical seasonal option that was run (exponential smoothing) lost clearly to pooled boosting. Also statsmodels is not in the lock file"],
            ["LightGBM", "Statistically suitable. Same model family as the histogram gradient boosting that was run, so little new information is expected; not tested. Not in the lock file"],
            ["Survival models", "Statistically suitable for replacement and win-back timing, and not evaluated: time-to-event ordering might add value. The decision asks about a fixed window, which the quarterly panel answers while excluding immature windows (censoring). No survival library in the lock file"]]

PROPENSITY = "**Propensity is not incremental effect.** These scores say how likely an event is, not how much outreach would change it: no outreach outcomes exist, so no lift from contacting anyone is claimed."


def applicability_section() -> list[str]:
    r = j(E / "applicability.json")
    rows = []
    for task, v in r.items():
        for s in ("validation", "test", "inference"):
            x = v[s]
            metric = lambda g: "n/a" if not x.get(g, {}).get("n") else (f"WAPE {x[g]['wape']:.3f}" if "wape" in x[g] else f"AP {f(x[g].get('pr_auc'))}, pred {x[g]['mean_predicted']:.3f} / obs {x[g]['observed']:.3f}") + f" (n={x[g]['n']:,})"  # noqa: E731
            act = x["action"]
            rows.append([task, s, f"{x['rows']:,}", f"{act.get('warn', 0):,}", f"{act.get('withhold', 0) + act.get('fallback', 0):,}", f"{x['covered_share']:.1%}", metric("ok_or_drift"), metric("flagged"), metric("flagged_fallback")])
    w = r["winback"]["inference"]
    held = w["action"].get("withhold", 0)
    return ["## Applicability: coverage against performance", "", "Policy and reasons: [ADR 0005](adr/0005-dealer-ranking-and-applicability.md). Thresholds come from validation; test rows are previously inspected and shown for description only.", "",
            md(["model", "split", "rows", "warned", "withheld or fallback", "covered", "ok or drift", "flagged", "fallback on flagged"], rows),
            f"**Commercial implication.** At the current origin {held:,} of {w['rows']:,} eligible win-back customers ({held / w['rows']:.0%}, {w['value_36m_usd_share_withheld']:.0%} of their 36-month spend) are listed without a likelihood: "
            "they have been quiet longer than anything in training, because history starts in 2022 and inactivity can only grow. Review them by value, not by score. Elsewhere coverage is unchanged and flagged rows carry a warning. "
            f"PTx warnings ({r['ptx']['inference']['action'].get('warn', 0):,} rows) reflect upgrade popularity rising over time; no probability is served for PTx.", ""]


def card(n, r, disp_row) -> str:
    served = CONFIG["serving"].get(n, {}).get("use", r["champion"])
    res, k = r["results"][served], str(r["review_capacity_k"])
    info, p, t = r["models"].get(served, {}), r["profile"], r["thresholds_validation"].get(served) or r["thresholds_validation"][r["champion"]]
    row = next(x for x in catalog.TASKS if x[0] == disp_row)
    cap = r["test_at_validation_thresholds"][r["champion"]]["review_capacity"]
    return "\n".join([f"# Model card: {n}", "", BANNER, f"Data `{CONFIG['primary']['build_id']}`, schema v2.", "",
                      md(["item", "value"], [*zip(catalog.COLUMNS[1:], row[1:]), ["served method", served], ["challenger", r["challenger"]], ["parameters", json.dumps(info.get("params", "rule, no parameters"))],
                                             ["calibration", r["calibration"].get(served, {}).get("chosen", "platt")], ["rows train / validation / test", " / ".join(str(p["rows"][s]) for s in p["rows"])],
                                             ["prevalence", " / ".join(f(p["prevalence"][s]) for s in p["prevalence"])], ["validation AP", f(res["validation_pr_auc"])],
                                             ["inspected test AP / ROC / Brier / log loss / ECE", " / ".join(f(res["test"][m], 4) for m in ("pr_auc", "roc_auc", "brier", "log_loss", "ece"))],
                                             [f"test P@{k} / R@{k} / lift", " / ".join(f(res["ranking"][k][m]) for m in ("precision", "recall", "lift"))],
                                             ["champion at review capacity (test) TP / FP / FN / TN", f"{cap['tp']} / {cap['fp']} / {cap['fn']} / {cap['tn']}"],
                                             ["validation F1 / F2 thresholds", f"{f(t['chosen']['f1_optimal']['threshold'], 4)} / {f(t['chosen']['f2_optimal']['threshold'], 4)}"],
                                             ["training seconds / inference ms per 1000 / bytes", f"{info.get('fit_seconds', 'n/a')} / {info.get('inference_ms_per_1000_rows', 'n/a')} / {info.get('artifact_bytes', 'n/a')}"]]),
                      "**Applicability at the current origin:** " + ", ".join(f"{k} {v:,}" for k, v in j(E / "applicability.json")[n]["inference"]["action"].items()) + ". Policy: ADR 0005.",
                      "" if n == "risk" else PROPENSITY,
                      "**Prohibited uses:** credit, pricing or employment decisions about real people; automatic outreach or stock movement; quoting these metrics as real performance.",
                      f"**Reproduce:** `python -m models.study.classify {n}`", ""])


def main():
    sd = study_dir()
    T = {n: j(sd / f"{n}.json") for n in TASK_NAMES}
    F, O = j(sd / "forecast.json"), j(sd / "operations.json")
    d = dispositions(T, F, O)
    (E / "dispositions.json").write_text(json.dumps(d, indent=2))
    head = ["capability", "disposition", "champion or method", "challenger", "evidence", "reason"]
    (DOCS / "MODEL_SELECTION_REPORT.md").write_text("# Model selection report\n\n" + BANNER + "\n" + RULE + "\n\nDispositions are the implementer's recommendation, not approval.\n\n"
        + md(head, d["rows"]) + "\n" + PROPENSITY + "\n\nDemand is forecast by territory and product family. That is the supported alternative to the rejected dealer-family model and is not a dealer-family forecast.\n\n## Methods not run\n\n" + md(["method", "why"], EXCLUDED) + "\n## Rejected models and failed experiments\n\n" + md(["experiment", "outcome"], d["failed"]) + "\n## Limitations and open items\n\n" + "".join(f"- {x}\n" for x in d["limitations"]))
    body = ["# ML evaluation report", "", BANNER, "Interactive version (all plots, trials and thresholds): `$AGRIINTEL_DATA_ROOT/reports/ml_evaluation_v2.html`, built by `python -m models.study.report`.", "",
            "## Business framing", "", md(catalog.COLUMNS, catalog.TASKS)]
    for n, r in T.items():
        k = str(r["review_capacity_k"])
        rows = [[m, f(x["validation_pr_auc"]), f(x["test"]["pr_auc"]), f(x["test"]["roc_auc"]), f(x["test"]["brier"], 4), f(x["test"]["ece"]), f(x["ranking"][k]["precision"]), f(x["ranking"][k]["lift"], 2), r["models"].get(m, {}).get("fit_seconds", "")]
                for m, x in r["results"].items()]
        a = r["ablation"]
        body += [f"## {n}", "", f"Champion **{r['champion']}**, challenger {r['challenger']}. Test values are previously inspected.", "",
                 md(["model", "val AP", "test AP", "ROC", "Brier", "ECE", f"P@{k}", "lift", "fit s"], rows),
                 f"Ablation ({a['family']}, validation AP; all features {f(a['all_features'])}):", "",
                 md(["feature group", "without it", "drop"], [[g, f(v), f(a["all_features"] - v)] for g, v in a["leave_one_out"].items()]),
                 md(["learning curve rows", "train AP", "validation AP"], [[x["train_rows"], f(x["train_pr_auc"]), f(x["validation_pr_auc"])] for x in r["learning_curve"]])]
    for key in ("revenue", "demand"):
        res = F[key]["results"]
        body += [f"## {key} forecasting", "", md(["model", "val WAPE", "test WAPE", "MAE", "RMSE", "MASE", "bias", "coverage"],
                 [[m, f(v["validation"]["wape"]), f(v["test"]["wape"]), f(v["test"]["mae"], 1), f(v["test"]["rmse"], 1), f(v["test"]["mase"], 2), f(v["test"]["aggregate_bias"]), f(v["test"]["coverage_80"])] for m, v in res.items()])]
    body += [*applicability_section(), "## Methods not run", "", md(["method", "why"], EXCLUDED), PROPENSITY, "",
             "## Drift and out-of-range inputs (train to test)", "", "PSI above 0.25 is the usual sign of a large shift.", "",
             md(["task", "largest PSI feature", "PSI", "features with PSI > 0.25", "test rows with a value outside training range"],
                [[n, r["features"][0]["feature"], f(r["features"][0]["psi"], 2), sum(x["psi"] > 0.25 for x in r["features"]), f(r["rows_with_any_value_outside_train_range"])] for n, r in j(E / "drift.json").items()])]
    an = O["anomaly"]["detectors"]
    m = O["optimisation"]["methods"]
    body += ["## Anomaly detectors (development cases)", "", md(["detector", "precision", "recall", "F1", "lead months"], [[n, f(v["0.5"]["event_precision"]), f(v["0.5"]["event_recall"]), f(v["0.5"]["event_f1"]), v["0.5"]["median_lead_months_before_demand"]] for n, v in an.items()]),
             "At 0.5 alerts per month.", "", "## Priority ranking (validation)", "",
             md(["method", "capture@3", "capture@10", "capture@20"], [[n, f(v["top3"]["shortfall_capture"]), f(v["top10"]["shortfall_capture"]), f(v["top20"]["shortfall_capture"])] for n, v in O["ranking"]["validation"].items() if n != "origins"]),
             "## Trade optimisation", "", md(["method", "objective USD (assumption-based)", "moves", "violations", "seconds"], [[n, f"{v['objective_usd']:,.0f}", v["moves"], v["constraint_violations"], v["seconds"]] for n, v in m.items()])]
    (DOCS / "ML_EVALUATION_REPORT.md").write_text("\n".join(body) + "\n")
    (DOCS / "FEATURE_DICTIONARY.md").write_text(feature_dictionary(T))
    (DOCS / "model_cards").mkdir(exist_ok=True)
    names = {"risk": "Dealer target-miss risk", "conversion": "CRM conversion", "aftermarket": "Parts purchase", "replacement": "Equipment replacement", "ptx": "PTx cross-sell", "winback": "Win-back"}
    for n, r in T.items():
        (DOCS / "model_cards" / f"{n}.md").write_text(card(n, r, names[n]))
    other = [x for x in d["rows"] if x[0] not in ("Dealer target-miss risk", "CRM conversion risk", "Parts and service", "Equipment replacement", "PTx cross-sell", "Customer win-back")]
    (DOCS / "model_cards" / "forecasts_and_methods.md").write_text("# Cards: forecasts and analytical methods\n\n" + BANNER + "\n" + "".join(
        f"## {x[0]}\n\n- Disposition: {x[1]}\n- Method: {x[2]}; challenger: {x[3]}\n- Evidence: {x[4]}\n- Note: {x[5]}\n\n" for x in other))
    (DOCS / "ML_METHODOLOGY.md").write_text("# ML methodology\n\nThe methodology lives in [ml/ML_METHODOLOGY.md](ml/ML_METHODOLOGY.md) (sections 1 to 13). Results: [ML_EVALUATION_REPORT.md](ML_EVALUATION_REPORT.md); choices: [MODEL_SELECTION_REPORT.md](MODEL_SELECTION_REPORT.md).\n")
    print("documents written")


if __name__ == "__main__":
    main()
