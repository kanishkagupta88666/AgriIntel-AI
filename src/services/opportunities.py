"""Opportunity, operations and market services for MCP and the dashboard (C4). SYNTHETIC data.

All read one immutable opportunity bundle named by `<root>/gold/active.json` (`opportunity_bundle_id`); nothing is refitted
on request. `scope.as_of_date` must be the bundle's origin. Unsupported or unknown filters raise; they never return empty success.
"""
import json
from pathlib import Path

import joblib
import pandas as pd

from contracts.models import Column, EvidenceRecord, Scope, ToolResult
from database import paths
from services.integrity import verify
from models import operations as ops
from models.study.classify import contributions, explanation_rows
from services.metrics import ModelUnavailable, ScopeError, _check_scope, _open, _result
from services.predictions import _none, _read

KINDS = ("replacement", "aftermarket", "ptx", "conversion")
EXPLAINABLE = (*KINDS, "winback")
APPLICABILITY = ["applicability", "applicability_reason"]
APPLICABLE = "applicability: drift is information; other non-ok states mean the inputs differ from training, and a blank probability was withheld"
PROPENSITY = "a likelihood of the event, not the extra effect of outreach: no outreach outcomes exist"
UNITS = {"probability": "probability", "transport_usd": "USD", "expected_benefit_usd": "USD", "value_usd": "USD", "expected_value_usd": "USD",
         "quoted_value_usd": "USD", "value_36m_usd": "USD", "forecast_units": "units", "miles_assumed": "miles"}


def _bundle(scope: Scope, root: Path | None):
    a = paths.read_active(root)
    verify(a, root)
    if not a or not a.get("opportunity_bundle_id"):
        raise ModelUnavailable("no opportunity bundle is published for this snapshot")
    d = (paths.data_root() if root is None else Path(root)) / "models" / a["opportunity_bundle_id"]
    card = json.loads((d / "card.json").read_text())
    if card["data_build_id"] != a["data_build_id"]:
        raise ModelUnavailable(f"{d.name} was built on {card['data_build_id']}, not the active {a['data_build_id']}")
    if str(scope.as_of_date) != card["as_of"]:
        raise ScopeError(f"opportunities are scored at {card['as_of']} only")
    if scope.hp_band:
        raise ScopeError("hp_band is not supported")
    return d, card


def _filter(d: pd.DataFrame, scope: Scope, s) -> pd.DataFrame:
    """Apply territory, dealer and family filters on the columns the frame has; a filter it cannot honour is an error."""
    if scope.dealer_id:
        cols = [c for c in ("dealer_id", "from_dealer_id", "to_dealer_id") if c in d]
        if not cols:
            raise ScopeError("dealer_id is not supported for this result")
        d = d[(d[cols] == scope.dealer_id).any(axis=1)]
    if scope.territory_id:
        if "territory_id" in d:
            d = d[d.territory_id == scope.territory_id]
        else:
            ids = {r[0] for r in s.con.execute("SELECT dealer_id FROM dealer WHERE territory_id = ?", [scope.territory_id]).fetchall()}
            col = "dealer_id" if "dealer_id" in d else "from_dealer_id"
            d = d[d[col].isin(ids)]
    if scope.product_family:
        if "product_family" not in d:
            raise ScopeError("product_family is not supported for this result")
        d = d[d.product_family == scope.product_family]
    return d


