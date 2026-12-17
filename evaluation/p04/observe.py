"""Capture v2 fallback responses locally, without credentials or paid calls."""
import json
import os
from pathlib import Path
from time import perf_counter

from evaluation.p04.questions_v1 import cases, CUTOFF, REQUIRED


def run():
    for variable in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        os.environ.pop(variable, None)
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    from agents.workflow import investigate
    from agents.llm import llm_available
    from contracts.models import Scope
    from mcp_server.client import shutdown_service
    assert not llm_available()
    folder = Path("logs/observed")
    folder.mkdir(parents=True, exist_ok=False)
    try:
        for ident, question, scope in cases():
            request = Scope.model_validate({"as_of_date": CUTOFF, **scope})
            begin = perf_counter()
            try:
                result = investigate(question, request)
            except Exception as exc:
                record = {"exception": type(exc).__name__}
            else:
                elapsed = round((perf_counter() - begin) * 1000, 2)
                record = result.model_dump(mode="json")
                tools = {t.tool for t in result.trace}
                if ident in REQUIRED:
                    record["selected"] = all(tools.intersection(key.split("|")) for key in REQUIRED[ident])
                record["elapsed_ms"] = elapsed
            (folder / f"{ident}.json").write_text(json.dumps(record))
            print(ident, record.get("route", record.get("exception")), record.get("elapsed_ms"), flush=True)
    finally:
        shutdown_service()


if __name__ == "__main__":
    run()
