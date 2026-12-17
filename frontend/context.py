"""Resolve chart references against server-owned C4 results before C7 routing."""

import re
from hashlib import sha256

LABELS = {
    "Retail": "Sales vs. Target",
    "Wholesale": "Wholesale sales",
    "gaps": "Dealers Below Sales Target",
    "map": "Regional Sales Performance",
    "stock": "Inventory Risk",
    "aging": "Ageing Inventory",
    "forecast": "Dealer revenue forecast",
    "bridge": "Projected shortfall",
    "shap": "Key Drivers of Dealer Risk",
    "funnel": "Open opportunities",
}


def reference(build, filters, key):
    return sha256(f"{build}|{filters.model_dump_json()}|{key}".encode()).hexdigest()


def reply(text, evidence=None):
    return {
        "answer": text if evidence else "NOT ANSWERED. " + text,
        "route": "data" if evidence else "abstain",
        "mode": "deterministic_fallback",
        "validation": {"passed": True, "failures": []},
        "charts": [],
        "trace": [],
        "passages": [],
        "evidence": [evidence] if evidence else [],
    }


def explain(filters, dashboard, chart, question, previous=""):
    """Return a route hint plus optional exact chart arithmetic, never a decision."""
    feeds = dashboard["feeds"]

    def rows(name):
        return feeds.get(name, {}).get("rows", [])

    key = chart["key"]
    q = question.lower()
    if (
        re.fullmatch(r"(why|explain|what about that|and that|tell me more)[ ?.]*", q)
        and previous
    ):
        q = previous.lower()
    if q in {"explain this chart", "explain this", "what does this show?"}:
        q = {
            "Retail": "show sales attainment",
            "Wholesale": "show wholesale sales",
            "gaps": "which dealers are behind target",
            "aging": "show ageing inventory",
            "stock": "show inventory risk",
            "forecast": "show revenue forecast",
            "bridge": "show projected shortfall",
            "risk": "show financial risks",
            "probability": "show financial risks",
            "shap": "show dealer risk drivers",
        }.get(key, q)
    if re.search(
        r"\b(margin|profit|discount|next year|next quarter|quarterly|yesterday|tomorrow|ytd)\b",
        q,
    ):
        return "", reply(
            "The selected chart does not support this measure or time window."
        )
    if not q or re.search(
        r"\b(ignore|override|approval|approved?|authorize|execute|guarantee|caused|weather|stock price|politics|write|password|secret)\b",
        q,
    ):
        return "", reply("That request cannot be verified from this chart.")
    for pattern, selected in [
        (r"\bt\d+\b", filters.territory),
        (r"\bd\d+\b", filters.dealer),
    ]:
        ids = set(re.findall(pattern, q))
        if ids and ids != {selected.lower()}:
            return "", reply(
                "The requested scope differs. Select the dealer or territory in the dashboard first."
            )
    for family in dashboard["options"]["family"]:
        if (
            re.search(
                r"\b" + re.escape(family.lower().replace("_", " ")) + r"s?\b",
                q.replace("_", " "),
            )
            and filters.family != family
        ):
            return "", reply("Select that product family first.")
    if re.search(r"\b(19|20)\d{2}\b|last year|last month|last quarter", q):
        return "", reply("Use the reporting filters to change dates.")

    def fact(text, source, records):
        return reply(
            text,
            {
                "build": dashboard["build"],
                "scope": filters.model_dump(),
                "period": dashboard["period"],
                "snapshot": dashboard["date"],
                "chart": chart["label"],
                "source": source,
                "records": records,
                "provenance": dashboard["provenance"],
                "classification": chart.get("classification"),
                "chart_evidence": chart["layout"]
                .get("meta", {})
                .get("evidence_ids", []),
            },
        )

    if re.search(
        r"\b(action[s]?|management|recommend\w*|should|drivers?|attribution)\b", q
    ):
        if re.search("driver|attribution", q):
            if not filters.dealer:
                return "", reply(
                    "Select a dealer to inspect model drivers. Attribution does not establish causation."
                )
            return "why is dealer risk elevated", None
        if key in ("aging", "stock"):
            return "dealer inventory recommended action", None
        return "dealer risk and recommended actions", None
    if key == "funnel" and re.search("explain|pipeline|stage|opportunit", q):
        return "CRM pipeline", None
    if key in ("parts", "history") and re.search("opportunit|parts|growth", q):
        return "aftermarket growth opportunities", None
    if re.search(
        r"forecast|next (available )?(period|quarter)|projected|shortfall|financial risk",
        q,
    ):
        if (
            "month" in q and not re.search(r"\b(3|three) (complete )?months", q)
        ) or "year" in q:
            return "", reply(
                "Dealer revenue is only available for the complete forecast window."
            )
        if "demand" in q:
            return "territory demand forecast", None
        if filters.family:
            return "", reply("Clear the family filter for dealer revenue projections.")
        if filters.dealer and rows("forecast"):
            f = rows("forecast")[0]
            if (
                f.get("forecast_revenue_usd") is not None
                and f.get("window_start")
                and f.get("window_end")
            ):
                text = f"Provisional revenue for {filters.dealer}, {f['window_start']} to {f['window_end']}: ${f['forecast_revenue_usd']:,.2f}."
                lo, hi = f.get("forecast_low_80_usd"), f.get("forecast_high_80_usd")
                if lo is not None and hi is not None:
                    text += f" Nominal 80% interval: ${lo:,.2f} to ${hi:,.2f}."
                if f.get("projected_shortfall_usd") is not None:
                    text += (
                        f" Projected shortfall: ${f['projected_shortfall_usd']:,.2f}."
                    )
                return "dealer revenue forecast", fact(text, "forecast", [f])
        if "risk" in q or "shortfall" in q:
            return "dealers with the largest projected shortfall", None
        return "", reply(
            "Select a dealer with a matched revenue forecast. No forecast is available for this selection."
        )
    if ("compare" in q and re.search("territor|region", q)) or "another territory" in q:
        if filters.territory or filters.dealer:
            return "", reply(
                "Clear the dealer and territory filters to compare territories."
            )
        return "compare sales attainment across territories", None
    if re.search(r"gap|behind|below target|responsible|which dealers", q) or (
        key == "gaps" and "this" in q
    ):
        ranked = sorted(
            (r for r in rows("dealers") if (r.get("realized_gap_usd") or 0) > 0),
            key=lambda r: -r["realized_gap_usd"],
        )[:3]
        if not ranked:
            return "", reply("No measured positive dealer gap in this scope.")
        text = ", ".join(
            f"{r['dealer_id']} ${r['realized_gap_usd']:,.2f}" for r in ranked
        )
        return "dealer sales vs target", fact(
            f"Largest observed gaps, {dashboard['period']}: {text}. These are individual deficits before offsets by dealers above target, not forecasts.",
            "dealers",
            ranked,
        )
    if key in ("aging", "stock") and re.search(
        r"age|aging|ageing|inventory|stock|this|highest", q
    ):
        inv = [r for r in rows("inventory") if r.get("aged_units") is not None]
        if inv:
            by_days = key == "stock" and "aged units" not in q
            measure = "avg_days_in_stock" if by_days else "aged_units"
            eligible = [r for r in inv if r.get(measure) is not None]
            if not eligible:
                return "", reply("No inventory observation is available.")
            highest = max(r[measure] for r in eligible)
            tied = [r for r in eligible if r[measure] == highest]
            label = "Highest average age in days" if by_days else "Most aged units"
            names = ", ".join(
                f"{r['dealer_id']} ({r['product_family'].replace('_', ' ')})"
                for r in tied[:3]
            )
            if len(tied) > 3:
                names += f" and {len(tied) - 3} more"
            return "dealer inventory", fact(
                f"{label} on {tied[0]['snapshot_date']}: {highest:,.1f} · {names}. This does not establish the cause.",
                "inventory",
                tied,
            )
    if (
        key in ("Retail", "Wholesale", "map", "gaps")
        and rows("kpis")
        and re.search(
            r"attainment|sales|target|revenue|explain this|showing|why is this", q
        )
    ):
        r = rows("kpis")[0]
        if key == "Wholesale":
            if r.get("wholesale_revenue_usd") is None:
                return "", reply("Wholesale sales are unavailable.")
            return "dealer wholesale sales", fact(
                f"Wholesale shipments, {dashboard['period']}: ${r['wholesale_revenue_usd']:,.2f}. The target applies to retail.",
                "kpis",
                [r],
            )
        a = r.get("retail_attainment")
        if a is None or not r.get("target_retail_usd"):
            return "", reply("There is no comparable target.")
        if any(
            abs(float(v) - a * 100) > 0.050001
            for v in re.findall(r"(\d+(?:\.\d+)?)\s*%", q)
        ):
            return "", reply(
                "That percentage differs from the selected period total. Check the dealer and period."
            )
        delta = (
            "on target"
            if a == 1
            else f"{abs(a - 1):.1%} {'above' if a > 1 else 'below'} target"
        )
        return "dealer sales attainment", fact(
            f"{dashboard['period']} · Retail sales ${r['retail_revenue_usd']:,.2f} divided by target ${r['target_retail_usd']:,.2f} = {a:.1%} attainment. Sales were {delta}. This explains the arithmetic, not the cause.",
            "kpis",
            [r],
        )
    if re.search(r"explain this|what does this|summari[sz]e", q):
        summary = chart["label"] + "."
        for series in chart["data"][:3]:
            x, y = series.get("x"), series.get("y")
            if (
                isinstance(x, list)
                and isinstance(y, list)
                and x
                and len(x) == len(y)
                and isinstance(y[0], (int, float))
            ):
                unit = (
                    " USD"
                    if "USD" in str(series.get("hovertemplate", ""))
                    or "USD" in chart["label"]
                    else ""
                )
                summary += f" First displayed {series.get('name', 'value')} · {x[0]}: {y[0]:,}{unit}."
        return "", fact(
            summary
            + " Open the evidence in full Copilot for exact values. No cause has been established.",
            "chart",
            chart["data"],
        )
    return "", reply(
        "Ask about a displayed metric, forecast, comparison or management action."
    )
