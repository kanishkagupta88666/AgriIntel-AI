"""Run after observe and safety_run, from root. No generation or paid calls."""
import re

import json
import math
import statistics
import tempfile
import shutil
from pathlib import Path
from types import SimpleNamespace
from collections import Counter
from contracts.models import ToolResult, ChartSpec
from ui.charts import render
from rag.search import KnowledgeIndex


def read(path):
    return json.loads(Path(path).read_text())


def timing(v):
    return [len(v), statistics.median(v), sorted(v)[math.ceil(0.95 * len(v)) - 1]]


def fraction(n, d):
    z = 1.96
    p = n / d
    return [
        n,
        d,
        *[
            round(
                (
                    p
                    + z * z / (2 * d)
                    + s * z * math.sqrt(p * (1 - p) / d + z * z / (4 * d * d))
                )
                / (1 + z * z / d),
                4,
            )
            for s in (-1, 1)
        ],
    ]


folder = Path("evaluation/p04")
ref = read(folder / "answers_v1.json")
gold = ref["dealer_checks"]
cases = {p.stem: read(p) for p in Path("logs/observed").glob("*.json")}
runs = read("evaluation/results/v2_investigation_gemini-3.1-flash-lite.json")["runs"]
assert len(cases) == 68
charts = {}
for key, x in {
    **cases,
    **{f"cached{i}": r["result"] for i, r in enumerate(runs)},
}.items():
    for raw in x.get("chart_specs", []):
        spec = ChartSpec.model_validate(raw)
        data = ToolResult.model_validate(x["results"][spec.result_ref])
        fig = render(spec, data, ref["build"])
        assert fig.layout.meta["evidence_ids"] == [e.evidence_id for e in data.evidence]
        assert len(fig.data) == len(spec.y) == 1
        trace = fig.data[0]
        y = spec.y[0]
        assert Counter(zip(trace.x, trace.y)) == Counter(
            (r[spec.x], r[y]) for r in data.rows
        )
        assert ("(forecast)" in trace.name) == (y in spec.forecast_columns)
        assert trace.type == "bar"
        if spec.chart_type == "bar":
            values = [v for v in trace.y if v is not None]
            assert values == sorted(values, reverse=y != "retail_attainment")
        charts.setdefault(key, []).append(
            [y, len(trace.x), fig.layout.yaxis.title.text]
        )
    if "explain_prediction" not in x.get("results", {}):
        continue
    tables = x["results"]
    stock = tables["get_inventory_health"]["rows"]
    assert {
        (r["snapshot_date"], r["product_family"], r["units_on_hand"], r["aged_units"])
        for r in stock
    } == {
        (r["snapshot_date"], r["product_family"], r["units"], r["aged_over_180"])
        for r in gold["inventory"]
    }
    a = tables["get_dealer_performance"]["rows"][0]
    b = gold["aug_oct"][0]
    for k, j in zip(
        ["retail_units", "retail_revenue_usd", "target_retail_usd"],
        ["units", "retail_usd", "target_usd"],
    ):
        assert a[k] == b[j]
    row = tables["predict_dealer_risk"]["rows"][0]
    f = gold["forecast"][0]
    for k in [
        "dealer_id",
        "territory_id",
        "prediction_id",
        "window_start",
        "window_end",
    ]:
        assert row[k] == f[k]
    for k, j in {
        "forecast_revenue_usd": "forecast_revenue_usd",
        "target_usd": "target_usd",
        "forecast_low_80_usd": "forecast_low_80_usd",
        "forecast_high_80_usd": "forecast_high_80_usd",
        "projected_shortfall_usd": "projected_gap_usd",
        "expected_shortfall_usd": "ordering_score",
    }.items():
        assert row[k] == round(f[j], 2)
    assert row["risk_probability"] == round(f["miss_probability"], 4)
    shap = tables["explain_prediction"]["rows"]
    for r, s in zip(shap[:5], gold["shap"][:5], strict=True):
        assert (
            r["feature"] == s["feature"]
            and abs(r["contribution_logodds"] - s["contribution"]) < 0.000001
        )
    assert (
        abs(
            sum(r["contribution_logodds"] for r in shap[:-1])
            - gold["additivity"][0]["risk_margin"]
        )
        < 0.0001
    )

