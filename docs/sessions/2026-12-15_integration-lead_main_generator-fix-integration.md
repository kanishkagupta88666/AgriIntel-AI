# Session report: generator fix verification and integration

| Field | Value |
|---|---|
| Session ID | 2026-12-15-generator-fix-integration |
| Date | 2026-12-15 |
| Agent | Claude Code (Opus 5.5), integration lead and independent reviewer |
| Branch | `integrate/data-generator-fix` into `main` |
| Type | Independent verification, merge, marker removal, documentation |

## Objective
Verify Agent 1's generator fix independently and integrate it, so the interview dataset can proceed.

## Review of the generator logic (`9b210b0`)
- **Transfers:** triggered by each dealer's trailing 8-week sales rate. A transferred unit can't be sold until a 4 to 21 day hold ends. This is enforced where sales pick available stock, not by editing records afterwards. All settings are in `config/generation/`.
- **Engine hours:** one usage intensity per unit, so hours rise with age.
- **Ages:** `days_at_dealer` restarts at each transfer; `days_in_stock` still counts from the original receipt.
- **Targets:** generated through the last forecast-horizon month.
- **Other streams:** the new random stream is added last, so the existing streams are unchanged.
- **Validator untouched:** no file under `validation/`, `tests/independent_validation/` or `contracts/` changed.

## Independent verification
Builds regenerated from a clean copy, validated with the unchanged validator in `AgriIntel-ML`.

| Check | Seed 42 | Seed 7 | Seed 2026 |
|---|---|---|---|
| Validator | Exit 0: 189 pass, 0 fail, 2 skip | Same | Same |
| Engine-hour decreases | 0 of 18,165 | 0 of 17,063 | 0 of 17,630 |
| Transfers; sold after; same day | 421; 318; 0 | 472; 356; 0 | 434; 354; 0 |
| Hold before sale, min / median / max days | 4 / 64 / 479 | 4 / 58 / 609 | 6 / 74 / 560 |
| `days_at_dealer` exact, `days_in_stock` from original receipt | 100%, 100% | 100%, 100% | 100%, 100% |
| January 2027 targets | 118 of 118 pairs | 120 of 120 | 119 of 119 |

The 2 skips are the optional public market table, which is not part of a synthetic build. Seed 42 regenerated twice gives byte-identical Parquet, with the same build ID as Agent 1's manifest (`syn-dev-s42-v1a.2-7ed5833cc9`). Financial totals: historical receipts are unchanged (321 units, $64,337,355.67), in-period wholesale is $1,446,324,363.21, and retail is $1,671,351,206.60 over 6,997 sales, none negative.

**Regression test:** it failed on generator 1a.1 (553 decreases) and passes on 1a.2. I removed the strict `xfail` marker.

## Changes
- `tests/synthetic/test_generator.py`: marker removed.
- `.gitignore`: added `data/index/`, `data/models/`, `data/ops/`. The shared folder was only partly ignored, and Agent 2's index showed as untracked on `main`.
- README test results, traceability D-01 and D-02, insights I-06, T-12 and T-13, progress, changelog.

## Results
| Command | Result |
|---|---|
| `pytest tests -q` on the integration branch | 148 passed, 4 skipped |
| Same with the downloaded files present | 152 passed, 0 skipped |

## Other checkpoints reviewed, not merged
- **Agent 3, chart engine `a719ee5`:** sound. Two minor issues: text in a number column raises `ValueError`, not `ChartError`; repeated x values in one line are drawn, not refused.
- **Agent 3, decision store `d15b3f6`:** a modified proposal can be approved without the fresh feasibility check README section 17 requires; a retried deferral fails after its review date.
- **Agent 2, retrieval `87d6965`:** works on the real corpus (20 of 20 tests), and the index rebuilds to the same ID. But 6 real-corpus tests fail or error in any checkout without the downloaded documents, which would break the suite on `main`. Exact NumPy search instead of FAISS is allowed by README "FAISS or exact cosine".

## Second integration: snapshot publisher (`87f35ae`)
- **Logic:** the validator must exit 0 first. Then tables load into a staging warehouse, row counts are reconciled with the Parquet files and the manifest, files are made read-only, the folder is moved into place, and `active.json` is replaced atomically. A published build ID is never overwritten.
- **Independent check:** opened the published warehouse read-only. 0 rows differ from my own seed-42 build across all 19 tables. `is_historical_receipt` marks exactly the 321 pre-history receipts ($64,337,355.67), in-period wholesale is $1,446,324,363.21, and a write attempt is refused.
- **Agent's measurements:** 276,683 rows, 8,663,040 bytes, 1.33 s, 120 MB peak.
- **Tests after merge:** 154 passed, 4 skipped; 158 passed with the downloaded files.
- **Open, lead:** `active.json` has no route for Agent 2's `index_id`, and the manifest doesn't record the validator's commit.

