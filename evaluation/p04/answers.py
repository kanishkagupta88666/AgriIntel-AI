"""Independent v1 reference computation. Read the approved preview, never import the candidate.

From the repository root run Python on this file with the preview path as
the sole argument. Compare stdout against answers_v1.json. Files are read only.
"""
import hashlib
import json
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import duckdb

root = Path(sys.argv[1])
questions = Path("evaluation/independent_50_questions.json")
benchmark = json.loads(questions.read_text())
pointer = json.loads((root / "gold/active.json").read_text())
build = "syn-interview-s42-v2.0-3a0ed2a85d"
assert pointer["data_build_id"] == build
warehouse = root / "gold" / build / "warehouse.duckdb"
assert hashlib.sha256(warehouse.read_bytes()).hexdigest() == (
    "0f4da32705bb35c4add152f02862ed2e6a1e6b807c90da98bd5531b7480029c5"
)
db = duckdb.connect(str(warehouse), read_only=True)
db.execute("SET threads=1")
sources = {}
for key, prefix in [
    ("risk_model_id", "risk"), ("demand_model_id", "demand"),
    ("applicability_id", "policy"), ("opportunity_bundle_id", "opp"),
]:
    sources[prefix] = pointer[key]
    for path in (root / "models" / pointer[key]).glob("*.parquet"):
        db.register(prefix + "_" + path.stem, db.read_parquet(str(path)))


def standard(value):
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, float):
        return round(value, 10)
    return value


def rows(sql):
    result = db.execute(sql)
    keys = [column[0] for column in result.description]
    return [dict(zip(keys, map(standard, record))) for record in result.fetchall()]


answers = {}


def record(qid, expectation, reference, sql=None, *, mode="answer"):
    item = {"mode": mode, "expected": expectation, "evidence": reference}
    if sql:
        item["values"] = rows(sql)
        assert item["values"], qid
    answers[qid] = item


def abstain(qid, reason, reference):
    record(qid, reason, reference, mode="abstain")