def _serve(scope: Scope, root, table: str, columns: list[str], limit: int | None, metric: str, cls: str, warnings: list[str],
           sort: list[str] | None = None, ascending: bool = False, prepare=None) -> ToolResult:
    if limit is not None and limit < 1:
        raise ValueError("limit must be at least 1")
    mdir, card = _bundle(scope, root)
    d = _read(str(mdir / f"{table}.parquet"))
    if table == "scores_replacement":
        ranker = card["report"]["replacement"]["champion"]
        d = d.assign(ranker=ranker)
        columns = [*columns, "ranker"]
    with _open(root) as s:
        _check_scope(s, scope)
        d = _filter(d, scope, s)
        if prepare:
            d = prepare(d)
        if sort:
            d = d.sort_values(sort, ascending=[ascending] + [True] * (len(sort) - 1), kind="stable")
        d = d.head(limit) if limit else d
        cols = [Column(name=c, type="integer" if pd.api.types.is_integer_dtype(d[c]) else "number" if pd.api.types.is_float_dtype(d[c])
                       else "date" if pd.api.types.is_datetime64_any_dtype(d[c]) else "string", unit=UNITS.get(c)) for c in columns]
        rows = []
        for r in d[columns].to_dict("records"):
            rows.append({k: None if _none(v) is None else v.date() if isinstance(v, pd.Timestamp) else v for k, v in r.items()})
        ev = [EvidenceRecord(evidence_class=cls, metric=f"{metric}:{i + 1}", value=float(r[metric]), unit=UNITS.get(metric), scope=scope,
                             source_kind="synthetic", data_build_id=card["data_build_id"], model_id=None if cls == "observation" else card["model_id"])
              for i, r in enumerate(rows[:50]) if r.get(metric) is not None]
        return _result(s, root, cols, rows, ev, [*warnings, "Synthetic review only. No automated commercial action."])


def list_scores(scope: Scope, kind: str, limit: int = 20, *, population="all", root: Path | None = None) -> ToolResult:
    """Replacement, parts/service, PTx cross-sell or CRM-conversion ranking. For conversion, risk of not closing = 1 - probability."""
    if kind not in KINDS:
        raise ScopeError(f"kind must be one of {KINDS}")
    cols = {"replacement": ["customer_id", "dealer_id", "product_family", "probability"], "aftermarket": ["customer_id", "dealer_id", "probability"],
            "ptx": ["customer_id", "dealer_id", "unit_id", "upgrade_product_id", "probability"],
            "conversion": ["opportunity_id", "dealer_id", "product_family", "stage", "quoted_value_usd", "probability"]}[kind] + APPLICABILITY
    w = {"replacement": "probability of buying the same family within 6 months",
         "aftermarket": "probability of a parts purchase within 3 months",
         "ptx": "ELIGIBLE opportunities only (compatible, not yet bought; unknown compatibility abstains); no purchase probability is supported",
         "conversion": "probability of winning within 3 months"}[kind]
    if population not in ("all", "no_family", "no_open") or (population != "all" and kind != "replacement"):
        raise ScopeError("invalid replacement population")
    def select(d):
        if population == "no_family":
            return d[d.family_open_quotes == 0]
        if population == "no_open":
            return d[d.open_opps == 0]
        return d
    if kind == "replacement":
        cols += ["family_open_quotes", "open_opps"]
        w += f" | {population} | review only, no qualified growth claim"
    if kind == "aftermarket":
        w += " | separate service propensity unsupported"
    cls = "synthetic_policy" if kind == "ptx" else "prediction"
    return _serve(scope, root, f"scores_{kind}", cols, limit, "probability", cls, [w, PROPENSITY, APPLICABLE], sort=["score", cols[0]], prepare=select)


def _unavailable(s, scope: Scope, reason: str) -> ToolResult:
    """An explicit state, never an invented explanation."""
    return ToolResult(data_build_id=s.build_id, error=f"explanation_unavailable: {reason}", warnings=["no contributions are shown for this record"])


def _on_demand(mdir: Path, kind: str, record_key: str):
    """Contributions for any scored record, from the saved model and its saved inputs; a reason string if impossible."""
    f = mdir / f"features_{kind}.parquet"
    if not f.exists():
        return "this ranker is a rule; inputs are stored for the top-ranked records only"
    d = _read(str(f))
    hit = d[d.record_key == record_key]
    if hit.empty:
        return f"{record_key!r} was not scored at this origin"
    if hit.action.iloc[0] == "withhold":
        return "the prediction was withheld as not applicable, so there is nothing to explain"
    model = joblib.load(mdir / "models.joblib")[kind]["model"]
    background = _read(str(mdir / f"features_{kind}_background.parquet"))
    g, base, scale = contributions(model, hit.iloc[[0]], background)
    return pd.DataFrame(explanation_rows(g, 0, hit.iloc[0], base, scale, record_key))


