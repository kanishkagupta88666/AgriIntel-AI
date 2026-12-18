# Integrated application session · 17 December 2026

**Status** — Ready for consolidated independent verification on the prepared Mac. Implementation evidence only. [Runbook, exact pins and local limitations](../handover/FINAL_DEMO.md) · [Product handover](../handover/PRODUCT_ENGINEERING_HANDOVER.md) · [Traceability](../architecture/TRACEABILITY.md).

## Scope and preservation

Used the clean product shutdown tip `7250223` for `integrate/final-demo`. Ran the reviewed `5972952` analytical interpreter against a private v2 root before connecting the clean `687c4f5` intelligence checkout. That checkout retains `b52f355` implementation, conditional LangGraph routing, separate agent settings and all twelve commercial areas. The independent checkout, Interview changes and other existing work stayed separate. No training, publication, data generation, new index, benchmark edits, paid generation, external messages or deployment.

Startup checked the warehouse digest, inventoried model package (58 entries), all 51 isolated model and mart files and equality with the package preview pointer. Rechecked the original hashes of the shared gold and index pointers, local pointers and three index files. No drift observed. Local evidence, operational data and role secrets remain under ignored storage. Only synthetic UI captures are included.

## Demonstration journeys

The integration test reads the ten existing questions from the pinned backend, sends them through the product HTTP API and checks route, mode, tool execution, errors and persisted trace IDs. This is a journey smoke test. Independent answer quality and semantic entailment remain open.

| Journey | Product observation | Final HTTP time, ms |
| --- | --- | ---: |
| Financial risk | D0015, three agents, ten action assessments, verified simulated ACT-03 review | 6090.1 |
| Dealer comparison | D0015 and D0049 via compare_dealers | 43.9 |
| Demand forecast | T02 combine forecast | 42.8 |
| Inventory trade | Aged-unit trade candidates, consent still needed | 32.0 |
| Growth | Replacement review list, material out-of-distribution scores suppressed | 44.0 |
| Public research | AGCO Q3 2026 net sales excerpt with $2.3 billion and retrieved passage ID | 126.6 |
| Scenario | Simulated 5% price reduction with assumed elasticities | 48.2 |
| Feasibility | D0015 aged stock transfer conditional | 173.4 |
| Unsupported execution | Approve target change refused with zero tool calls and no ticket | 7.4 |
| Simple query | D0015 monthly retail from the sales service | 35.5 |

All ten met these checks. The first investigation started the lazy MCP worker and loaded the cached embedding model. The other nine requests, including the refusal, had nearest-rank p50 43.9 ms and p95 173.4 ms. These are heterogeneous single observations. No network LLM latency, cost estimate, sustained throughput or service-level guarantee follows from them. The ten used twelve distinct MCP tools. Risk ranking, CRM and saved outcome probes exercised the remaining three. The original graph and tool server are unchanged.

## Analytical, visual and safety evidence

- Independent SQL for August through October 2026 gave $480,583,753.58 retail, $340,433,932.00 wholesale and $443,066,877.56 planned retail, with 1,475 units at the 25 October inventory snapshot. T02 combines gave $11,913,051.15. The browser verified the corresponding dashboard values, drill-down, chart hover and expansion, scopes, CSV, scenario, provenance, failure and retry across desktop and mobile layouts.
- D0015 observed $8,184,970.99 against $11,754,562.61, or 69.6%. For 1 November 2026 through 31 January 2027 the provisional projection was $8,834,250.54 against $12,733,360.02, a $3,899,109.48 gap with 99.23% model miss probability. Forecast and SHAP rows matched the dashboard's independent call to the approved interpreter. The ranking score is separate. In T04 the probability leader was D0115 and the dollar-gap leader D0111. The out-of-scope D0015/T04 combination abstained.
- The browser confirmed five dashboard charts, shared conversation state, unchanged currency and line breaks, full disclosures, approval, assignment, simulated completion and persisted history after reload. No page or console errors in that flow. Separate Plotly controls exercised all eight chart types. C7 supplied line, bar, scatter, heatmap, SHAP, waterfall and before/after data across the trial. Before/after used explicitly simulated ledger values 0.67 and 0.72. The waterfall total was checked against the projected gap.
- Raw backend CRM returns alphabetical stages and omits stage-suffixed evidence. The adapter checks identical stage rows with the approved service, attaches matching observation IDs and chooses the display in business order. D0074 returned 25 leads, 24 quotes and 22 negotiations by both SQL and MCP. Chrome rendered a funnel with three evidence IDs. The non-monotone cross-dealer counts stay a comparison. The raw upstream trace remains unchanged. Direct backend consumers still need the CRM metadata correction.
- Reproduced the strict conditional-approval regression from the backend in the effective product store. It reported strict XPASS after enforcement. Removed the marker only in the integrated test. Five focused gate tests cover the original case, spoofed authority, missing evidence, invalid traces, failed calls, infeasible and conditional controls, rollback on approval, assignment and completion, and valid progression.
- The disposable HTTP trial rejected unsupported approval claims and wrong credentials. It blocked premature ACT-10 approval, assignment and completion, required finance resolution followed by fresh manager revalidation, then permitted a simulated review. ACT-03 survived reload, progressed to outcome review, recorded feedback and closed. A different proposal was rejected. Cancellation returned a failed result with no decision ticket. A second local monitoring tick left 28 notifications at 28. All three trial proposals remained separate from the zero-proposal demo at handoff.
- Dashboard-only Chrome first chart 3.05 s cold and 0.15 s cached (one each). After restarting the final connected demo, one dashboard HTTP call took 1.881 s and one D0015 question took 5.446 s. At a post-request sample, the product, MCP and tracker processes held 163,520, 615,200 and 8,896 KiB RSS, about 769 MiB summed. CPU was 0%, 0.4% and 0%. This excludes Chrome and transient analytical subprocesses. RSS can double-count shared pages and this sample is not a peak. Controlled stop and restart succeeded.
- Earlier runs exposed an ambiguous hover selector, premature navigation checks, a Playwright event loop leaking between modules, and an intermittent fetch failure with a short socket timeout. Scoped the selector, waited for either terminal state, limited browser teardown to the module and restored the 100-second socket setting. The fallback real-data navigation passed three consecutive isolated runs plus the combined browser test.