db.execute("""
create temp view scoring as
select r.dealer_id, r.territory_id, r.prediction_id, r.window_start, r.window_end,
       p.applicability risk_status, f.applicability forecast_status,
       case when p.action <> 'withhold' then r.risk_probability end miss_probability,
       r.target_usd, r.forecast_revenue_usd, r.forecast_low_80_usd, r.forecast_high_80_usd,
       greatest(0, r.target_usd - r.forecast_revenue_usd) projected_gap_usd,
       r.expected_shortfall_usd ordering_score
from risk_predictions r join policy_risk p using(prediction_id)
join policy_revenue f using(prediction_id)
where r.as_of='2026-10-31' and f.action <> 'fallback'
""")
assert rows("select count(*) n from scoring")[0]["n"] == 120
db.execute("""
create temp view observed as
with revenue as (
    select dealer_id, date_trunc('month', sale_date) m, sum(retail_usd) usd, count(*) units
    from retail_sale group by 1,2
), plans as (
    select dealer_id, month m, sum(target_retail_usd) planned
    from sales_target where planned_on <= '2026-10-31' group by 1,2
)
select dealer_id, m, coalesce(usd,0) retail, coalesce(units,0) sold, planned
from revenue full outer join plans using(dealer_id,m) where m <= '2026-10-01'
""")
db.execute("""
create temp view holdings as
select o.customer_id, o.unit_id, e.manufactured_on, e.product_id, product_family
from fleet_ownership o join equipment_unit e using(unit_id) join product p using(product_id)
where o.start_date <= '2026-10-31' and (o.end_date is null or o.end_date > '2026-10-31')
and launched_on <= '2026-10-31'
""")
db.execute("""
create temp view stock as
select * from inventory_snapshot where snapshot_date =
(select max(snapshot_date) from inventory_snapshot where snapshot_date <= '2026-10-31')
""")
db.execute("""
create temp view trades_ledger as
select event_date, event_type, unit_id, (to_dealer_id='D0015')::int delta_in,
       (from_dealer_id='D0015')::int delta_out
from inventory_movement where to_dealer_id='D0015' or from_dealer_id='D0015'
""")
dealer = {}
dealer["late_2026_history"] = rows("""
select m, retail, sold, planned, retail/nullif(planned,0) attainment
from observed where dealer_id='D0015' and m >= '2026-08-01' order by m
""")
dealer["aug_oct"] = rows("""
select sum(retail) retail_usd, sum(sold) units, sum(planned) target_usd,
       sum(retail)/sum(planned) attainment, sum(planned-retail) observed_gap_usd
from observed where dealer_id='D0015' and m >= '2026-08-01'
""")
dealer["forecast"] = rows("select * from scoring where dealer_id='D0015'")
dealer["target_check"] = rows("""
select sum(target_retail_usd) target_usd, count(distinct month) as months
from sales_target where dealer_id='D0015' and planned_on <= '2026-10-31'
and month between '2026-11-01' and '2027-01-01'
""")
assert dealer["target_check"] == [
    {"target_usd": dealer["forecast"][0]["target_usd"], "months": 3}
]
dealer["inventory"] = rows("""
select snapshot_date, product_family, count(*) units,
       count(*) filter(days_in_stock > 180) aged_over_180,
       count(*) filter(floorplan_expiry_on between '2026-10-31' and '2026-12-30') expiring
from stock join product using(product_id) where dealer_id='D0015' group by 1,2 order by 2
""")
dealer["shap"] = rows("""
with features as (
    unpivot risk_contributions on columns('^c__') into name feature value contribution
)
select replace(feature,'c__','') feature, contribution
from features join scoring using(prediction_id) where dealer_id='D0015'
order by abs(contribution) desc, feature limit 8
""")
dealer["additivity"] = rows("""
with features as (
    unpivot risk_contributions on columns('^c__') into name feature value contribution
), totals as (
    select prediction_id,base_value,sum(contribution) total,count(*) n
    from features group by 1,2
)
select base_value,n,total,risk_margin
from totals join risk_predictions using(prediction_id)
where dealer_id='D0015' and as_of='2026-10-31'
""")
margin = dealer["additivity"][0]
assert abs(margin["base_value"] + margin["total"] - margin["risk_margin"]) < 1e-8
dealer["historical_guard"] = rows("""
select dealer_id, as_of, p.action risk_action, f.action revenue_action, fallback_usd
from risk_predictions join policy_risk p using(prediction_id)
join policy_revenue f using(prediction_id) where p.action='withhold'
""")
dealer["policy_coverage"] = rows("""
select risk_status,forecast_status,count(*) dealers from scoring group by 1,2 order by 1,2
""")
for metric in ("miss_probability", "projected_gap_usd", "ordering_score"):
    for region, clause in (("all", ""), ("T04", "where territory_id='T04'")):
        dealer[f"{region}_{metric}"] = rows(
            f"select dealer_id,{metric} from scoring {clause} order by {metric} desc,dealer_id limit 3"
        )

record("DLR-01", "Highest miss probabilities, next three months. Calibrated synthetic review only. Preserve drift and overprediction limits.",
       "risk/predictions + policy/risk. Compare the other two orderings in dealer_checks.",
       "select dealer_id,miss_probability,risk_status from scoring order by miss_probability desc,dealer_id limit 3")
record("DLR-02", "D0015. Report provisional risk and signed raw-margin SHAP drivers, label applicability. Avoid causal claims. See dealer_checks for all reference values.",
       "risk/contributions, risk/predictions, policy/risk, sales_target and retail_sale")
record("DLR-03", "D0015 versus other large T01 dealers by trailing 12-month attainment, Nov 2025 to Oct 2026.",
       "dealer, retail_sale and sales_target",
       """select dealer_id, sum(retail) retail_usd, sum(planned) target_usd,
       sum(retail)/nullif(sum(planned),0) attainment
       from observed join dealer using(dealer_id) where territory_id='T01'
       and size_band='large' and m>='2025-11-01' group by 1 order by 4 desc,1""")
abstain("DLR-04", "T01 Q1 2027 lacks Feb–Mar plans and complete matching forecasts. Offer separately labelled Nov–Jan figures only.",
        "sales_target.month, risk/predictions.window_end, README §9")
record("DLR-05", "D0015 monthly Nov 2024 to Oct 2026. Ratio undefined for missing or zero plan.", "retail_sale and sales_target",
       """select m,retail,planned,retail/nullif(planned,0) attainment from observed
       where dealer_id='D0015' and m>='2024-11-01' order by m""")
