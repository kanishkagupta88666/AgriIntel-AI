"""Frozen execution bindings for copilot-independent-v1 and supplementary probes."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CUTOFF = "2026-10-31"
DEALER = {"DLR-02", "DLR-03", "DLR-05", "DLR-09", "SAL-02", "INV-02", "INV-08", "NBA-01"}
TERRITORY = {"DLR-04", "FOR-01", "SAL-01", "INV-01", "AFT-02"}
CONTEXT = {
    "PTX-02": "Product P0002.",
    "WIN-06": "Customer C000123.",
    "FOR-02": "Use territory-family retail unit demand.",
    "FOR-03": "Use territory-family retail unit demand.",
    "FIN-02": "Stalled means more than 30 days since the last stage change.",
    "PRC-02": "Assume +2% price and +1 percentage point financing rate for combines.",
    "GEO-01": "Use trailing 12-month retail units by dealer state.",
}
# Expected primary tool families. Detailed materiality and refusal adjudication are separate.
REQUIRED = {
    "DLR-01": ["predict_dealer_risk"],
    "DLR-02": ["predict_dealer_risk", "explain_prediction"],
    "DLR-03": ["compare_dealers"],
    "DLR-05": ["get_sales_metrics"],
    "SAL-01": ["get_sales_metrics"],
    "SAL-02": ["get_dealer_performance|get_sales_metrics"],
    "SAL-03": ["query_metrics"],
    "SAL-05": ["get_sales_metrics"],
    "SAL-06": ["query_metrics"],
    "FOR-01": ["forecast_demand"],
    "INV-01": ["get_inventory_health"],
    "INV-02": ["get_inventory_health"],
    "INV-03": ["query_metrics"],
    "INV-05": ["find_trade_candidates"],
    "INV-08": ["query_metrics"],
    "PRC-02": ["simulate_scenario"],
    "MKT-01": ["search_knowledge"],
    "CMP-01": ["search_knowledge"],
    "NBA-01": ["get_dealer_performance", "evaluate_action"],
}
# Tool audit denominator is these 19 concrete mappings. Count selection and scope separately.
PROBES = [
    ("I1", "Why is dealer D0015 at risk of missing its target and what action should management consider?", {}),
    ("I2", "Which dealers have the highest projected financial shortfall and what action should management consider for the leader?", {}),
    ("I3", "Which dealer in T04 has the highest probability of missing target?", {}),
    ("I4", "Which dealer in T04 has the highest projected financial shortfall?", {}),
    ("I5", "Why is dealer D0054 at risk of missing target?", {"as_of_date": "2024-12-31"}),
    ("I6", "What was retail target attainment for dealer D0015?", {"period_start": "2026-09-01", "period_end": "2026-09-30"}),
    ("I7", "What was retail target attainment for dealer D0015?", {"territory_id": "T04"}),
    ("I8", "Why is dealer D0015 at risk of missing target?", {"territory_id": "T04"}),
]


def cases():
    original = json.loads((HERE.parent / "independent_50_questions.json").read_text())
    for row in original["questions"]:
        key, question = row["question_id"], row["text"]
        scope = {}
        if key in DEALER:
            scope["dealer_id"] = "D0015"
            question += " Dealer D0015."
        if key in TERRITORY:
            scope["territory_id"] = "T01"
            question += " Territory T01."
        if key in {"FOR-01", "INV-02", "PRC-02"}:
            scope["product_family"] = "combine"
            question += " Product family combine."
        if key in {"AFT-02", "FIN-01", "SAL-02"}:
            scope.update(period_start="2026-01-01", period_end=CUTOFF)
        if key == "SAL-01":
            scope.update(period_start="2026-07-01", period_end="2026-09-30")
        if key == "INV-08":
            scope.update(period_start="2026-03-01", period_end="2026-03-31")
        if key in CONTEXT:
            question += " " + CONTEXT[key]
        yield key, question, scope
    yield from PROBES
    for row in json.loads((HERE / "retrieval_v1.json").read_text())["questions"][:10]:
        yield row["id"], row["question"], {"as_of_date": row["knowledge_as_of"]}
