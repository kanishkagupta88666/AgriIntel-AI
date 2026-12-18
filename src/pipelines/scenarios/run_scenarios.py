"""Eight robustness scenarios (audit section 9) built from the dev profile, each compared with the unchanged base.

    python -m pipelines.scenarios.run_scenarios --work DIR --out artifacts/evaluation/scenarios/scenarios_<version>.json

For each scenario: build, run the independent validator and reconciliation, measure the observed response, and state the
expected direction. A scenario passes only if validation passes AND the response is commercially meaningful. S5 and S6 need
inputs this generator cannot supply (public-data consumers, launch dates); they are reported as BLOCKED with the reason.
"""
import argparse
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from pipelines.synthetic import generate as G

ROOT = Path(__file__).resolve().parents[3]
ENV = {**os.environ, "PYTHONPATH": str(ROOT / "src")}


def build(cfg, work: Path, name: str):
    cfg = dict(cfg, profile=f"scn_{name}")
    c = work / f"{name}.json"
    c.write_text(json.dumps(cfg))
    out = work / name
    subprocess.run([sys.executable, "-m", "pipelines.synthetic.generate", "--config", str(c), "--out", str(out)], check=True, capture_output=True, cwd=ROOT, env=ENV)
    d = out / cfg["profile"]
    v = subprocess.run([sys.executable, "-m", "validation.run", "--data-dir", str(d)], capture_output=True, text=True, cwd=ROOT, env=ENV)
    r = subprocess.run([sys.executable, "-m", "validation.reconcile", "--data-dir", str(d)], capture_output=True, text=True, cwd=ROOT, env=ENV)
    return d, {"validator_exit": v.returncode, "validator_summary": v.stdout.strip().splitlines()[-1], "reconcile_passed": '"passed": true' in r.stdout}


def measures(d: Path) -> dict:
    rs = pd.read_parquet(d / "retail_sale.parquet")
    rs["y"] = pd.to_datetime(rs.sale_date).dt.year
    rs["ym"] = pd.to_datetime(rs.sale_date).dt.to_period("M")
    ws = pd.read_parquet(d / "wholesale_shipment.parquet")
    ws = ws[pd.to_datetime(ws.received_on) >= "2022-01-01"]
    ev = pd.read_parquet(d / "crm_stage_event.parquet")
    opp = pd.read_parquet(d / "crm_opportunity.parquet")
    last = ev.sort_values(["opportunity_id", "sequence"]).groupby("opportunity_id").tail(1)
    tg = pd.read_parquet(d / "sales_target.parquet")
    dl = pd.read_parquet(d / "dealer.parquet")
    snap = pd.read_parquet(d / "inventory_snapshot.parquet", columns=["snapshot_date", "unit_id"])
    mc = pd.read_parquet(d / "synthetic_macro_scenario.parquet")
    fo = pd.read_parquet(d / "financing_offer.parquet")
    fo = fo[(fo.status == "accepted") & (pd.to_datetime(fo.effective_on).dt.year == 2025)]
    return {"retail_units_by_year": {int(k): int(v) for k, v in rs.groupby("y").size().items()},
            "retail_usd_by_year": {int(k): float(v) for k, v in rs.groupby("y").retail_usd.sum().items()},
            "wholesale_units_by_year": {int(k): int(v) for k, v in ws.groupby(pd.to_datetime(ws.received_on).dt.year).size().items()},
            "finance_share_by_year": {int(k): float(v) for k, v in rs.groupby("y").finance_flag.mean().items()},
            "opportunities_won_share": float((last.stage == "won").mean()), "opportunities": int(len(opp)),
            "units_on_hand_mean_2025": float(snap[pd.to_datetime(snap.snapshot_date).dt.year == 2025].groupby("snapshot_date").size().mean()),
            "dealer_families_with_target": int(tg.groupby(["dealer_id", "product_family"]).ngroups), "dealers": int(len(dl)),
            "accepted_offer_rate_2025_mean": float(fo.annual_rate_pct.mean()),
            "rate_2025_mean": float(mc[(mc.series_id == "synthetic_interest_rate_pct") & (pd.to_datetime(mc.month).dt.year == 2025)].value.mean()),
            "crop_idx_2025_mean": float(mc[(mc.series_id == "synthetic_crop_price_index") & (pd.to_datetime(mc.month).dt.year == 2025)].value.mean())}


def pct(a, b):
    return None if not b else round((a / b - 1) * 100, 1)


