# Handover: Data and ML remediation (Claude, Data session)
Date 2026-12-15. From the integration lead. Branch for the work: `feat/data-engineering` (worktree `AgriIntel-Data`). Start after PR #13 is merged: it carries the contract, validator and audit this handover relies on.

**Ownership from now on:** Claude owns Data and ML (Agent 1 scope). Codex owns AGCO Connect-inspired product engineering (PR #16). The RAG branch `feat/agentic-rag` is preserved but paused: no new RAG work until this remediation is through. The integration lead validates independently and merges.

## Ground rules (unchanged, binding)
- Fix realism for its own sake, never to move a model metric. Never balance labels artificially.
- No label may be a deterministic function of its predictors: every outcome keeps its own random draw.
- Never edit `validation/`, `contracts/` or `tests/independent_validation/`. Ask the lead to change them.
- Each material generator change: raise `GENERATOR_VERSION` (now `1a.2`), add the assumption to `docs/data/DATA_QUALITY_AUDIT.md` section 2.2, re-run the three verification commands on seeds 42, 7 and 2026, and re-report miss rates and model metrics whichever way they move.
- Distinguish synthetic, public and assumption everywhere. Missing is never 0.

```bash
.venv/bin/python -m validation.run --data-dir <build>          # exit 0, 0 fail (208 checks today)
.venv/bin/python -m validation.reconcile --data-dir <build>    # "passed": true
.venv/bin/python -m validation.dataset_audit --data-dir <build> --report artifacts/evaluation/data_audit/audit_<build_id>.json
```

## Do first
### A1-DQ0: circular import in `services/predictions.py` (defect on `main`, from `ebbff82`)
`python -I -c "import services.predictions"` fails: `ImportError: cannot import name 'explain_prediction' from partially initialized module`. `services/metrics.py:352` re-exports from `services.predictions`, which imports `services.metrics` at its top. It works only when `services.metrics` is imported first; product engineering hit this. Fix it without changing the public C4 import path (`from services.metrics import explain_prediction, ...` must keep working), for example by moving the shared helpers into a module both import. Done when a test imports each of `services.predictions` and `services.metrics` in a fresh interpreter (subprocess) and both succeed, with existing service tests unchanged.

### A1-DQ1: missing, undefined and stale states in the metric service (G-16 adoption)
The contract is merged with PR #13 (`contracts/models.py`):
- `EvidenceRecord.availability`: `available` (default), `missing`, `not_applicable` or `undefined`. Anything other than `available` must carry `value=None`.
- `ToolResult.freshness`: `current`, `stale` or `unknown` (default), plus `snapshot_published_at`. `is_current(result, active_build_id)` is true only when the result says `current` and its build is the active one.

Change `services/metrics.py`:
1. An undefined ratio (zero or missing target, no sales) emits `availability="undefined"`. A value absent from the data (e.g. a period after `as_of`, a target not yet planned) emits `"missing"`. Today these are `value=None` with the default `available`; the warning text stays.
2. Read `data/gold/active.json` (`data_build_id`, `published_at`). A result built from the active snapshot gets `freshness="current"` and `snapshot_published_at=published_at`. A result from any other build gets `"stale"`. If `active.json` is absent, use `"unknown"`, never `"current"`.

Done when service tests show: a $0 target gives `undefined` with no value; a missing month gives `missing`; a result from a non-active build is not `is_current`; and no number changes for an available value (compare totals before and after: in-period wholesale $8,906,719,574.95, retail $10,330,159,836.05 on the active snapshot).

### CRM pipeline is generated backward from sales (confirmed, I-07, G-05)
Code at `613e7d7`, `pipelines/synthetic/generate.py`:
- A won opportunity is created only when a sale happens, backdated 14 to 120 days (lines 399–401).
- A lost one closes 14 to 120 days after creation (384–387); a stockout creates a backdated lost one (391).
- `add_opp` (322–329) never leaves an opportunity open except at the end of history.

Measured consequence (lead SQL, interview snapshot, origin 2025-11-30): 93% of open opportunities close within 3 months; 63% of the next 3 months' sales are already open opportunities. Removing pipeline features drops validation PR-AUC 0.892 → 0.766. **The published risk model's test PR-AUC 0.816 is an upper bound, not evidence of skill.**

Fix (part of A1-DQ11): create opportunities forward in time from customer demand, independent of whether a sale follows. Let them slip, stall, go stale and expire. Close-date and outcome draws must be independent of the realised sale, except through the causal path (demand, stock, price, financing).

Done when the audit reports, per seed: the distribution of time from opportunity open to close; the share of opportunities open more than 180 days; the share of next-quarter sales already in open pipeline; and won versus lost stall durations. Each is compared with a cited benchmark or labelled as an assumption. Then re-train and re-report risk-model metrics with and without pipeline features. No target value is set for those shares, so they cannot be tuned toward a model result.

## Task list (detail and acceptance in `docs/project/plans/2026-12-13_parallel-launch.md`)
| ID | Task | Depends on | State |
|---|---|---|---|
| A1-DQ0 | Circular import in `services/predictions.py` | — | **Next** (small) |
| A1-DQ1 | G-16 states and freshness in the metric service | PR #13 | **Next** |
| A1-DQ1b | C4 CRM stage counts by stage, dealer and month, requested by product engineering (PR #16 handover); a metric-registry entry with definition, not a UI query | A1-DQ1 | Open |
| A1-DQ2 | M-11 risk-evaluation hardening: per-split prevalence, per-year metrics, two baselines, calibration on validation only; truncation invariance before any macro or market feature is used | — | Partly done in PR #15: features truncation-invariant at 3 origins (T-15) |
| A1-DQ3 | M-12 sample sizes and class balance per model | — | Open |
| A1-DQ4 | **G-14:** macro path, shocks and supply settings in configuration; default reproduces 1a.2 byte for byte | — | Open; unblocks S1, S2, S8 |
| A1-DQ5 | Utilization variability (R1): within-unit CV of yearly hours > 0.05 (now 0.0001), hours stay non-decreasing | A1-DQ4 | Open |
| A1-DQ6 | Service and condition (R2): service hazard rises with age and hours; correlation with age > 0.2 (now 0.005) | A1-DQ5 | Open |
| A1-DQ7 | Replacement (G-03): age-, hours-, size- and crop-driven hazard with noise; trade-ins under 1 year < 1% (now 5% under 0.73 years) | A1-DQ5 | Open |
| A1-DQ8 | Purchase cycle and win-back (G-04) | A1-DQ6 | Open |
| A1-DQ9 | PTx uptake (G-07): depends on crop, acres, existing PTx, engagement | — | Open |
| A1-DQ10 | Financing (G-06): affordability affects conversion within segments | A1-DQ4 | Open |
| A1-DQ11 | CRM paths (G-05) **including the forward-in-time pipeline above**; engagement events (G-01) | A1-DQ8 | Open, high priority for model credibility |
| A1-DQ12 | Costs (G-09), allocation (G-17), real supply limits (G-23: S3 showed 60% fill rate moves units only −0.2%) | A1-DQ4 | Open |
| A1-DQ13 | Charts and segment summaries from audit JSON; public benchmarks only from cached, manifest-listed sources | each realism change | Open |
| A1-DQ14 | Scenario builds S1, S2, S4, S6 to S8 | A1-DQ4, G-15 | Open |

Suggested order: A1-DQ0 → A1-DQ1 → A1-DQ1b → A1-DQ4 → A1-DQ11 (CRM) → A1-DQ5 to A1-DQ8 → A1-DQ12 → A1-DQ9, A1-DQ10 → A1-DQ3, A1-DQ13 → A1-DQ14. Re-publish the snapshot and models once per batch, not per task.

## Robustness scenarios (pass criteria fixed in audit section 9; do not relax)
| Scenario | State | Blocker |
|---|---|---|
| S3 supply constraint | Run, passed; revealed G-23 | — |
| S1, S2, S8 (macro shocks, regime) | Blocked | G-14 (A1-DQ4) |
| S4 (dealer and family mix) | Blocked | No configuration setting |
| S5 (public rows removed) | Blocked | Consumers: services, MCP, UI |
| S6 (product launch) | Blocked | No launch dates (G-15) |
| S7 (injected anomalies) | Blocked | Anomaly detector (M-05) |

## Remaining realism deficiencies (audit section 2.3 and 11)
R1 engine hours an exact linear function of age per unit; R2 service ignores age; R3 replacement not fleet-driven; R4 no purchase cycle (median repeat interval 135 days, random churn); R5 won CRM paths identical; R6 financing depends only on the rate; R7 no price response; R8 PTx uptake driven by fleet exposure only; R9 regional differences unstable across seeds; R10 unit targets round to zero; R11 supply constraint delays rather than limits; I-07 retrospective pipeline. A1-DQ5 to A1-DQ12 address R1 to R8 and R11; R7 and R9 have no task yet: add them to A1-DQ10 (price and discount response) and A1-DQ4 (stable regional parameters in configuration). Also: targets are backward-looking with a scripted macro path, so miss rates shift across splits (train about 70 to 82%, test 39 to 57%). That shift is real in this world: report it, don't remove it.

## What the lead verifies independently before each merge
1. `validation.run` 0 fail on three seeds, at dev and interview scale; `validation.reconcile` passes.
2. The published warehouse equals a lead rebuild of the same build ID, table by table.
3. Truncation invariance of every feature table at three or more origins; no macro or market feature without it.
4. Model metrics reproduced from labels computed with independent SQL; baselines reported; nothing compared on test that was tuned on test.
5. The audit re-run, with changes in miss rates, realism metrics and coverage stated.
6. Metric totals unchanged for available values after A1-DQ1.
