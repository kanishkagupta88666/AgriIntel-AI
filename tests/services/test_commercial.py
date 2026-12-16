"""Priority rule (hand calculated), services on the dev snapshot, and the version-aware cache."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from contracts.models import Scope
from services import commercial as C
from services.cache import QueryCache
from services.metrics import ScopeError


def frame(**kw):
    base = dict(expected_shortfall_usd=100.0, projected_shortfall_usd=200.0, risk_probability=0.8, first_month_target_share=1 / 3,
                floorplan_60d=0, stock_units=10, pipe_due_value_usd=100.0, pipe_value_usd=100.0)
    return pd.DataFrame([base | kw])


def test_priority_hand_calculation():
    r = C.priority_scores(frame(), 0.5).iloc[0]
    assert r.urgency == pytest.approx(0.25)              # (min(1/3*1.5,1)=0.5 + 0) / 2
    assert r.actionability == pytest.approx(0.5)         # 100 reachable / 200 shortfall
    assert r.priority_score == pytest.approx(100 * 0.625 * 0.75)
    assert r.gate_status == "actionable"


@pytest.mark.parametrize("kw,status", [({"risk_probability": 0.2}, "monitor"), ({"expected_shortfall_usd": np.nan}, "insufficient_evidence"),
                                       ({"expected_shortfall_usd": 0.0}, "no_exposure")])
def test_gate(kw, status):
    assert C.priority_scores(frame(**kw), 0.5).iloc[0].gate_status == status


def test_exposure_is_not_multiplied_by_probability():
    a, b = (C.priority_scores(frame(risk_probability=p), 0.5).iloc[0].priority_score for p in (0.6, 0.99))
    assert a == b


def test_services_on_the_dev_snapshot(dev_models_root):
    root, _ = dev_models_root
    s = Scope(as_of_date=date(2026, 10, 31))
    top = C.rank_priorities(s, 3, root=root)
    assert [r["rank"] for r in top.rows] == [1, 2, 3] and top.freshness == "current"
    cmp = C.compare_dealers(s, root=root)
    vals = [r["attainment"] for r in cmp.rows if r["attainment"] is not None]
    assert vals == sorted(vals)
    crm = C.get_crm_stage_metrics(s, root=root)
    assert {r["metric"] for r in crm.rows} >= {"open_opportunities", "win_rate_closed_12m"}
    with pytest.raises(ScopeError):
        C.compare_dealers(s, ["D9999"], root=root)
    with pytest.raises(C.ModelUnavailable):
        C.forecast_demand(s, root=root)          # no demand model in this root: fail closed, no stand-in


def test_cache_hits_invalidates_and_never_caches_errors(dev_models_root, tmp_path):
    root, _ = dev_models_root
    cache, s = QueryCache(), Scope(as_of_date=date(2026, 10, 31))
    a, b = cache.call(C.compare_dealers, s, root=root), cache.call(C.compare_dealers, s, root=root)
    assert a.rows == b.rows and (cache.hits, cache.misses) == (1, 1)
    a.rows.clear()
    assert cache.call(C.compare_dealers, s, root=root).rows             # callers cannot corrupt the cached value
    with pytest.raises(ScopeError):
        cache.call(C.compare_dealers, s, ["D9999"], root=root)
    assert cache.stats()["entries"] == 1
    assert cache.warm([(C.compare_dealers, s, (["D9999"],))], root=root)["failed"]
    cache._version = ("an older snapshot",)
    cache.call(C.compare_dealers, s, root=root)
    assert cache.invalidations == 1 and cache.misses == 2       # failed calls are not counted as misses


def test_unpublished_snapshot_reports_unknown_freshness(dev_models_root, tmp_path):
    """A preview root has published_at null: the answer is served, and never labelled current."""
    import json
    import shutil
    root, _ = dev_models_root
    shutil.copytree(root / "gold", tmp_path / "gold")
    p = tmp_path / "gold" / "active.json"
    p.write_text(json.dumps(json.loads(p.read_text()) | {"published_at": None}))
    assert C.compare_dealers(Scope(as_of_date=date(2026, 10, 31)), root=tmp_path).freshness == "unknown"


def test_cache_respects_its_memory_limit_and_ttl(dev_models_root):
    root, _ = dev_models_root
    s, now = Scope(as_of_date=date(2026, 10, 31)), [0.0]
    one = len(C.compare_dealers(s, root=root).model_dump_json())
    cache = QueryCache(max_bytes=int(one * 1.5), ttl_seconds=10, clock=lambda: now[0])
    cache.call(C.compare_dealers, s, root=root)
    cache.call(C.get_crm_stage_metrics, s, root=root)
    cache.call(C.rank_priorities, s, 3, root=root)
    assert cache.stats()["bytes"] <= cache.max_bytes
    now[0] = 11.0
    before = cache.misses
    cache.call(C.rank_priorities, s, 3, root=root)          # expired
    assert cache.misses == before + 1


def test_explanations_name_only_explainable_rankers():
    from services import opportunities as O
    with pytest.raises(ScopeError):
        O.explain_score(Scope(as_of_date="2026-10-31"), "churn", "x")
