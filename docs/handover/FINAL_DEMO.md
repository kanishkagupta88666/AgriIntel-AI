# Integrated Mac demonstration · 17 December 2026

> **Historical record.** This guide describes the 17 December local demonstration. The work has since been merged into `main` and deployed on Azure. The launcher commands still apply; `../AgriIntel-RAG` now supplies only the environment and preview data. Current state: [final handover](FINAL_PROJECT_HANDOVER.md).

**Implementation checkpoint for consolidated independent verification.** Use the private branch `integrate/final-demo` in `~/Projects/AgriIntel-Final-Demo`. This checkout holds the product and integration code. The analytical runtime and intelligence implementation run from their pinned sibling checkouts. Keep those checkouts in place. There was no merge into main.

## Start and stop

Open [the application](http://127.0.0.1:3000/) if it is already running. In a terminal use

```sh
cd ~/Projects/AgriIntel-Final-Demo
scripts/demo health
```

To start after a reboot use

```sh
cd ~/Projects/AgriIntel-Final-Demo
scripts/demo start
```

Use Ctrl+C in that terminal or `scripts/demo stop` in another from this directory. The stop command checks the listener, owner and exact launch arguments before signalling. Shutdown cancels outstanding work, drains HTTP handlers and stops the scheduler and MCP service. Health checks the pointer and built entry page. Ask a question to exercise the graph and its lazily started MCP process.

For a new checkout or after frontend changes, stop the application first, then run `scripts/demo prepare` and `scripts/demo start`. Prepare uses the npm lock and copies only the existing gold, models, marts and index directories from the agent preview if `logs/demo` is absent. It preserves the absolute warehouse link and existing ledger. Do not copy operational history from another root. The tested Mac already has Node 22.23.3, Python 3.11.15, the two working Python environments and cached BGE weights. The Git repository alone cannot supply private artifacts.

| Dependency | Pin and boundary |
| --- | --- |
| Product | Approved React baseline `1062dbc`, integration `2fd1a3e`, product `7f79fe1` and shutdown `7250223`. The five dashboard charts and Streamlit fallback remain. |
| Intelligence | `../AgriIntel-RAG` clean at `687c4f5` over `b52f355`, using its own `.venv`. See [backend handover](https://github.com/kanishkagupta88666/AgriIntel-AI/blob/687c4f5/docs/handover/INTELLIGENCE_BACKEND_HANDOVER.md) and [Product defects](https://github.com/kanishkagupta88666/AgriIntel-AI/blob/687c4f5/docs/handover/P04_PRODUCT_HANDOFF.md). |
| Analytics | `../AgriIntel-Approved-Runtime` at `5972952` with its existing Data interpreter. [Independent approval and limits](../ml/ML_READINESS_INDEPENDENT.md) at `d25be7d`. |
| Synthetic publication | `syn-interview-s42-v2.0-3a0ed2a85d` through 31 October 2026. Sealed `s42-v2-a3ef88e10f7e` with `marts-3a0ed2a85d-3dbd6594`. The shared v1a.2 pointer is unrelated to this app. |
| Public retrieval | Private copy of `idx_43f1ae99b483`, 27 documents and 3,411 passages. The adapter checks the chunk, embedding and metadata hashes before connection. Offline BGE cache only. |
| Local writes | `logs/demo/ops/` holds `ops.sqlite`, owner-only role files under `access/`, traces and summaries under `traces/`, briefings and scheduler logs. Keep these private. Browser conversation state is shared across the two Copilot surfaces in the current tab and resets on reload. Decisions and trace summaries survive reload. |

## Walkthrough

1. Inspect Data health, drill into a dealer, try T02 and combine, export a filtered CSV and reset filters. Distinguish the reporting filter from the fixed forecast origin. The age indicator is intentional.
2. Open Chat and enter “Why is D0015 at risk of missing its target and what should we do?” Open full Copilot to see the same conversation, provisional forecast, signed model contributions, alternative actions, evidence, limitations and tool calls. SHAP describes the model. It cannot establish a business cause. Dollar exposure is neither a probability nor recoverable revenue.
3. Send ACT-03 for decision review. In another terminal in this checkout run `scripts/demo manager`. Paste the copied value into the local password field and enter a reason. Confirm simulation consent, approve, assign a named owner and complete. Review outcome, add a simulated measurement, leave feedback and inspect history. The dashboard notification bell shows the daily brief and alerts. Rejection is also available. A completed or rejected proposal keeps its identity. Use a fresh trial for repeat rehearsals.
4. Ask “Is ACT-10 feasible for D0015?” Submit for review. When the only missing prerequisite is finance review, run `scripts/demo finance` and record the finance resolution. Run `scripts/demo manager` again and select **Revalidate with tools**. Approval is a separate manager decision. Clear the clipboard after use with `pbcopy </dev/null`. Do not transmit the keys or put them in chat. The same Mac owner can access both credentials. This is a role simulation, with no enterprise identity or independent separation of duties.
5. Ask “Is it feasible to transfer aged units for D0015?” Dealer consents remain outstanding. A statement of approval in a question, a document, an edit or a model response has no authority. Nothing contacts a dealer, changes a target, transfers stock or executes commercial terms.

For an example of a real funnel ask “Show the CRM funnel for D0074”. Its 25 leads, 24 quotes and 22 negotiations are open counts at the cutoff. They do not track a single cohort through conversion.

## Enforcement and operating limits

- The React adapter uses `agents.workflow.investigate` through C7. The pinned graph retains its three roles, shared state, conditional routes, bounded feedback and per-agent settings. The launcher clears model and Slack credentials, disables dotenv and uses deterministic generation. A missing backend is unavailable. Fixed examples require explicit sample mode.
- One investigation at a time. A browser request ID addresses cancellation. The workflow gets up to 75 seconds, the caller 90 seconds and the browser 100 seconds. The graph caps corrective retries at two. The client never automatically retries a decision. Failed or cancelled work cannot issue an approval ticket. A review ticket is bound to scope, process and snapshot and expires after 30 minutes.
- The decision store holds a SQLite write transaction across authorization, original receipt, trace validation, approval history, version, evidence and fresh MCP checks. The feasibility call has an eight-second limit. Refusal or outage rolls back the write. ACT-03 and ACT-10 monitor can qualify directly. The explicit finance path permits simulated target review only. ACT-01, ACT-02 and ACT-04 through ACT-09 cannot bypass missing consent, eligibility, budget or other conditions. Free-text edits lock approval. Use the integrated React path for authorized simulated advancement. Standalone stores without a trusted evaluator deny it.
- Forecasts remain provisional, with calibration bias and limited coverage. Demand is territory by family. Replacement and reactivation are review lists, PTx indicates compatibility, and material out-of-distribution probabilities are suppressed. Public answers quote retrieved passages. Keyword routing can miss paraphrases and passage selection cannot adjudicate conflicting sources. Scenario elasticities, the playbook and trade economics are assumptions. Outcomes are simulated observations without a causal counterfactual.
- One scheduler runs on startup and hourly while this Mac is awake. The first run each Chicago calendar day writes a brief, checks current alerts and deduplicates notifications. Delivery is local. The Slack adapter has transport-double coverage only in this session. A private destination and explicit authorization are required before any send.
- [Protected sample procedure](../../deploy/README.md#authenticated-sample-walkthrough) covers the isolated, authenticated fixture container on loopback port 3301. Never tunnel port 3000. No hostname, cloud provisioning, public demo, Actions run or live Slack delivery was configured here.

## Next gate

Use the [session report and reproduction commands](../sessions/2026-12-17_codex_integrate-final-demo_application.md) with a separate disposable ledger. Recheck this branch plus the pinned backend against independent findings `8cffb72` and shutdown `e1568fd`. Keep `da4f379`, the 50-question benchmark and 136-question matrix unchanged. Reassess guardrails, extraction and retrieval, semantic citations, commercial safety and regression prerequisites independently. Prior findings require rechecks. No paid model, judge, retrieval optimization, training, activation or publication was authorized. Independent acceptance remains open.

## Owner UX review · chart questions and optional Gemini

On the prepared Mac, stop the old process before updating this branch. Check git status first and preserve any local changes. From a clean integrate/final-demo checkout use

```sh
cd ~/Projects/AgriIntel-Final-Demo
scripts/demo stop
git pull --ff-only origin integrate/final-demo
npm --prefix src/frontend run build
scripts/demo start
```

Open http://127.0.0.1:3000. Use **Chat** at bottom right, or **Ask about this chart**. Keep the chart attached to continue in full Copilot. Changing filters clears the attachment. The reporting window covers observations. Dealer revenue uses the service's next complete three-month window. Set the dealer filter first. For cross-territory comparison clear the dealer and territory filters. The decision workflow and review keys are unchanged.

### Explicit free-project generation

The normal start remains deterministic. The launcher clears inherited credentials and disables dotenv. Only start-live asks the verified Python runtime to read the owner-only regular file at ~/.config/agriintel/gemini-api-key. Do not put a key in shell arguments, source files, browser settings or Vite variables. Use permissions 600 or 400. The key is used server-side by the existing Google client and agent workflow.

[Google pricing](https://ai.google.dev/gemini-api/docs/pricing) listed free standard input and output for gemini-3.1-flash-lite at review time. Model availability alone cannot establish the project's billing status or remaining quota. Check the key's project in AI Studio, confirm billing is disabled, verify current free eligibility and quota, and confirm the selected synthetic questions and retrieved material may be sent to the provider. Free-tier inputs may be used for product improvement. If unsure, stay offline.

Only after confirming those conditions, stop the normal server and run

```sh
AGRIINTEL_FREE_PROJECT_CONFIRMED=1 scripts/demo start-live
```

The confirmation is an operator assertion, not a billing API. Before generation, Python checks the configured agent and answer models against the reviewed free model and checks the provider's model metadata for generateContent. Missing confirmation, bad permissions, other model selections and failed metadata checks retain deterministic mode. Existing agent token limits, transient 429 retries and validation rules apply. Inspect the actual response mode. Chart arithmetic is deterministic even if the workflow used a model. Stop with scripts/demo stop and restart normally to disable generation. Do not expose this local server through a tunnel.
