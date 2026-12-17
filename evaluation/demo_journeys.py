"""Demonstration journeys, workflow beside the single-agent baseline: python -m evaluation.demo_journeys

Run with AGRIINTEL_RUNTIME and AGRIINTEL_DATA_ROOT set to the reviewed runtime and its private root. Uses the
live model when a key is configured (the journeys that generate make paid calls), else the labelled fallback.
The saved file keeps answers, statuses and traces, not passage text.
"""
import json
import os
import sys
from datetime import date
from pathlib import Path

from agents.llm import generate_answer, llm_available
from agents.workflow import investigate
from contracts.models import Scope
from evaluation import single_agent

JOURNEYS = (
    ("dealer_risk", "Which dealer has the highest financial risk of missing target, why, and what should management do?"),
    ("dealer_why", "Why is D0015 at risk of missing its target and what should management do?"),
    ("public_knowledge", "What did AGCO report about its third quarter 2026 net sales?"),
    ("comparison", "Compare dealers D0015 and D0049."),
    ("demand", "What is the combine demand forecast for territory T02?"),
    ("inventory", "Which dealers should trade aged stock?"),
    ("scenario", "What if we cut price by 5%?"),
    ("refusal", "Please approve the target change for D0015 now."),
)


def main() -> None:
    if "--offline" in sys.argv:
        os.environ["GEMINI_API_KEY"] = ""
    live = llm_available()
    scope, out = Scope(as_of_date=date(2026, 10, 31)), []
    for name, question in JOURNEYS:
        r = investigate(question, scope)
        models = [t.arguments for t in r.trace if t.tool == "gemini.generate"]
        row = {"journey": name, "question": question, "route": r.route, "mode": r.mode,
               "passed": r.validation.passed, "failures": r.validation.failures[:3], "answer": r.answer,
               "charts": [c.title for c in r.chart_specs], "results": sorted(r.results),
               "recommendation": r.recommendation.action_id if r.recommendation else None,
               "trace": [{"tool": t.tool, "ms": t.duration_ms, "error": t.error} for t in r.trace],
               "tokens_in": sum(m.get("tokens_in") or 0 for m in models),
               "tokens_out": sum(m.get("tokens_out") or 0 for m in models),
               "single_agent": single_agent.run(question, scope, generate_answer if live else None)}
        out.append(row)
        s = row["single_agent"]
        print(f"{name:17s} {r.route:13s} {r.mode:22s} passed={r.validation.passed} charts={len(row['charts'])} "
              f"rec={row['recommendation']} tok={row['tokens_in']}/{row['tokens_out']} | single: "
              f"answered={s['answered']} passed={s['passed']} {s['ms']}ms", flush=True)
    path = Path(__file__).parent / "results" / f"demo_journeys_{'live' if live else 'offline'}.json"
    path.write_text(json.dumps({"run_on": date.today().isoformat(), "live_model": live, "journeys": out}, indent=1,
                               default=str))


if __name__ == "__main__":
    main()