## Third integration: metric service (`208e06e`)
- **Logic:** point in time (no sales after `as_of_date`, targets only if planned by then), historical receipts excluded, undefined ratios are null with a warning, unknown IDs raise `ScopeError`. Total stock age and time at dealer are reported separately.
- **Independent check:** my SQL on the published snapshot matches the service for total retail and wholesale, Q3 2026 attainment (110.42%), all 20 dealers, units on hand (245) and aged units (44).
- **Latent issue, minor:** a period where only some months have targets would get attainment against the partial target. None occur in this build.
- **Tests after merge:** 171 passed, 4 skipped; 175 passed with the downloaded files.

## Fourth integration: interview snapshot (`79c860c`)
- Regenerated interview seeds 42, 7 and 2026, each in about 6 s with about 840 MB peak. The unchanged validator exits 0 on each: 189 pass, 0 fail, 2 skip.
- The published warehouse `syn-interview-s42-v1a.2-00e438b8bd` equals the seed-42 rebuild in every row of every table.
- **Direct counts:** 0 engine-hour decreases; 0 of 2,707 post-transfer sales on the transfer day; ages exact; 702 of 702 January 2027 targets.
- In-period wholesale is $8,906,719,574.95, excluding 1,961 historical receipts. The metric service reproduces the totals.

## Fifth integration: risk and revenue models (`e0deda4`)
- **Test metrics:** PR-AUC 0.816 and ROC-AUC 0.843 reproduced from labels I computed in SQL (960 rows).
- **Point in time:** truncating every source table at origins 2024-06-30, 2025-11-30 and 2026-07-31 changes 0 feature values.
- **Splits and attributions:** all 5,280 rows are in the split the validator expects, and the logistic attributions add up (max error 9e-15).
- **Ranking:** shortfall = max(target − forecast, 0) on all ranked rows, in descending order. `expected_shortfall_usd` is the mean shortfall over residuals, not probability × shortfall.
- **Generator realism:** 93% of open opportunities close within 3 months, and 63% of next-quarter sales are already open pipeline (I-07). The score is an upper bound.
- **Defect for Agent 1:** a circular import between `services.metrics` and `services.predictions`.
- **Fixed:** my leakage split check false-failed under pandas 3; the regression test failed before the fix and passes after.
- Tests after merge: 204 passed, 4 skipped.

## Reviews without merge (later on 2026-12-15)
**Agent 2, retrieval evaluation `aa7bdc4`:** reproduced exactly from a clean copy. Recall@5 and MRR are 0.80 and 0.760 for BM25, 0.72 and 0.583 for vector, 0.88 and 0.793 for hybrid, with identical per-question ranks and 0 documents after the cutoff. The agent wrote the questions itself, so the scores are optimistic (stated in its report).

**Agent 2, MCP and workflow `8f54878`:**
- The MCP server runs as a separate stdio process, and no API keys reach it. The workflow routes, retrieves, answers and validates, with at most 2 retries.
- With documents and the shared index: 39 of 39 tests pass.
- Live check by the lead: `gemini-3.8-flash` timed out after 59 s and returned the labelled `deterministic_fallback` with the error in the trace. `gemini-3.6-flash` gave a validated answer in 11.5 s, citing `usda_ers_farm_income_forecast#0000`.
- **Blocker:** without the documents, 10 tests fail and 8 error. The branch can't merge until they skip with a stated reason when the documents are absent.
- **Decision needed (project lead):** the default model is unavailable today.
- **Note:** the 60 s model timeout makes a failed call slow.

**Agent 3, app shell `5b6e258`:** driven in a browser (Playwright) with no snapshot and with the real snapshot. It shows the correct empty states, the real build ID and as-of date, and no business numbers; 0 console errors; 188 tests pass. Streamlit's "Deploy" button is visible. Merge held for the decision-store defect.

## Next steps
1. Agent 1: merge `main`, then generate and validate the interview profile (session 2).
2. Agents 2 and 3: fix the findings above; the lead then reviews again for merge.
