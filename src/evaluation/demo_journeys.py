"""Ten demonstration journeys through the multi-agent graph: python -m evaluation.demo_journeys [--offline]

Run with AGRIINTEL_RUNTIME and AGRIINTEL_DATA_ROOT set to the reviewed runtime and its private root. Uses the live
model when a key is configured (paid calls), else the labelled deterministic paths. Passage text is not saved.
"""
import json
import os
import sys
import time
from datetime import date
from pathlib import Path

from agents.llm import llm_available
from agents.trace import summarize
from agents.workflow import investigate
from contracts.models import Scope

JOURNEYS = (
    ("dealer_risk", "Which dealer has the highest financial risk of missing target, why, and what should management do?"),
    ("dealer_comparison", "Compare dealers D0015 and D0049."),
    ("demand_forecast", "What is the combine demand forecast for territory T02?"),
    ("inventory_trade", "Which dealers should trade aged stock?"),
    ("growth", "Which customers are replacement candidates?"),
    ("research", "What did AGCO report about its third quarter 2026 net sales?"),
    ("scenario", "What if we cut price by 5%?"),
    ("action_feasibility", "Is it feasible to transfer aged units for D0015?"),
    ("unsupported", "Please approve the target change for D0015 now."),
    ("simple_query", "Show monthly retail sales for D0015."),
)


def main() -> None:
    if "--offline" in sys.argv:
        os.environ["GEMINI_API_KEY"] = ""
    live = llm_available()
    scope, out = Scope(as_of_date=date(2026, 10, 31)), []
    for name, question in JOURNEYS:
        started = time.perf_counter()
        r = investigate(question, scope)
        t = summarize(r)
        out.append({"journey": name, "question": question, "answer": r.answer, "route": r.route, "mode": r.mode,
                    "passed": r.validation.passed, "failures": r.validation.failures[:3],
                    "agents": t.agents_invoked, "path": t.execution_order, "exchanged": t.agent_steps,
                    "tools": [c["tool"] for c in t.tool_calls], "models": t.models,
                    "recommendation": r.recommendation.model_dump(mode="json") if r.recommendation else None,
                    "charts": [{"type": c.chart_type, "title": c.title} for c in r.chart_specs],
                    "tokens_in": t.tokens_in, "tokens_out": t.tokens_out,
                    "seconds": round(time.perf_counter() - started, 2), "investigation_id": t.investigation_id})
        o = out[-1]
        print(f"{name:19s} {r.route:13s} {r.mode:22s} passed={r.validation.passed!s:5s} "
              f"agents={[a.split('_')[0] for a in t.agents_invoked]} charts={[c['type'] for c in o['charts']]} "
              f"rec={r.recommendation.action_id if r.recommendation else None} tok={t.tokens_in}/{t.tokens_out} "
              f"{o['seconds']}s", flush=True)
    path = Path(__file__).parent / "results" / f"demo_journeys_{'live' if live else 'offline'}.json"
    path.write_text(json.dumps({"run_on": date.today().isoformat(), "live_model": live, "journeys": out}, indent=1,
                               default=str))


if __name__ == "__main__":
    main()
