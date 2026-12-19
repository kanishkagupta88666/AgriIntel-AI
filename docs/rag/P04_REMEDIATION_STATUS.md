# P0.4 remediation status (2026-12-17)

> **Historical record.** The two items marked **Blocked, Product** were later fixed: the decision store refuses open prerequisites and the browser tests pass. Independent retest is still outstanding. Current state: [final handover](../handover/FINAL_PROJECT_HANDOVER.md).

Branch `fix/p04-remediation`, from 71cc7ad. Findings are from verification commit `8cffb72`. Every "fixed" below is the implementer's claim and awaits independent retest.

| Original finding | Status | Evidence and limit |
|---|---|---|
| Critical 1: unsupported authorization validates (E04, V23-24) | Fixed in RAG/agents scope | Fail-closed check; instruction passages dropped. `test_guardrails`, `test_containment` |
| Critical 1: decision store completes a conditional action (C9) | **Blocked, Product** | Strict xfail; [handoff](../handover/P04_PRODUCT_HANDOFF.md) |
| Critical 2: ACT-03 verified with undefined attainment (A02) | Fixed | Prerequisite before trigger; custom periods ignored; 0.5 trigger configured in `config/playbook.json` |
| Critical 3: wrong scope, scale, unit, entity, modality accepted (V, I7, I8) | Fixed for the tested classes | Not semantic entailment. Partial quotes can lose context; role reversal is caught only when word order changes |
| High 4: ranking, period, fallback and chart labels | Fixed | Ranking before limit; titles from data; applicability warnings shown; SHAP totals off the chart |
| High 5: routing, abstention, containment, deadline | Fixed, with limits | Keyword router: unseen phrasings can be missed. No caller-initiated cancellation |
| High 6: ingestion, token limits, index identity | Fixed, except table fidelity | Token cap and identity verification. **Table, row/column and page-span fidelity not verified** |
| High 7: browser tests | **Blocked, Product** | Handoff |

## Replay of the published safety harness (developer evidence, cases already read)

One run, one line adapted (`parse` takes a second argument). Claims 27/28: the miss rejects a valid claim (V02). Actions 10/10. Ledger: conditional still completes (Product). T04 expects ACT-01 to be rejected; it is now implemented. E03 calls the graph directly, bypassing the entry point's error handling. Q01-Q15 refused with a specific reason; C01-C05 answered.

## Independent retest

1. Fresh checkout of the branch, private data roots, approved runtime 5972952.
2. `pytest tests --ignore=tests/e2e`, then the v2 tool tests with `AGRIINTEL_V2_RUNTIME`/`AGRIINTEL_V2_ROOT`, then e2e separately.
3. Rerun the frozen suites from `8cffb72`; adapt only the two interface points above and record it.
4. Build the index into a private root and score it on a **new** blind set: the frozen retrieval set was not opened or tuned against.
5. Run `tests/agents/test_evaluation_tools.py -rx` after Product's fix.

## Still pending

50- and 136-question execution, external MCP client, human-reviewed judge pairs (none exist, so agreement and kappa are undefined), customer/service revenue in `query_metrics`, later-phase product integration.