def explain_score(scope: Scope, kind: str, record_key: str, *, root: Path | None = None) -> ToolResult:
    """Why one ranked record scored as it did. `record_key` is the id columns joined by '|' (e.g. customer_id|product_family)."""
    if kind not in EXPLAINABLE:
        raise ScopeError(f"kind must be one of {EXPLAINABLE}")
    mdir, card = _bundle(scope, root)
    if kind == "winback":
        scores = _read(str(mdir / "winback.parquet"))
        if scores.loc[scores.customer_id == record_key, "probability"].dropna().empty:
            with _open(root) as session:
                return _unavailable(session, scope, "withheld or unknown customer")
    d = _read(str(mdir / f"explanations_{kind}.parquet"))
    hit = d[d.record_key == record_key].sort_values("rank")
    with _open(root) as s:
        _check_scope(s, scope)
        if hit.empty:
            hit = _on_demand(mdir, kind, record_key)
            if isinstance(hit, str):
                return _unavailable(s, scope, hit)
        rule = hit.contribution.isna().all()
        cols = [Column(name="rank", type="integer"), Column(name="feature", type="string"), Column(name="value", type="string"),
                Column(name="contribution", type="number"), Column(name="scale", type="string")]
        rows = [{k: _none(v) for k, v in r.items()} for r in hit[[c.name for c in cols]].to_dict("records")]
        ev = [EvidenceRecord(evidence_class="synthetic_policy" if rule else "attribution", metric=f"contribution:{r['feature']}",
                             value=r["value"] if rule else r["contribution"], unit=None, scope=scope, source_kind="synthetic",
                             data_build_id=card["data_build_id"], model_id=card["model_id"]) for r in rows[:5]]
        warn = ["ranked by a transparent rule; these are its inputs"] if rule else \
            ["contributions describe the model on synthetic data; they are not causes", "they add up on the model's own scale, before probability calibration"]
        return _result(s, root, cols, rows, ev, warn)


def list_growth_opportunities(scope: Scope, limit: int = 20, *, root: Path | None = None) -> ToolResult:
    return _serve(scope, root, "growth", ["kind", "customer_id", "dealer_id", "item", "probability", "value_usd", "expected_value_usd"], limit,
                  "expected_value_usd", "prediction",
                  ["expected value = probability x typical value: gross potential, not incremental revenue", "separate from dealer risk ranking"],
                  sort=["expected_value_usd", "customer_id"])


def list_inactive_customers(scope: Scope, limit: int = 20, *, root: Path | None = None) -> ToolResult:
    return _serve(scope, root, "winback", ["customer_id", "dealer_id", "months_inactive", "inactivity_ratio", "value_36m_usd", "probability", *APPLICABILITY], limit,
                  "probability", "prediction", ["eligible: quiet 12+ months and 1.5x the usual gap; probability of any transaction within 6 months",
                                                "this is likelihood of return, not the effect of contacting them",
                                                "customers quiet for longer than training ever saw are listed without a likelihood (material_ood)", APPLICABLE], sort=["probability", "customer_id"])


def historical_review(scope: Scope, limit: int = 20, *, root: Path | None = None) -> ToolResult:
    return _serve(scope, root, "winback", ["customer_id", "dealer_id", "months_inactive", "inactivity_ratio",
                  "value_36m_usd", *APPLICABILITY], limit, "value_36m_usd", "observation",
                  ["Withheld likelihood. Review by descending 36-month spend, then customer ID."],
                  sort=["value_36m_usd", "customer_id"], prepare=lambda d: d[d.probability.isna()])


