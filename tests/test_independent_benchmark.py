import json
from pathlib import Path

from contracts.models import BenchmarkQuestion


ROOT = Path(__file__).resolve().parents[1]


def test_independent_50_question_benchmark_is_versioned_and_valid():
    p = ROOT / "src" / "evaluation" / "independent_50_questions.json"
    data = json.loads(p.read_text())
    assert data["benchmark_id"] == "copilot-independent-v1"
    assert data["source_author"] == "independent"
    assert len(data["questions"]) == 50
    ids = [q["question_id"] for q in data["questions"]]
    assert len(set(ids)) == 50
    for q in data["questions"]:
        BenchmarkQuestion(**q, source_author=data["source_author"], schema_version=data["schema_version"])