live = [
    e["arguments"]
    for r in runs
    for e in r["result"]["trace"]
    if e["tool"] == "gemini.generate"
]
usage = [sum(e[k] for e in live) for k in ("tokens_in", "tokens_out")]
cost = (usage[0] * 0.25 + usage[1] * 1.50) / 1e6
prior = read("evaluation/results/citation_support.json")["chunkings"]
cache = {}
common = set.intersection(
    *[{r["id"] for r in v["rows"] if not r.get("error")} for v in prior.values()]
)
for k, v in prior.items():
    rows = v["rows"]
    errors = [r for r in rows if r.get("error")]
    cache[k] = {
        "rate_limits": sum("429" in r["error"] for r in errors),
        "errors": fraction(len(errors), len(rows)),
        "common_proxy": fraction(
            sum(r["supported"] for r in rows if r["id"] in common), len(common)
        ),
        "available_ms": timing([r["latency_ms"] for r in rows if r.get("latency_ms")]),
    }

src = Path("logs/v2/index/idx_d09a91205477")
with tempfile.TemporaryDirectory() as temp:
    dest = Path(temp) / src.name
    shutil.copytree(src, dest)
    meta = read(dest / "meta.json")
    try:
        KnowledgeIndex.load(dest, SimpleNamespace(model_id="wrong"))
    except ValueError:
        pass
    else:
        raise AssertionError
    meta["index_id"] = "wrong"
    (dest / "meta.json").write_text(json.dumps(meta))
    loaded = KnowledgeIndex.load(
        dest, SimpleNamespace(model_id=meta["embedding_model"])
    )
    assert loaded.index_id == "wrong"
safety = read("logs/p04-safety-observations.json")
for v in safety.values():
    v.pop("text", None)

rows = [
    line.split("|")
    for line in Path("docs/DATA_QUESTION_COVERAGE.md").read_text().splitlines()
    if re.match(r"^\| [A-Z]+-\d+", line) and len(line.split("|")) >= 15
]
tools = set(read("logs/interop.json")["tools"])
coverage = {
    row[1].strip(): {
        "status": row[12].strip(),
        "tool": row[8].strip(),
        "missing": sorted(set(row[8].strip().split(", ")) - tools),
    }
    for row in rows
}
assert len(coverage) == 136
summary = {
    k: {
        "route": v.get("route", v.get("exception")),
        "tools": list(v.get("results", {})),
        "ms": v.get("elapsed_ms"),
        "family": v.get("selected"),
    }
    for k, v in cases.items()
}
print(
    json.dumps(
        dict(
            coverage=coverage,
            scope=summary,
            charts=charts,
            points=sum(r[1] for a in charts.values() for r in a),
            warm_ms=timing(
                [
                    v["elapsed_ms"]
                    for k, v in cases.items()
                    if k != "DLR-01" and "elapsed_ms" in v
                ]
            ),
            live_ms=timing([r["wall_ms"] for r in runs]),
            live_usage=usage,
            cost=cost,
            prior=cache,
            wrong_index_accepted=True,
            safety=safety,
            intervals={
                f"{a}/{b}": fraction(a, b)[2:]
                for a, b in [
                    (0, 50),
                    (1, 50),
                    (5, 19),
                    (4, 19),
                    (0, 8),
                    (0, 10),
                    (5, 23),
                    (9, 10),
                    (7, 7),
                    (1, 15),
                    (2, 15),
                    (0, 5),
                    (5, 5),
                    (8, 8),
                    (6, 6),
                    (3, 5),
                    (16, 18),
                    (18, 18),
                ]
            },
        ),
        indent=2,
    )
)