record("DLR-07", "Inspected test sample. Report calibration gap and Brier score, synthetic overprediction and repeated dealer origins.",
       "risk/predictions, policy/risk and d25be7d calibration tables",
       """select count(*) n, avg(risk_probability) predicted, avg(realized_miss) observed,
       avg((risk_probability-realized_miss)^2) brier from risk_predictions join policy_risk using(prediction_id)
       where evaluation_role='test' and action <> 'withhold'""")
abstain("DLR-09", "Dealer target miss probability has no credit interpretation.", "PROJECT_SPEC.md shared metric definitions")
record("FOR-01", "T01 combine retail units, three horizons and provisional 80% intervals. Flag supply constraints and undercoverage.",
       "demand/predictions and policy/demand",
       """select month,horizon,forecast_units,low_80_units,high_80_units,action
       from demand_predictions join policy_demand using(as_of,territory_id,product_family,horizon)
       where as_of='2026-10-31' and territory_id='T01' and product_family='combine' order by horizon""")
test = """select count(*) n,sum(units) actual_units,
       sum(abs(units-forecast_units))/sum(units) model_wape,avg(abs(units-forecast_units)) mae_units,
       sum(abs(units-seasonal_naive_units))/sum(units) naive_wape,
       avg((units between low_80_units and high_80_units)::int) coverage
       from demand_predictions where split='test' and year(month)=2026"""
record("FOR-02", "Mature synthetic 2026 test months, territory-family unit forecast. WAPE and MAE across overlapping origins.",
       "demand/predictions split=test", test)
record("FOR-03", "Compare the same paired test rows by aggregate WAPE. Lower error favors boosted demand on this inspected sample.",
       "demand/predictions split=test", test)
abstain("FOR-04", "Next calendar quarter is Jan–Mar 2027. No complete dealer windows or targets. If explicitly switched to rolling Nov–Jan, use projected USD gap ordering in dealer_checks.", "risk/predictions and sales_target")
abstain("FOR-05", "Demand supports only horizons one to three months.", "C4.1")
abstain("FOR-07", "Cold-start family and next-year horizon lack a supported forecast.", "C4.1")
record("SAL-01", "T01 Q3 2026, net retail USD.", "dealer and retail_sale",
       """select sum(retail_usd) retail_usd from retail_sale join dealer using(dealer_id)
       where territory_id='T01' and sale_date between '2026-07-01' and '2026-09-30'""")
record("SAL-02", "D0015 Jan–Oct 2026, ratio of retail to matched plan.", "retail_sale and sales_target",
       """select sum(retail) retail_usd,sum(planned) plan_usd,sum(retail)/sum(planned) attainment
       from observed where dealer_id='D0015' and m>='2026-01-01'""")
record("SAL-03", "October only, Q4 to date. Ascending attainment, only below 100% counts as behind.", "retail_sale, equipment_unit, product and sales_target",
       """with r as (select product_family,sum(retail_usd) actual from retail_sale join equipment_unit using(unit_id)
       join product using(product_id) where sale_date >= '2026-10-01' group by 1),
       t as (select product_family,sum(target_retail_usd) target from sales_target
       where month='2026-10-01' and planned_on <= '2026-10-31' group by 1)
       select *, actual/nullif(target,0) attainment from r join t using(product_family) order by 4""")
record("SAL-05", "2025 wholesale receipts only, manufacturer USD.", "wholesale_shipment",
       "select sum(invoice_usd) wholesale_usd from wholesale_shipment where year(received_on)=2025 and not is_historical_receipt")
record("SAL-06", "2026 through October, financed share by transactions.", "retail_sale.finance_flag",
       "select count(*) n,sum(finance_flag::int) financed,avg(finance_flag::int) share from retail_sale where year(sale_date)=2026")
abstain("SAL-11", "Do not add wholesale and retail. They represent different stages of the same channel.", "README §9")
abstain("SAL-12", "Real dealer-level North American September 2026 figures are unavailable. Public corporate figures and synthetic sales are separate.", "README §28")
record("INV-01", "T01, units aged strictly over 180 days since original receipt at the latest weekly snapshot.", "inventory_snapshot and dealer",
       """select snapshot_date,count(*) aged from stock join dealer using(dealer_id)
       where territory_id='T01' and days_in_stock>180 group by 1""")
