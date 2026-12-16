"""Comparisons for anomaly detection, dealer priority ranking, trade optimisation and scenarios. SYNTHETIC data.

    python -m models.study.ops_study --scenarios DIR

The S7 injection builds in DIR (seeds 42, 7, 2026) have all been inspected, so they are DEVELOPMENT cases here. No
independent confirmation exists: new stress datasets need authorization (blocked).
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, linear_sum_assignment, linprog, milp
from sklearn.ensemble import IsolationForest

from contracts.models import Scope
from models import candidate_run, data, operations as ops
from models.candidates import CONFIG
from models.opportunity_run import operating_frames
from models.study.classify import SEED, study_dir
from services import commercial

# ------------------------------------------------------------------ anomaly detectors: one score per dealer-month


def lead_matrix(op: pd.DataFrame) -> pd.DataFrame:
    return op.groupby([op.created_on.dt.to_period("M"), "dealer_id"]).size().unstack(fill_value=0).sort_index()


def detector_scores(m: pd.DataFrame) -> dict:
    """Signed scores, each using only months up to the scored month."""
    past = m.shift(1)
    mean, std = past.rolling(12, min_periods=12).mean(), past.rolling(12, min_periods=12).std()
    med = past.rolling(12, min_periods=12).median()
    mad = past.rolling(12, min_periods=12).apply(lambda x: np.median(np.abs(x - np.median(x))), raw=True)
    season = m - m.shift(12)
    ewma = past.ewm(alpha=0.3, min_periods=12).mean()
    share = (past.rolling(12, min_periods=12).sum()).div(past.rolling(12, min_periods=12).sum().sum(axis=1), axis=0)
    expected = share.mul(m.sum(axis=1), axis=0)
    r2 = (m - expected) ** 2 / expected.where(expected > 0)
    phi = (r2.median(axis=1) / 0.455).clip(lower=1.0)
    out = {"fixed ratio to trailing mean": np.log((m + 1) / (mean + 1)),
           "rolling z-score": (m - mean) / std.clip(lower=1),
           "median absolute deviation": (m - med) / (1.4826 * mad).clip(lower=1),
           "seasonal residual": (season - season.shift(1).rolling(12, min_periods=6).mean()) / season.shift(1).rolling(12, min_periods=6).std().clip(lower=1),
           "EWMA residual": (m - ewma) / std.clip(lower=1),
           "peer-share z (current)": (m - expected) / np.sqrt(expected.mul(phi, axis=0))}
    X = pd.concat({k: v.stack() for k, v in out.items()}, axis=1).dropna()
    months = X.index.get_level_values(0)
    iso = pd.Series(np.nan, index=X.index)
    for mm in sorted(months.unique())[6:]:
        f = IsolationForest(n_estimators=100, random_state=SEED).fit(X[months < mm])
        iso[months == mm] = -f.score_samples(X[months == mm])
    out["isolation forest"] = iso.unstack()
    return out


def anomaly_study(work: Path) -> dict:
    sets = {}
    for seed in (42, 7, 2026):
        meta = json.loads((work / f"s{seed}.json").read_text())
        d = Path(meta["dir"])
        op = pd.read_parquet(d / "crm_opportunity.parquet", columns=["dealer_id", "created_on"])
        op["created_on"] = pd.to_datetime(op.created_on)
        ids = pd.read_parquet(d / "dealer.parquet").dealer_id.tolist()
        m = lead_matrix(op)
        common = pd.period_range("2023-07", m.index.max(), freq="M")   # first month every detector can score
        scores = {n: s.reindex(common) for n, s in detector_scores(m).items()}
        sets[seed] = {"scores": scores, "truth": [(ids[i], pd.Period(mm, "M")) for i, mm, _ in meta["injections"]], "months": len(common), "series": m}
    months = sum(v["months"] for v in sets.values())
    out = {"role": "development (all three injection sets inspected earlier)", "confirmation": "blocked: needs authorized, sealed new scenarios",
           "alert_budgets_per_month": [0.25, 0.5, 1.0], "detectors": {}}
    for name in sets[42]["scores"]:
        pooled = np.concatenate([np.abs(v["scores"][name].to_numpy()).ravel() for v in sets.values()])
        pooled = np.sort(pooled[np.isfinite(pooled)])[::-1]
        row = {}
        for budget in out["alert_budgets_per_month"]:
            thr = float(pooled[min(int(budget * months), len(pooled) - 1)])
            found = injected = flags_n = true_flags = 0
            delays, per_seed = [], {}
            for seed, v in sets.items():
                st = v["scores"][name].stack().dropna()
                st = st[st.abs() > thr]
                flags = [(d, m) for m, d in st.index]
                r = ops.score_anomalies(flags, v["truth"], v["months"])
                per_seed[str(seed)] = r
                found, injected, flags_n, true_flags = found + r["found"], injected + r["injected"], flags_n + r["flags"], true_flags + r["true_flags"]
                for dealer, month in v["truth"]:
                    hits = [(month - f).n for d, f in flags if d == dealer and 1 <= (month - f).n <= 3]
                    delays += [max(hits)] if hits else []
            pr, rc = true_flags / max(flags_n, 1), found / injected
            row[str(budget)] = {"threshold": thr, "event_precision": pr, "event_recall": rc, "event_f1": 2 * pr * rc / (pr + rc) if pr + rc else 0.0,
                                "flags": flags_n, "false_alerts_per_dealer_month": (flags_n - true_flags) / (months * 120),
                                "median_lead_months_before_demand": float(np.median(delays)) if delays else None, "per_seed": per_seed}
        top = []
        for seed, v in sets.items():
            st = v["scores"][name].stack().dropna()
            st = st.reindex(st.abs().sort_values(ascending=False).index).head(len(v["truth"]))
            top.append(ops.score_anomalies([(d, m) for m, d in st.index], v["truth"], v["months"])["precision"])
        row["precision_of_most_severe_n"] = float(np.mean(top))
        out["detectors"][name] = row
    ex = sets[7]
    dealer = ex["truth"][0][0]
    out["timeline_example"] = {"seed": 7, "dealer_id": dealer, "months": [str(x) for x in ex["series"].index], "leads": ex["series"][dealer].tolist(),
                               "injected_demand_months": [str(m) for d, m in ex["truth"] if d == dealer]}
    return out


# ------------------------------------------------------------------ dealer priority ranking


def ranking_study(root: Path) -> dict:
    active = json.loads((root / "gold" / "active.json").read_text())
    p = pd.read_parquet(root / "models" / active["risk_model_id"] / "predictions.parquet")
    card = json.loads((root / "models" / active["risk_model_id"] / "card.json").read_text())
    out = {"objective": "share of the best achievable realized 3-month shortfall captured by the dealers a manager can review (top K)",
           "note": "validation origins are the comparison evidence; test origins were inspected before this study"}
    for role, label in (("validation (used for selection)", "validation"), ("test", "test")):
        d0 = p[(p.evaluation_role == role) & p.realized_shortfall_usd.notna()]
        rows, tops = {}, {}
        rng = np.random.default_rng(SEED)
        for as_of, g in d0.groupby("as_of"):
            r = pd.DataFrame(commercial.rank_priorities(Scope(as_of_date=pd.Timestamp(as_of).date()), 10_000, weighted=True, root=root).rows).set_index("dealer_id")
            u, a = g.dealer_id.map(r.urgency).to_numpy(), g.dealer_id.map(r.actionability).to_numpy()
            es, pr, sh = g.expected_shortfall_usd.to_numpy(), g.risk_probability.to_numpy(), g.projected_shortfall_usd.to_numpy()
            methods = {"expected shortfall": es, "projected shortfall": sh, "probability": pr, "probability x projected shortfall": pr * sh,
                       "exposure x urgency": es * (0.5 + 0.5 * u), "exposure x actionability": es * (0.5 + 0.5 * a), "priority-1.0 (gated)": -g.dealer_id.map(r["rank"]).to_numpy(float),
                       "gate on probability, then expected shortfall": np.where(pr >= card["threshold"], 1e12, 0) + es, "random": rng.random(len(g))}
            real = g.realized_shortfall_usd.to_numpy()
            for n, s in methods.items():
                order = np.argsort(-s, kind="stable")
                for k in (3, 10, 20):
                    disc = 1 / np.log2(np.arange(2, k + 2))
                    ideal = np.sort(real)[::-1][:k]
                    rows.setdefault((n, k), []).append((real[order[:k]].sum() / ideal.sum(), (real[order[:k]] > 0).mean(), (real[order[:k]] * disc).sum() / (ideal * disc).sum()))
                tops.setdefault(n, []).append(set(g.dealer_id.to_numpy()[order[:10]]))
        out[label] = {}
        for (n, k), v in rows.items():
            a = np.array(v)
            out[label].setdefault(n, {})[f"top{k}"] = {"shortfall_capture": float(a[:, 0].mean()), "precision": float(a[:, 1].mean()), "ndcg": float(a[:, 2].mean())}
        for n, t in tops.items():
            out[label][n]["top10_stability_jaccard"] = float(np.mean([len(x & y) / len(x | y) for x, y in zip(t, t[1:])])) if len(t) > 1 else None
        out[label]["origins"] = int(d0.as_of.nunique())
    return out


# ------------------------------------------------------------------ trade optimisation


def solve(method: str, w: np.ndarray):
    """Returns (pairs, objective) for a benefit matrix w (units x slots), each unit and slot used at most once."""
    n, m = w.shape
    if method == "no action":
        return [], 0.0
    if method == "greedy":
        used_i, used_j, pairs = set(), set(), []
        for v, i, j in sorted(((w[i, j], i, j) for i in range(n) for j in range(m) if w[i, j] > 0), reverse=True):
            if i not in used_i and j not in used_j:
                pairs.append((i, j))
                used_i.add(i)
                used_j.add(j)
    elif method == "assignment (current)":
        pairs = [(i, j) for i, j in zip(*linear_sum_assignment(w, maximize=True)) if w[i, j] > 0]
    else:
        A = np.zeros((n + m, n * m))
        for i in range(n):
            A[i, i * m:(i + 1) * m] = 1
        for j in range(m):
            A[n + j, j::m] = 1
        if method == "linear programming":
            r = linprog(-w.ravel(), A_ub=A, b_ub=np.ones(n + m), bounds=(0, 1), method="highs")
        else:
            r = milp(-w.ravel(), integrality=np.ones(n * m), bounds=Bounds(0, 1), constraints=LinearConstraint(A, -np.inf, 1), options={"time_limit": 60})
        if not r.success:
            raise RuntimeError(f"{method}: {r.message}")
        x = r.x.reshape(n, m)
        pairs = [(i, j) for i, j in zip(*np.nonzero(x > 0.5)) if w[i, j] > 0]
    return pairs, float(sum(w[i, j] for i, j in pairs))


def optimisation_study(tables: dict, as_of, root: Path) -> dict:
    active = json.loads((root / "gold" / "active.json").read_text())
    preds = pd.read_parquet(root / "models" / active["demand_model_id"] / "predictions.parquet")
    f = operating_frames(tables, as_of, preds)
    assume, mile = CONFIG["assumptions"]["trade"], f["mile"]
    problems = list(ops.trade_problems(f["stock"], f["need"], f["brands"], f["value"], assume, mile))
    out = {"families": len(problems), "units_offered": int(sum(len(p[1]) for p in problems)), "receiver_slots": int(sum(len(p[2]) for p in problems)), "methods": {}}
    for method in ("no action", "greedy", "linear programming", "mixed-integer (milp)", "assignment (current)"):
        t0 = time.perf_counter()
        total = moves = frac = 0
        for _, units, slots, w, _ in problems:
            pairs, obj = solve(method, w)
            total += obj
            moves += len(pairs)
            frac += len({i for i, _ in pairs}) != len(pairs) or len({j for _, j in pairs}) != len(pairs)
        out["methods"][method] = {"objective_usd": total, "moves": moves, "constraint_violations": int(frac), "seconds": round(time.perf_counter() - t0, 3)}
    best = out["methods"]["mixed-integer (milp)"]["objective_usd"]
    for v in out["methods"].values():
        v["gap_to_milp"] = 1 - v["objective_usd"] / best if best else None
    sens = {}
    for label, change, scale in [("base", {}, 1), ("miles x0.5", {"miles_same_territory": 60, "miles_cross_territory": 225}, 1),
                                 ("miles x2", {"miles_same_territory": 240, "miles_cross_territory": 900}, 1), ("carrying 4%", {"carrying_rate_annual": 0.04}, 1),
                                 ("carrying 12%", {"carrying_rate_annual": 0.12}, 1), ("aged > 120 days", {"aged_days": 120}, 1), ("aged > 270 days", {"aged_days": 270}, 1),
                                 ("per-mile cost x3", {}, 3)]:
        tr = ops.trade_candidates(f["stock"], f["need"], f["brands"], f["value"], assume | change, {k: v * scale for k, v in mile.items()})
        sens[label] = {"moves": int(len(tr)), "benefit_usd": float(tr.expected_benefit_usd.sum()), "transport_usd": float(tr.transport_usd.sum())}
    out["sensitivity"] = sens
    return out


# ------------------------------------------------------------------ scenarios


def scenario_study(tables: dict, as_of, root: Path) -> dict:
    active = json.loads((root / "gold" / "active.json").read_text())
    base = operating_frames(tables, as_of, pd.read_parquet(root / "models" / active["demand_model_id"] / "predictions.parquet"))["scenario_base"]
    a = CONFIG["assumptions"]["scenario"]
    total = lambda r: {k: float(r[k].sum()) for k in ("scenario_units", "scenario_revenue_usd", "scenario_gross_margin_usd")}  # noqa: E731
    noact = total(ops.scenario(base, 0, 0, a))
    grid = [{"price_change_pct": p, "rate_change_points": q, **total(ops.scenario(base, p, q, a))} for p in range(-15, 16, 5) for q in (-3, -1.5, 0, 1.5, 3)]
    g = pd.DataFrame(grid)
    checks = {"units fall as price rises": bool(all(d.sort_values("price_change_pct").scenario_units.is_monotonic_decreasing for _, d in g.groupby("rate_change_points"))),
              "units fall as rate rises": bool(all(d.sort_values("rate_change_points").scenario_units.is_monotonic_decreasing for _, d in g.groupby("price_change_pct"))),
              "zero change equals no action": bool(np.isclose(g[(g.price_change_pct == 0) & (g.rate_change_points == 0)].scenario_revenue_usd.iloc[0], noact["scenario_revenue_usd"]))}
    for label, args in (("price beyond range", (-16, 0)), ("rate beyond range", (0, 4))):
        try:
            ops.scenario(base, *args, a)
            checks[f"{label} refused"] = False
        except ValueError:
            checks[f"{label} refused"] = True
    rng, mc = np.random.default_rng(SEED), {}
    draws = [(rng.uniform(-2.0, -0.5), rng.uniform(-0.10, 0.0)) for _ in range(500)]
    for label, (p, q) in {"price -5%": (-5, 0), "price +5%": (5, 0), "rate -1.5 pt": (0, -1.5), "price -5% and rate -1.5 pt": (-5, -1.5)}.items():
        rev, mar = [], []
        for ep, er in draws:
            t = total(ops.scenario(base, p, q, a | {"price_elasticity": ep, "rate_elasticity_per_point": er}))
            rev.append(t["scenario_revenue_usd"] / noact["scenario_revenue_usd"] - 1)
            mar.append(t["scenario_gross_margin_usd"] / noact["scenario_gross_margin_usd"] - 1)
        mc[label] = {n: {"p10": float(np.quantile(v, 0.1)), "p50": float(np.median(v)), "p90": float(np.quantile(v, 0.9))} for n, v in (("revenue_change", rev), ("margin_change", mar))}
    return {"no_action": noact, "grid": grid, "checks": checks, "monte_carlo": {"draws": 500, "price_elasticity_range": [-2.0, -0.5], "rate_elasticity_range": [-0.1, 0.0],
            "note": "ranges are ASSUMPTIONS; percentiles express assumption uncertainty, not forecast uncertainty", "scenarios": mc},
            "missing_prerequisites": ["no measured price or rate response", "no financing cost of rate buy-downs", "no competitor response"]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scenarios", type=Path, required=True)
    a = ap.parse_args(argv)
    root = candidate_run.preview_root()
    tables, info = data.load_tables(root)
    out = {"ranking": ranking_study(root), "optimisation": optimisation_study(tables, info["as_of_date"], root),
           "scenarios": scenario_study(tables, info["as_of_date"], root), "anomaly": anomaly_study(a.scenarios)}
    (study_dir() / "operations.json").write_text(json.dumps(out, default=str))
    for n, v in out["anomaly"]["detectors"].items():
        print(f"{n:32s}", {b: (round(v[b]["event_precision"], 2), round(v[b]["event_recall"], 2)) for b in ("0.25", "0.5", "1.0")}, round(v["precision_of_most_severe_n"], 2))
    for role in ("validation", "test"):
        print(role, {n: (round(v["top3"]["shortfall_capture"], 3), round(v["top10"]["shortfall_capture"], 3), round(v["top20"]["shortfall_capture"], 3))
                     for n, v in out["ranking"][role].items() if n != "origins"})
    print(out["optimisation"]["methods"], out["optimisation"]["sensitivity"], sep="\n")
    print(out["scenarios"]["checks"], out["scenarios"]["monte_carlo"]["scenarios"]["price -5%"])


if __name__ == "__main__":
    main()
