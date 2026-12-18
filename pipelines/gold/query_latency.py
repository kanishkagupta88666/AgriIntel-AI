"""Representative dashboard and metric-service queries against a published DuckDB warehouse, timed.

    python -m pipelines.gold.query_latency --warehouse PATH --out artifacts/evaluation/data_audit/query_latency_<version>.json

Each query is run once to warm the cache (excluded) and then N times; p50, p95 and max wall time and the row count are recorded.
Read-only. The queries mirror the commercial questions in docs/data/DATA_QUESTION_COVERAGE.md; they are not tuned.
"""
import argparse
import json
import statistics
import time
from pathlib import Path

import duckdb

Q = {
 "SAL-01 territory-quarter retail revenue": """SELECT d.territory_id, date_trunc('quarter', r.sale_date) q, sum(r.retail_usd) FROM retail_sale r JOIN dealer d USING (dealer_id) GROUP BY ALL""",
 "SAL-02 dealer attainment YTD": """WITH a AS (SELECT dealer_id, sum(retail_usd) rev FROM retail_sale WHERE sale_date >= DATE '2026-01-01' GROUP BY 1),
   t AS (SELECT dealer_id, sum(target_retail_usd) tg FROM sales_target WHERE month BETWEEN DATE '2026-01-01' AND DATE '2026-10-01' GROUP BY 1) SELECT a.dealer_id, rev / nullif(tg, 0) FROM a JOIN t USING (dealer_id)""",
 "SAL-04 YoY units by month": """SELECT date_trunc('month', sale_date) m, count(*) FROM retail_sale GROUP BY 1 ORDER BY 1""",
 "SAL-06 financed share by year": """SELECT year(sale_date), avg(finance_flag::INT), avg(finance_rate_pct) FILTER (WHERE finance_flag) FROM retail_sale GROUP BY 1""",
 "INV-aging units over 270 days by dealer, latest snapshot": """SELECT dealer_id, count(*) FILTER (WHERE days_in_stock > 270), count(*) FROM inventory_snapshot WHERE snapshot_date = (SELECT max(snapshot_date) FROM inventory_snapshot) GROUP BY 1""",
 "INV-weekly stock by family (all snapshots)": """SELECT s.snapshot_date, p.product_family, count(*) FROM inventory_snapshot s JOIN product p USING (product_id) GROUP BY ALL""",
 "CRM open pipeline value by stage at 2026-06-30": """WITH last AS (SELECT opportunity_id, arg_max(stage, sequence) stg, max(event_date) d FROM crm_stage_event WHERE event_date <= DATE '2026-06-30' GROUP BY 1)
   SELECT stg, count(*), sum(o.quoted_value_usd) FROM last JOIN crm_opportunity o USING (opportunity_id) WHERE stg NOT IN ('won','lost') GROUP BY 1""",
 "CRM latest close estimate per open opportunity": """SELECT count(*) FROM (SELECT opportunity_id, arg_max(expected_close_on, effective_date) e FROM crm_close_estimate WHERE effective_date <= DATE '2026-06-30' GROUP BY 1)""",
 "FIN offers accepted rate by month": """SELECT date_trunc('month', effective_on), avg(annual_rate_pct), count(*) FROM financing_offer WHERE status='accepted' GROUP BY 1""",
 "PRF dealer gross margin by family (as-of cost join)": """SELECT p.product_family, sum(r.retail_usd) - sum(c.dealer_cost_usd) FROM retail_sale r JOIN equipment_unit u USING (unit_id) JOIN product p ON p.product_id = u.product_id
   JOIN product_cost c ON c.product_id = p.product_id AND c.effective_date = (SELECT max(effective_date) FROM product_cost x WHERE x.product_id = p.product_id AND x.effective_date <= r.sale_date) GROUP BY 1""",
 "ALLOC plan vs received by quarter": """SELECT date_trunc('quarter', window_start) q, sum(planned_units) FROM allocation_window GROUP BY 1""",
 "ORD fill rate by year": """SELECT year(order_date), sum(filled_quantity)::DOUBLE / sum(quantity) FROM dealer_order GROUP BY 1""",
 "AFT parts spend per customer 12m": """SELECT customer_id, sum(net_usd) FROM parts_transaction WHERE transaction_date > DATE '2025-10-31' GROUP BY 1""",
 "ENG activities per customer last 90 days": """SELECT customer_id, count(*) FROM crm_activity WHERE activity_date > DATE '2026-08-01' GROUP BY 1""",
 "SVC visits per unit-year by age band": """SELECT floor((s.service_date - u.manufactured_on) / 365.25 / 3) band, count(*) FROM service_record s JOIN equipment_unit u USING (unit_id) GROUP BY 1""",
}


def main(wh: Path, out: Path, n: int):
    con = duckdb.connect(str(wh), read_only=True)
    res = {}
    for name, sql in Q.items():
        con.execute(sql).fetchall()
        ts = []
        for _ in range(n):
            t = time.perf_counter()
            rows = con.execute(sql).fetchall()
            ts.append((time.perf_counter() - t) * 1000)
        ts.sort()
        res[name] = {"rows": len(rows), "p50_ms": round(statistics.median(ts), 1), "p95_ms": round(ts[int(0.95 * (len(ts) - 1))], 1), "max_ms": round(ts[-1], 1)}
        print(f"{name[:58]:58s} {res[name]['rows']:>7} rows  p50 {res[name]['p50_ms']:>7} ms  max {res[name]['max_ms']:>7} ms")
    tot = {t: con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for (t,) in con.execute("SHOW TABLES").fetchall()}
    out.write_text(json.dumps({"warehouse_bytes": wh.stat().st_size, "runs_per_query": n, "total_rows": sum(tot.values()), "queries": res}, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--warehouse", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--runs", type=int, default=7)
    a = ap.parse_args()
    main(a.warehouse, a.out, a.runs)