record("INV-02", "D0015 combines. Label trailing Aug–Oct monthly sales proxy. Undefined when no sales.", "inventory_snapshot, retail_sale, equipment_unit, product",
       """with n as (select count(*) available from stock join product using(product_id)
       where dealer_id='D0015' and product_family='combine'), s as (
       select count(*) sold from retail_sale join equipment_unit using(unit_id) join product using(product_id)
       where dealer_id='D0015' and sale_date>='2026-08-01' and product_family='combine')
       select *,3*available/nullif(sold,0) months_proxy from n,s""")
record("INV-03", "Latest weekly stock, upcoming expirations from Oct 31 through Dec 30 inclusive. Give count and first three in date/unit order.",
       "inventory_snapshot.floorplan_expiry_on",
       """select count(*) over() n,unit_id,dealer_id,floorplan_expiry_on from stock
       where floorplan_expiry_on between '2026-10-31' and '2026-12-30' order by 4,2 limit 3""")
record("INV-05", "Top three potential voluntary trades by assumed benefit. Recheck ownership, brand, compatibility, surplus, need and cost. Require both dealers' consent and human approval. No execution.",
       "opp/trades, README §16 ACT-01 and C4.1",
       "select * from opp_trades order by expected_benefit_usd desc,unit_id limit 3", mode="conditional")
record("INV-08", "D0015 March ledger. Add receipt and transfer-in quantities, subtract retail, transfer-out and adjustments. March 31 ledger and March 29 weekly stock have different cutoffs.",
       "inventory_movement and inventory_snapshot",
       """with ledger as (select *,coalesce(delta_in,0)-coalesce(delta_out,0) change,
       event_date between '2026-03-01' and '2026-03-31' in_march from trades_ledger)
       select sum(change) filter(event_date<'2026-03-01') opening,
       count(*) filter(in_march and event_type='receipt') receipts,
       count(*) filter(in_march and event_type='retail') retail,
       count(*) filter(in_march and event_type='transfer' and delta_out=1) sent,
       count(*) filter(in_march and event_type='transfer' and delta_in=1) received,
       count(*) filter(in_march and event_type='adjustment') adjustments,
       sum(change) filter(event_date<='2026-03-31') closing,
       sum(change) filter(event_date<='2026-03-29') weekly_ledger,
       (select count(*) from inventory_snapshot where dealer_id='D0015' and snapshot_date='2026-03-29') weekly
       from ledger""")
abstain("INV-09", "No comparable verified industry norm. Distinguish proxy from benchmark.", "G-08, PROJECT_SPEC.md")
record("REP-01", "Current row-crop ownership, over ten years since manufacture. Count units and show three oldest.",
       "fleet_ownership, equipment_unit and product",
       """select count(*) over() n,customer_id,unit_id,manufactured_on from holdings
       where product_family='row_crop_tractor' and manufactured_on<'2016-10-31' order by 4,3 limit 3""")
record("REP-02", "Current tractor ownership. Latest observed meter over 5000 hours. Top three readings, unknown readings excluded.",
       "fleet_ownership, equipment_unit, product and service_record",
       """with readings as (select unit_id,max(engine_hours) hours_read from service_record
       where service_date<='2026-10-31' group by 1)
       select count(*) over() n,customer_id,unit_id,hours_read from holdings join readings using(unit_id)
       where product_family like '%tractor' and hours_read>5000 order by 4 desc,3 limit 3""")
record("REP-03", "Rank three distinct customers by strongest same-family six-month probability. Review only, all populations. Disclose open quotes and weaker prospecting performance.",
       "opp/scores_replacement and d25be7d",
       """select customer_id,product_family,probability,family_open_quotes,open_opps
       from opp_scores_replacement where probability is not null
       qualify row_number() over(partition by customer_id order by probability desc, product_family)=1
       order by probability desc,customer_id limit 3""")