[Dashboard](../screenshots/final/synthetic-v2-dashboard.png) · [Chat](../screenshots/final/synthetic-v2-chat.png) · [Mobile](../screenshots/final/synthetic-v2-mobile.png) · [Full Copilot](../screenshots/final/synthetic-v2-copilot.png) · [CRM funnel](../screenshots/final/synthetic-v2-funnel.png) · [Simulated history](../screenshots/final/synthetic-v2-decisions.png)

## Focused verification

| Check | Result |
| --- | --- |
| TypeScript and Vite production build, launcher and deployment shell syntax | Passed |
| Python compatibility | 140 packages checked, compatible |
| Product, UI and contract checks including the React sample browser test | 161 passed in 20.46 s |
| Combined Streamlit workflow, real-data navigation and React sample browser | 8 passed in 53.27 s, including one overlapping React test |
| Isolated v2 without agent | 6 passed in 15.39 s |
| Connected trial including journeys, scope, browser, decision API and chart controls | 5 passed in 24.97 s |
| Pinned backend developer guardrails and containment | 29 passed and 67 subtests passed in 11.62 s |

The browser sample uses labelled test data. The integrated trial runs the v2 product on a new private copy. The sample boundary test covers authentication and denied writes. The Mac lacks Docker and cloudflared. The image, remote Access policy and CI run remain untested here. The Slack transport used doubles. No retrieval comparison, independent acceptance, full repository training suite, judge or paid model evaluation was performed.

## Reproduce on this Mac

Use the [runbook](../handover/FINAL_DEMO.md) for normal use. For test replay stop the normal launcher first. The following commands use the installed interpreters and the isolated browser dependencies, without installing into either environment.

```sh
cd ~/Projects/AgriIntel-Final-Demo
scripts/demo stop
umask 077
A="$PWD/../AgriIntel-RAG"
D="$PWD/../AgriIntel-Approved-Runtime"
PY="$A/.venv/bin/python"
unset GEMINI_API_KEY GOOGLE_API_KEY AGRIINTEL_INVESTIGATE_ENTRY SLACK_WEBHOOK_URL
export HF_HUB_OFFLINE=1 PYTHON_DOTENV_DISABLED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
export PLAYWRIGHT_CHROMIUM_EXECUTABLE="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
export PYTHONPATH="$PWD/logs/browser"
export AGRIINTEL_TEST_RUNTIME="$D" AGRIINTEL_TEST_PREVIEW="$PWD/logs/demo" AGRIINTEL_DATA_ROOT="$PWD/logs/demo"
uv pip check --python "$PY"
"$PY" -m pytest tests/ui tests/contracts frontend/test_product.py -q
"$PY" -m frontend.server --root "$PWD/logs/demo" --data-repo "$D" &
pid=$!
# Once scripts/demo health returns HTTP 200
"$PY" -m pytest frontend/test_v2_preview.py -q -s
kill -TERM "$pid"
wait "$pid"
```

The local `logs/browser` directory links only Playwright and greenlet from the existing Product Python 3.11 environment. The E2E suite normally overwrites its saved shots. This run redirected them under `logs/screens` with a private pytest capture hook. Use a disposable checkout for fallback screenshot runs. For the integrated trial, use the same terminal, keep an existing trial under a unique name and do not run these writes against the demo.

```sh
R="$PWD/logs/trial"
if [ -e "$R" ]; then mv "$R" "$(mktemp -d "$PWD/logs/previous.XXXXXX")/trial"; fi
cp -R "$A/logs/p04-v2-root" "$R"
chmod 700 "$R"
AGRIINTEL_DATA_ROOT="$R" "$PY" -m frontend.server --root "$R" --data-repo "$D" --agent-repo "$A" --daily &
pid=$!
# Once scripts/demo health returns HTTP 200
AGRIINTEL_DEMO_TEST="$R" "$PY" -m pytest frontend/test_demo_integration.py -q -s
kill -TERM "$pid"
wait "$pid"
scripts/demo start
```

The trial module is an ordered rehearsal on a fresh ledger. Run it as one file. Keep trial logs, credentials and detailed traces local. The next reviewer should use a separate checkout and frozen independent assets. Assess upstream CRM provenance, unsupported phrasing, public citation entailment, approval enforcement under faults and model restrictions before any acceptance decision.