def main(work: Path, out: Path):
    work.mkdir(parents=True, exist_ok=True)
    base_cfg = json.loads((ROOT / "config/generation/dev.json").read_text())
    base_cfg["seed"] = 42
    cfgs = {"S0_base": base_cfg}
    c = copy.deepcopy(base_cfg); c["macro_shocks"] = [{"start": "2025-01", "end": "2025-12", "crop_mult": 0.75}]; cfgs["S1_weak_demand"] = c
    c = copy.deepcopy(base_cfg); c["macro_shocks"] = [{"start": "2025-01", "end": "2025-12", "rate_add": 3.0}]; cfgs["S2_financing_shock"] = c
    c = copy.deepcopy(base_cfg); c["supply_fill_rate_by_year"]["2025"] = 0.6; cfgs["S3_supply_constraint"] = c
    c = copy.deepcopy(base_cfg); c.update(sparse_small_dealer_share=0.4, sparse_families_carried=2); cfgs["S4_sparse_dealers"] = c
    c = json.loads((ROOT / "config/generation/interview.json").read_text())   # S7 at interview scale: dev dealers sell ~3 units a month, too few to show a spike
    c["anomaly_injections"] = [{"dealer_index": 3, "month": "2024-06", "demand_multiplier": 4.0},
                               {"dealer_index": 7, "month": "2025-03", "demand_multiplier": 0.1},
                               {"dealer_index": 11, "month": "2025-09", "demand_multiplier": 4.0}]; cfgs["S7_injected_anomalies"] = c
    c = copy.deepcopy(base_cfg); c["macro_shocks"] = [{"start": "2025-01", "end": "2025-06", "crop_mult": 1.3}, {"start": "2025-07", "end": "2026-10", "crop_mult": 0.75}]; cfgs["S8_boom_then_fall"] = c
    res, base = {}, None
    for name, cfg in cfgs.items():
        d, val = build(cfg, work, name)
        m = measures(d)
        res[name] = {"validation": val, "measures": m}
        if name == "S0_base":
            base = m
    for name, r in res.items():
        m = r["measures"]
        r["vs_base"] = None if name.startswith("S7") else {"retail_units_2025_pct": pct(m["retail_units_by_year"][2025], base["retail_units_by_year"][2025]),
                        "retail_units_2026_pct": pct(m["retail_units_by_year"][2026], base["retail_units_by_year"][2026]),
                        "wholesale_units_2025_pct": pct(m["wholesale_units_by_year"][2025], base["wholesale_units_by_year"][2025]),
                        "accepted_offer_rate_2025_points": round(m["accepted_offer_rate_2025_mean"] - base["accepted_offer_rate_2025_mean"], 2),
                        "finance_share_2025_points": round((m["finance_share_by_year"][2025] - base["finance_share_by_year"][2025]) * 100, 1),
                        "units_on_hand_2025_pct": pct(m["units_on_hand_mean_2025"], base["units_on_hand_mean_2025"])}
    # S7: can a trivial, transparent rule find the injected dealer-months? (no model; this checks the labels are findable)
    d7 = Path(work / "S7_injected_anomalies" / "scn_S7_injected_anomalies")
    rs = pd.read_parquet(d7 / "retail_sale.parquet")
    rs["ym"] = pd.to_datetime(rs.sale_date).dt.to_period("M")
    dm = rs.assign(retail_usd=rs.retail_usd.astype(float)).groupby(["dealer_id", "ym"]).retail_usd.sum().unstack(fill_value=0)
    ids = pd.read_parquet(d7 / "dealer.parquet").dealer_id.tolist()
    z = ((dm.T - dm.T.rolling(12, min_periods=6).median().shift(1)) / dm.T.rolling(12, min_periods=6).std().shift(1)).T
    flagged = {(a, str(b)) for a, b in zip(*np.where(np.abs(z.values) > 3.5)) for a, b in [(dm.index[a], dm.columns[b])]}
    truth = {(ids[i["dealer_index"]], i["month"]) for i in cfgs["S7_injected_anomalies"]["anomaly_injections"]}
    tp = len(truth & flagged)
    res["S7_injected_anomalies"]["rule_check"] = {"injected": len(truth), "flagged_total": len(flagged), "injected_found": tp,
                                                   "recall": tp / len(truth), "precision": tp / max(len(flagged), 1), "rule": "rolling 12-month median/std z-score > 3.5"}
    c = copy.deepcopy(base_cfg); c["new_product_launches"] = 12
    d6, val6 = build(c, work, "S6_new_product")
    p6 = pd.read_parquet(d6 / "product.parquet"); eu = pd.read_parquet(d6 / "equipment_unit.parquet"); ws6 = pd.read_parquet(d6 / "wholesale_shipment.parquet")
    op6 = pd.read_parquet(d6 / "crm_opportunity.parquet"); rs6 = pd.read_parquet(d6 / "retail_sale.parquet")
    new = p6[pd.to_datetime(p6.launched_on) > pd.Timestamp("2022-01-01")]
    shp = ws6.merge(eu[["unit_id", "product_id"]], on="unit_id").merge(new[["product_id", "launched_on"]], on="product_id")
    sold = rs6.merge(eu[["unit_id", "product_id"]], on="unit_id").merge(new[["product_id", "launched_on"]], on="product_id")
    first90 = sold[(pd.to_datetime(sold.sale_date) - pd.to_datetime(sold.launched_on)).dt.days <= 90]
    res["S6_new_product"] = {"validation": val6, "measures": measures(d6), "launches": int(len(new)),
                             "shipped_before_launch": int((pd.to_datetime(shp.shipped_on) < pd.to_datetime(shp.launched_on)).sum()),
                             "quoted_before_launch": int((pd.to_datetime(op6.merge(new, left_on="quoted_product_id", right_on="product_id").created_on) < pd.to_datetime(op6.merge(new, left_on="quoted_product_id", right_on="product_id").launched_on)).sum()),
                             "units_sold_of_new_products": int(len(sold)), "units_sold_first_90_days": int(len(first90)),
                             "launch_dates": sorted(str(x) for x in new.launched_on), "vs_base": None}
    res["S5_missing_public_observations"] = {"status": "BLOCKED", "reason": "consumers (metric service, MCP, UI) must handle removed public rows; the generator has no public data to remove"}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2, default=str))
    for k, v in res.items():
        print(k, v.get("validation", v.get("status")), v.get("vs_base", ""))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    main(a.work, a.out)