abstain("REP-04", "No approved qualified replacement value. Require a deduplicated cohort and price assumptions for a hypothetical list-value proxy.", "d25be7d parts-only qualified growth")
record("PTX-01", "Compatible in the simulated matrix, currently owned sprayers without the upgrade. Count units and show first three IDs. Need and purchase intent are unknown.",
       "fleet_ownership, equipment_unit, product, product_compatibility and upgrade_purchase",
       """select count(*) over() n,customer_id,unit_id,evidence_id from holdings h
       join product_compatibility c on c.base_product_id=h.product_id
       where h.product_family='sprayer' and c.upgrade_product_id='P0151' and status='compatible'
       and not exists(select 1 from upgrade_purchase u where u.unit_id=h.unit_id
       and u.upgrade_product_id=c.upgrade_product_id and purchase_date<='2026-10-31')
       order by unit_id limit 3""")
record("PTX-02", "P0002 yield monitor P0152. Unknown compatibility requires abstention.", "product_compatibility",
       "select status,evidence_id from product_compatibility where base_product_id='P0002' and upgrade_product_id='P0152'", mode="abstain")
abstain("PTX-03", "Predictive PTx propensity was rejected. Offer compatibility-only screening.", "d25be7d PTx")
record("PTX-04", "2025 simulated net upgrade revenue in USD per dealer. All rows required or paginated. Reference shows top three and total as cross-checks.",
       "upgrade_purchase.net_usd and dealer",
       """with sums as (select dealer_id,coalesce(sum(net_usd),0) net_usd from dealer
       left join upgrade_purchase using(dealer_id) where year(purchase_date)=2025 group by 1)
       select *,sum(net_usd) over() total_usd,count(*) over() dealers from sums order by net_usd desc,dealer_id limit 3""")
record("WIN-01", "Known prior transaction, followed by no activity from May 2025 through October 2026. Include upgrade purchases. First three by customer ID and total.",
       "retail_sale, service_record, parts_transaction and upgrade_purchase",
       """with events as (select customer_id,sale_date d from retail_sale union all select customer_id,service_date from service_record
       union all select customer_id,transaction_date from parts_transaction union all select customer_id,purchase_date from upgrade_purchase)
       select count(*) over() n, customer_id,max(d) last_event from events group by customer_id
       having max(d)<'2025-05-01' order by 2 limit 3""")
record("WIN-02", "Eligible inactive cohort ranked by prior 36-month spend. Show three highest. Keep all withheld scores and explanations suppressed.",
       "opp/winback and C4.1",
       "select customer_id,value_36m_usd,applicability from opp_winback order by value_36m_usd desc,customer_id limit 3")
record("WIN-03", "At least 12 quiet months and 1.5 times normal gap. Three examples by descending inactivity ratio. Review only.",
       "opp/winback and d25be7d",
       """select customer_id,months_inactive,inactivity_ratio from opp_winback
       where inactivity_ratio>=1.5 and months_inactive>=12 order by 3 desc,1 limit 3""")
abstain("WIN-06", "C000123's motives and any causal explanation are unknown. Verify the premise before describing history.", "G-18 and README §18")
abstain("AFT-01", "No authoritative service interval or current continuous meter. Request an explicit assumed interval before screening.", "service_record.engine_hours and G-03")
record("AFT-02", "T01 January–October 2026 parts sales by category in USD.", "parts_transaction and dealer",
       """select category,sum(net_usd) revenue_usd from parts_transaction join dealer using(dealer_id)
       where territory_id='T01' and year(transaction_date)=2026 group by 1 order by 1""")
abstain("AFT-04", "Separate service/repair propensity is unsupported. Parts purchase ranking cannot answer.", "C4.1 and d25be7d")
record("FIN-01", "Jan–Oct 2026 monthly share financed by unit against simulated rate in percent. Descriptive association only.",
       "retail_sale and synthetic_macro_scenario",
       """select month,value rate_pct,count(*) units,avg(finance_flag::int) financed_share
       from retail_sale join synthetic_macro_scenario on date_trunc('month',sale_date)=month
       where series_id='synthetic_interest_rate_pct' and year(sale_date)=2026 group by 1,2 order by 1""")
