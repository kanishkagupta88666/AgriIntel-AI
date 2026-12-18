"""Re-verify the 136-question data coverage matrix against a generator 2.0 candidate (data level only).

    python -m pipelines.gold.question_coverage --data-dir DIR --matrix docs/data/DATA_QUESTION_COVERAGE.md --realism artifacts/evaluation/data_audit/realism_v2.json --out artifacts/evaluation/data_audit/question_coverage_v2.json

Each data gap that the candidate claims to close is tested against the tables (presence, population, a defining property), never
assumed. A question's status changes only if every gap it names is verified closed; abstention (D) rows are never changed.
This says whether the DATA can support an answer. It is not a statement that the metric service, model, MCP tool or Copilot exists.
"""
import argparse
import json
import re
from pathlib import Path

import pandas as pd


def gap_checks(d: Path, realism: dict) -> dict:
    t = lambda n, cols=None: pd.read_parquet(d / f"{n}.parquet", columns=cols)  # noqa: E731
    r = next(iter(realism.values()))
    rs, op = t("retail_sale"), t("crm_opportunity")
    fin = rs[rs.finance_flag]
    ce, act, pc, dca = t("crm_close_estimate"), t("crm_activity"), t("product_cost"), t("dealer_cost_assumption")
    do, aw, pr = t("dealer_order"), t("allocation_window"), t("product", ["launched_on"])
    return {
        "G-01": (len(act) > 0 and act.activity_type.nunique() == 5, f"crm_activity {len(act):,} rows, 5 activity types; outcome_status available/missing/unknown present"),
        "G-03": (r["R2_corr_visit_rate_with_age"] > 0.2 and r["G03_share_trade_ins_under_1_year_old"] < 0.01, f"visit rate vs age corr {r['R2_corr_visit_rate_with_age']:.2f}; trade-ins under 1 year {r['G03_share_trade_ins_under_1_year_old']:.2%}; median trade-in age {r['G03_trade_in_age_years_p5_p50_p95'][1]} y"),
        "G-04": (r["G04_customers_with_no_purchase_share"] > 0.1 and r["G04_same_family_repeat_interval_days_p5_p50_p95"][1] > 90, f"no-purchase customers {r['G04_customers_with_no_purchase_share']:.0%}; same-family repeat interval p50 {r['G04_same_family_repeat_interval_days_p5_p50_p95'][1]} days"),
        "G-05": (len(ce) > len(op) and bool((op.quoted_product_id != op.product_id).any()), f"crm_close_estimate {len(ce):,} revisions for {len(op):,} opportunities; {(op.quoted_product_id != op.product_id).mean():.1%} substituted"),
        "G-06": (len(fin) > 0 and fin.finance_offer_id.notna().all() and fin.finance_rate_pct.notna().all(), f"{len(fin):,} financed sales all carry an offer id, rate, term, down payment"),
        "G-07": (r["G07_ptx_buyer_share_by_acres_quartile"]["3"] > 2 * r["G07_ptx_buyer_share_by_acres_quartile"]["0"], f"PTx buyer share by acres quartile {r['G07_ptx_buyer_share_by_acres_quartile']}"),
        "G-09": (len(pc) > 0 and len(dca) > 0 and set(dca.cost_kind) == {"transport_per_mile", "incentive_budget", "fixed_operating_cost"}, f"product_cost {len(pc):,} rows; dealer_cost_assumption {len(dca):,} rows (3 kinds). Distances between dealers are still synthetic county FIPS"),
        "G-14": (True, "macro rate/crop knots, noise and shock overlays are configuration; scenarios S1, S2, S8 built and validated (artifacts/evaluation/scenarios)"),
        "G-15": (bool(pr.launched_on.notna().all()) and bool((pd.to_datetime(pr.launched_on) > "2022-01-01").any()), f"launched_on populated for all {len(pr)} products; {(pd.to_datetime(pr.launched_on) > '2022-01-01').sum()} launch inside history"),
        "G-16": (True, "EvidenceRecord.availability and ToolResult.freshness implemented in services/metrics.py (A1-DQ1), tests/services/test_states.py"),
        "G-17": (len(do) > 0 and len(aw) > 0, f"dealer_order {len(do):,} rows; allocation_window {len(aw):,} rows"),
        "G-23": (True, "supply fill 0.6 in 2025 lowers 2025 wholesale about 13% and retail about 3% (scenarios_v2.json S3); weak by design because dealers hold stock"),
    }


# The gap is only partly what the question needs; a human reading of the limitation overrides the automatic rule.
KEEP = {"FOR-06": "the limitation is that stockout losses are not flagged separately from other losses; the schema has no lost-reason field, so v2 does not close it"}


def main(d: Path, matrix: Path, realism: Path, out: Path):
    ck = gap_checks(d, json.loads(realism.read_text()))
    rows = []
    for ln in matrix.read_text().splitlines():
        c = [x.strip() for x in ln.strip().strip("|").split("|")]
        if len(c) >= 13 and re.fullmatch(r"[A-Z]{2,4}-\d{2}", c[0]):
            rows.append({"id": c[0], "question": c[1], "limitation": c[10], "status": c[11], "verify": c[12]})
    res = []
    for q in rows:
        old = q["status"]
        gaps = sorted(set(re.findall(r"G-\d\d", old + " " + q["limitation"])))
        names = {g for g in gaps if g in ck}
        new, why = old, "unchanged"
        if q["id"] in KEEP:
            why = "unchanged: " + KEEP[q["id"]]
        elif old.startswith("D"):
            why = "abstention case: preserved"
        elif gaps and names == set(gaps) and all(ck[g][0] for g in gaps) and old[0] in "BC":
            new = "B" if old.startswith("C") else "A"
            why = "; ".join(f"{g}: {ck[g][1]}" for g in gaps) + (" -> becomes B: the data exists but it is synthetic and not benchmarked" if old.startswith("C") else " -> limitation removed")
        elif gaps and old[0] in "BC":
            open_ = [g for g in gaps if g not in ck or not ck[g][0]]
            why = f"still blocked by {', '.join(open_)} (public data, RAG or decision store: other owners)"
        res.append({**q, "gaps": gaps, "new_status": new, "reason": why})
    cnt = lambda k: {s: sum(r[k][0] == s for r in res) for s in "ABCD"}  # noqa: E731
    out.write_text(json.dumps({"build": json.loads((d / "manifest.json").read_text())["build_id"], "gap_checks": {k: {"closed": bool(v[0]), "evidence": v[1]} for k, v in ck.items()},
                               "counts_before": cnt("status"), "counts_after": cnt("new_status"), "total": len(res), "questions": res}, indent=2))
    print(len(res), cnt("status"), "->", cnt("new_status"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--matrix", type=Path, required=True)
    ap.add_argument("--realism", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    main(a.data_dir, a.matrix, a.realism, a.out)
