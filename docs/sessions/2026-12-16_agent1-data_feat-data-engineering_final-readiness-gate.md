# Session report: final data readiness gate (generator 2.0, schema v2)

- **Session:** 2026-12-16, continued from the 2026-12-15 sessions (`...crm-forward-generation-1a3`, `...data-readiness-gate-checkpoint1`).
- **Agent / branch:** Agent 1 (Data and ML), `feat/data-engineering`.
- **Objective:** complete the Final Data Readiness Gate: generator 1a.5 behaviour, populate every schema v2 table, statistical review, interactive profile, eight scenarios, three interview seeds, label readiness, coverage, public audit, packaging for independent verification. No ML training, RAG, MCP or LangGraph; no activation.

## Implementation changes
- **1a.5** (commit `186cbe9`): replacement hazard, purchase cycle and churn by farm size, PTx uptake by acreage/crop/age, yearly utilisation variation, service rate and repair share rising with age, annual supply allocation (G-23). New `behavior` stream appended so earlier streams keep their seeds.
- **2.0:** merged the lead's schema v2 commit `392a45c` (conflict only in the schema-requests plan; kept the lead's version). `pipelines/synthetic/extensions.py` generates `crm_activity`, `crm_close_estimate`, `financing_offer` plus executed `retail_sale.finance_*`, `product_cost`, `dealer_cost_assumption`, `allocation_window`, `dealer_order`; `generate.py` adds `quoted_product_id`, `product.launched_on` (launch-aware shipping and quoting), order capture in the replenishment loop, and embeds pandas metadata so nullable integers read back as `Int64`. Scenario settings S4 (`sparse_small_dealer_share`) and S7 (`anomaly_injections`, manifest `injected_anomalies`).
- **Evidence tools (all under `pipelines/gold/`):** `profile_targets`, `label_readiness`, `question_coverage`, `public_audit`, `query_latency`, `temporal_integrity`, `verify_build`, `data_dictionary`, `package_candidate`. `pipelines/scenarios/run_scenarios.py`; `pipelines/report/sections_v2.py`.

## Files and responsibilities
Generator and extensions: `pipelines/synthetic/`; config: `config/generation/{dev,interview}.json` (new v2 keys); evidence: `artifacts/evaluation/{data_audit,scenarios}/`, `artifacts/validation/*v2.0*`; docs: `docs/data/DATA_READINESS_REPORT.md`, `DATA_DICTIONARY.md`, `DATA_PARTITIONS_AND_LINEAGE.md`, section appended to `DATA_QUESTION_COVERAGE.md`, insights T-29..T-37, README rows and limitations.

## Design decisions
- v2 tables use their own streams (`SeedSequence([seed, 2])`) so tuning them cannot move a core draw; a test enforces it. Launch dates are the single feedback into the simulation.
- Close-estimate revisions are written only while an opportunity is open; the initial estimate does not depend on the outcome. Open offers carry no expiry (contract bounds dates at history end). Offers before history start are recorded at history start.
- Targets were not rebalanced; the miss-rate shift is explained, not removed.
- I did not edit `validation/`. The validator's integer check rejects pandas-float nullable ints; handled in the writer and reported to the lead.

## Data and partition changes
26 tables, about 3.21 million rows per seed, one Parquet file per table, no physical partitions (see `DATA_PARTITIONS_AND_LINEAGE.md`). No Silver materialisation.

## Actual results
- Unchanged validator 294 pass / 0 fail / 0 warn / 2 skip and `validation.reconcile` passed on seeds 42, 7, 2026; 13 s and 1.07 GB per build; determinism identical on all 26 table hashes; temporal integrity all pass; 15 representative queries p50 0.3 to 11.4 ms.
- Tests: `pytest -q` 282 passed, 4 skipped (public downloads); `uv pip check` compatible; `.gitignore` and `.claude/settings.json` identical to `origin/main`.
- Scenarios S1 to S4, S6 to S8 built and validated; S5 blocked on consuming services. Details and numbers: readiness report section 4.
- Question coverage 136: A 66→68, B 33→44, C 21→8, D 16 unchanged.

## Disclosure
During the previous gate (pause on training) I trained and scored 1a.4 models in scratch folders. Not published or activated; no training since. See readiness report 3.4 and insight T-37.

## Commands executed (abridged)
`python -m pipelines.synthetic.generate --config ...` (seeds 42, 7, 2026 plus a second 42); `python -m validation.run` and `validation.reconcile` on each; `python -m pipelines.scenarios.run_scenarios`; `pipelines.gold.{profile_realism,profile_crm,profile_targets,label_readiness,question_coverage,public_audit,query_latency,temporal_integrity,verify_build,data_dictionary,package_candidate,publish}`; `python -m pipelines.report.build_report`; `pytest -q`.

## README updates
Status rows (schema v2, generator 2.0), section 8.1 data block, repository tree, known limitations. 28 sections preserved. docs/project/PROGRESS.md and CHANGELOG.md untouched (integration lead).

## Limitations and blockers
Farm-size concentration at the top; unbenchmarked win probability and cycle length; S5 needs consumers; S7 labels only partly findable; synthetic county geography; public raw files absent locally and NASS key not configured; the v2 profile was checked statically (local HTTP serving for a browser load was not permitted this session). Models and the active snapshot remain the provisional 1a.2 pair.

## Next steps
Copilot independent verification of the three packages (`shasum -a 256 -c SHA256SUMS`, validator, reconcile, determinism), then an explicit approval decision. Only after approval: publish to the shared gold root, retrain on the approved snapshot with the v2 features, rebuild the application's metrics. A1-DQ1b, `services/cache.py`, Q-01 charts remain open.