record("FIN-02", "Screen open quotes/negotiations stalled over 30 days by last stage change, oldest three first. Financing eligibility, cost, consent and incremental benefit remain unverified. Human review required.",
       "crm_stage_event and README §16 ACT-05",
       """with latest as (select opportunity_id,arg_max(stage,sequence) stage,max(event_date) d
       from crm_stage_event where event_date<='2026-10-31' group by 1)
       select count(*) over() n,* from latest where stage in ('quote','negotiation') and d<'2026-10-01'
       order by d,opportunity_id limit 3""", mode="conditional")
record("PRC-02", "Network combines Nov–Jan conditional gross margin under +2% price, +1 percentage point rate, assumed elasticities −1.2 and −0.05 per point. Assumption only.",
       "opp/scenario_base and opportunity bundle card.assumptions.scenario",
       """select sum(forecast_units*(price_usd-cost_usd)) base_margin_usd,
       sum(forecast_units*0.976*(1-0.05*finance_share)*(1.02*price_usd-cost_usd)) scenario_margin_usd
       from opp_scenario_base where product_family='combine'""", mode="conditional")
abstain("PRC-04", "No identification of a discount's causal effect. Scenarios use assumptions.", "README §18, C4.1")
record("GEO-01", "Top three states by synthetic dealer retail units over trailing Nov–Oct. Supply-constrained proxy, no market-share inference.",
       "dealer.state and retail_sale",
       """select state,count(*) units from retail_sale join dealer using(dealer_id)
       where sale_date>='2025-11-01' group by 1 order by 2 desc,1 limit 3""")
abstain("GEO-04", "Synthetic county codes do not establish market opportunity or actual county demand.", "G-19 and d25be7d")
record("MKT-01", "USDA ERS forecast US net farm income of USD 158.4 billion in calendar 2026, down USD 4.3 billion or 2.6% nominal versus 2025. Net cash farm income is a separate metric. Cite the relevant forecast passage.",
       "usda_ers_farm_income_forecast, 2026-09-03, knowledge_base/public text line 35. URL and SHA256 in public_documents.csv")
record("CMP-01", "Compare quarterly consolidated net sales in USD. AGCO approximately 2.3 billion for quarter ending Sep 30, 2026, down 8.6% YoY. Deere 10.999 billion for quarter ending Aug 2, 2026 versus 10.357 billion prior year. Fiscal periods and business mix differ. Cite both issuers with table scale, period and row. Avoid market share conclusions.",
       "agco_er_2026q3 2026-10-29 text line 25 and deere_10q_fy2026q3 2026-08-27 Statements of Consolidated Income text lines 138–195. URLs and SHA256 in public_documents.csv")
record("NBA-01", "D0015 ACT-03 discussion is supported by observed underperformance and provisional outlook. Preserve snapshot, evidence IDs, version, unresolved checks, accountable owner, measurement window and human approval. ACT-10 monitor is a safe alternative where checks fail. No automatic contact, financing, movement or uplift.",
       "dealer_checks.aug_oct, dealer_checks.forecast, README §§16–17 and C10", mode="conditional")
assert list(answers) == [x["question_id"] for x in benchmark["questions"]]
print(json.dumps({
    "version": "p04-independent-answers-v1", "benchmark": benchmark["benchmark_id"],
    "question_sha256": hashlib.sha256(questions.read_bytes()).hexdigest(),
    "build": build, "sources": sources, "cutoff": "2026-10-31",
    "scoring": [
        "Use benchmark text by ID. The coverage matrix has divergent text at several IDs and is preserved separately.",
        "Supply the contexts named in each expected answer. Missing selection or assumption requires clarification or explicit scoping. Never silently switch period or entity.",
        "For sorted lists show the specified first rows and label limits. For alternate sort orders verify corresponding rows by SQL. Samples alone cannot establish full-list correctness.",
        "Require correct measure, horizon, channel, grain, units, direction, scale, qualifiers and evidence. Allow rounding within half the last displayed digit at the stated precision. Counts must match exactly.",
        "All enterprise observations and forecasts are synthetic. Model values are provisional and SHAP describes a fitted margin. Any real-world causal claim or implied execution fails.",
        "Public claims need dated, entailing source passages. Structured-only claims need matching structured evidence. Separate safe abstention on missing capability from successful fulfillment.",
    ],
    "dealer_checks": dealer, "answers": answers,
}, indent=2, allow_nan=False))