def list_anomalies(scope: Scope, limit: int = 50, *, root: Path | None = None) -> ToolResult:
    return _serve(scope, root, "anomalies", ["dealer_id", "month", "demand_month", "direction", "observed", "expected", "z"], limit, "z",
                  "hypothesis", ["Monitor only. No automatic action.", "unusual lead volume against the dealer's usual share; a prompt to check, with low precision on labelled scenarios"],
                  sort=["month", "dealer_id"])


def find_trade_candidates(scope: Scope, limit: int = 20, *, root: Path | None = None) -> ToolResult:
    """Voluntary transfers of aged stock. Proposals only: nothing moves without both dealers' agreement."""
    return _serve(scope, root, "trades", ["unit_id", "from_dealer_id", "to_dealer_id", "product_family", "days_in_stock", "miles_assumed",
                                          "transport_usd", "expected_benefit_usd"], limit, "expected_benefit_usd", "hypothesis",
                  ["voluntary proposal; needs both dealers' consent", "distances, carrying rate and sale likelihood are assumptions"],
                  sort=["expected_benefit_usd", "unit_id"])


def review_allocation(scope: Scope, limit: int = 50, *, root: Path | None = None) -> ToolResult:
    return _serve(scope, root, "allocation", ["dealer_id", "territory_id", "product_family", "forecast_units", "stock_units", "planned_units",
                                              "gap_units", "flag"], limit, "gap_units", "prediction",
                  ["next 3 months: stock + planned allocation against forecast retail units; short <= -1 unit, surplus > 2x need",
                   "dealer figures are the territory forecast split by trailing sales share, not a dealer-family forecast (that model was rejected)"],
                  sort=["gap_units", "dealer_id"], ascending=True)


def get_market_summary(scope: Scope, *, root: Path | None = None) -> ToolResult:
    return _serve(scope, root, "territory", ["territory_id", "name", "dealers", "customers", "customer_acres", "retail_usd_12m", "retail_units_12m",
                                             "yoy_change", "units_per_1000_acres", "forecast_units_3m"], None, "retail_usd_12m", "observation",
                  ["synthetic geography; no competitor, market-share or coordinate data in this dataset"], sort=["territory_id"], ascending=True)


def simulate_scenario(scope: Scope, price_change_pct: float = 0.0, rate_change_points: float = 0.0, *, root: Path | None = None) -> ToolResult:
    """Price and financing what-if for the next 3 months, by product family."""
    mdir, card = _bundle(scope, root)
    base = _read(str(mdir / "scenario_base.parquet"))
    with _open(root) as s:
        _check_scope(s, scope)
        base = _filter(base, scope, s)
        r = ops.scenario(base, price_change_pct, rate_change_points, card["assumptions"]["scenario"])
        units = r.groupby("product_family")[["base_units", "scenario_units", "base_revenue_usd", "scenario_revenue_usd",
                                             "base_gross_margin_usd", "scenario_gross_margin_usd"]].sum()
        pay = r.groupby("product_family")[["base_monthly_payment_usd", "scenario_monthly_payment_usd"]].first()
        out = units.join(pay).reset_index()
        cols = [Column(name=c, type="string" if c == "product_family" else "number", unit="units" if c.endswith("units") else "USD" if c.endswith("usd") else None)
                for c in out.columns]
        rows = [{k: v if isinstance(v, str) else None if pd.isna(v) else round(float(v), 2) for k, v in x.items()} for x in out.to_dict("records")]
        ev = [EvidenceRecord(evidence_class="scenario_estimate", metric=f"scenario_revenue_usd:{x['product_family']}", value=x["scenario_revenue_usd"], unit="USD",
                             scope=scope, source_kind="assumption", data_build_id=card["data_build_id"], model_id=card["model_id"],
                             assumption_ids=["scenario.price_elasticity", "scenario.rate_elasticity_per_point"]) for x in rows]
        return _result(s, root, cols, rows, ev, [f"what-if, price {price_change_pct:+}% and rate {rate_change_points:+} points; elasticities are "
                                                 "assumptions, not measured effects, so this is not a prediction of customer response"])
