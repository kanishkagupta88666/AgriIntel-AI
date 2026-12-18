# Session: recommendation explanation, review flow and portfolio decision sandbox

- **Session ID:** 2026-12-18-opus-decision-flow
- **Date:** 2026-12-18
- **Agent:** Claude Opus 5.5 (Intelligence/Decision agent)
- **Branch:** `feat/decision-flow`, based on `299105d`, in `AgriIntel-Final-AI`
- **Data:** published synthetic build `syn-interview-s42-v2.0-3a0ed2a85d`. Every dealer, figure and policy here is synthetic. Nothing was regenerated or retrained, and no activation pointer changed.

## Objective

Owner problems A to E:

- A: a recommendation must explain itself, and "Why was this suggested?" must mean that recommendation.
- B: find why Send for review / Add to Decision Center was missing or failing.
- C: show the D0015 Decision and Impact Center workflow end to end.
- D: give public visitors an isolated, per-session decision sandbox.
- E: research only. Could a faster model reduce Copilot latency?

## Root causes found (B)

1. **The durable demo ledger already held this proposal, so a second submit failed with a generic error.** `logs/demo/ops/ops.sqlite` (read-only check) holds `prop_41a31723c97e`, ACT-03 for D0015, proposed at 02:40 UTC today. `OpsStore.submit` allows one proposal per (action, dealer, build). Every later "Send for decision review" on the D0015 recommendation therefore raised `IllegalTransition`. The HTTP boundary turned that into 409 "Request unavailable…", which the owner saw as "not functioning". Fixed: the answer now reports `reviewable: false` with the blocker "It is already in the Decision Center (pending review)". A repeated submit returns `{saved: false, existing: true, proposal, status}` and never queues the proposal twice.
2. **Hosted `demo` mode disables the flow by design.** This is in `Handler`, owned by the Cloud agent. `do_POST` returns 403 for `/api/submit` and `/api/decision`. It strips `ticket` from `/api/ask` and replaces the dashboard queue with `[]` and `readOnly: true`. The button is disabled because `!r.ticket`. The Cloud agent needs to change this (below).
3. **A follow-up re-asked the action instead of explaining it.** "Why was this suggested?" resolved to the previous intent (`action`), so it re-ran the action investigation and repeated the same brief. A bare "Why?" mapped to `why_risk`. The UI also enables the button only on the newest message (`last`), so after any follow-up the earlier recommendation could no longer be sent. Fixed: the new `action_why` intent re-runs the check and explains the same action. The newest message carries its own `ticket`.
4. **No explanation fields existed.** `recommendation` held only the raw rationale string.
5. **Conditional recommendations got a ticket that could never be approved.** Example: ACT-01, which needs both dealers' consent. `Review` approves only ACT-03 and ACT-10 with verified feasibility. Fixed: review is gated, and the blockers are stated (`review_blockers`).

Not causes:

- The 30-minute ticket expiry and the identical-filters check. The UI sends `ws.scope` both times. Tickets now also bind to the asking session.
- The backend in local mode. It issued tickets correctly: the real-data probe before the changes showed `ticket: True` for both action questions.

## Implementation changes

| File | Change |
| --- | --- |
| `frontend/context.py` | `Turn.action` and `Plan.action` remember the recommended action ID. `WHY_ACTION` plus resolution make "Why was this suggested?" and a bare "Why?" after a recommendation the `action_why` intent. It is not used for "why is it at risk", for another named dealer, or after the filters change. `explain()` builds the explanation only from the investigation's typed results. `feasibility()` and `explain_brief()` added. Suggests "Why was this suggested?" after a recommendation (agent mode only). |
| `frontend/server.py` (`Product` only) | `ask_agents` adds `recommendation.explanation`, `reviewable` and `review_blockers`, and issues `ticket` only when reviewable. Tickets bind to session, scope and 30 minutes. `action_why` answers with the explanation, retries with the remembered action, and says honestly when a fresh check no longer gives it. `review_blockers`, `priority`, `review_item` and `allowed_events` added. `queue(store, sandbox)` returns the new Decision Center fields. `handle(action, body, credential="", session=None)` chooses the owner or sandbox ledger. `decision(b, store, sandbox)` labels the sandbox reviewer. Submit is idempotent and reports duplicates. The dashboard returns `decision_mode`. |
| `frontend/sandbox.py` (new) | `Sandboxes` gives each session a disposable SQLite `OpsStore`. It lives in a 0700 temporary folder whose name is a hash, never client text. TTL 2 h, up to 64 sessions, 20 proposals and about 2 MB each. Reading creates no ledger. `close()` removes everything. |
| `frontend/authority.py` | `Review.simulated()` is a gate only for sandbox ledgers. It sets the reviewer role from the event, then runs every existing `Review` check: receipt, trace, finance resolution and a fresh MCP feasibility check. `Review.holds(credential)` recognises owner keys. The durable ledger still requires `authenticate()`. |
| `services/ops_store.py` | New immutable `proposal_notes` table (CREATE IF NOT EXISTS, so existing ledgers gain one empty table at start-up). `submit(..., notes=)` stores the display explanation, and `notes(pid)` reads it. Notes are never a gate input. |
| `docs/architecture/CHAT_CONTRACT.md` | The `/api/ask` explanation and review fields, Decision Center queue fields, `/api/submit` responses, `/api/decision`, and sessions and sandbox. |
| `frontend/test_decision_flow.py` (new), `frontend/test_context.py` | Tests below. |

## Design decisions

- **The explanation never invents values.** `benefit.amount_usd` is non-null only where a tool supports a benefit amount. Today that is the `find_trade_candidates` hypothesis for ACT-01. For ACT-03 the benefit text names the $3.9M projected shortfall as exposure, "not money the action recovers". The action-assessment warning says the same.
- **A projected impact is never an outcome.** `estimated_impact.label` is always `Projected`. `outcome` exists only after a reviewer types in a measurement, and its label is always "Simulated outcome (entered by reviewer)".
- **The sandbox keeps the real safeguards.** Only the role-credential step is replaced by a labelled simulated reviewer. The real-data test approved ACT-03 in a sandbox through the full `Review` gate, including the receipt, the trace and the fresh MCP check.
- **Review is gated to what the workflow can finish:** ACT-03 when verified, and ACT-10 when verified or when only the finance approval is open, in the published runtime. Other actions show a plain blocker instead of a button that leads nowhere.
- **The agent repository was not changed.** `frontend/agent_runtime.connect` requires a clean checkout pinned at `41c4a0d`, so every change is on the Product side.

## API notes for other agents

- **Cloud agent (`Handler` and `main`):** pass `session=<signed anonymous id>` to `Product.handle`, and keep passing `X-Review-Key` as `credential`. In the password-free public mode, allow `/api/submit` and `/api/decision`. Stop stripping `ticket` and stop blanking `queue` and `notifications`: the sandbox isolates them. Call `product.sandboxes.close()` at shutdown. Sandbox stores live in the system temporary folder.
- **UI agent:** show "Review Recommendation" enabled only when `recommendation.reviewable && ticket`. Otherwise list `review_blockers`. Render `explanation`. In Decisions, group by `status` and offer only `allowed_events`. Show "(simulated reviewer)" names, `estimated_impact` as Projected and `outcome.label` as written. Handle `{saved: false, existing: true}` by opening the existing item.

## Verification (actual results)

Commands:

- `.venv/bin/python -m pytest frontend -q`
  - Before: 69 passed, 1 failed, 13 skipped.
  - After: **81 passed, 1 failed, 14 skipped**.
  - The one failure both times is `test_browser`: `ModuleNotFoundError: playwright`, not installed in this venv. It is not caused by this change.
- `AGRIINTEL_D0015_REAL=1 .venv/bin/python -m pytest frontend/test_decision_flow.py -k published -s`: **1 passed** in 13.4 s.
  - It used the published data, the pinned agents, the real `Review` gate, a disposable ledger and a sandbox session.
  - The durable `logs/demo/ops/ops.sqlite` mtime is unchanged. Asking still writes investigation traces to `logs/demo/ops/traces`, as a running server does.
- `.venv/bin/python -m pytest tests/ui/test_components.py tests/ui/test_automation.py tests/ui/test_app_live.py tests/ui/test_final_gate.py tests/ui/test_ops_store.py -q`: 68 passed, identical to the baseline.

New deterministic tests cover:

- The explanation fields.
- Follow-up resolution: five phrasings, plus negative cases.
- Review gating: infeasible, conditional ACT-01, missing cited evidence, already queued.
- Sandbox isolation: two sessions, the owner ledger untouched, no `urlopen` or Slack `_post` call, and a ticket refused by another session.
- The full D0015 workflow: ask, submit, consent lock, approve, assign owner, complete, review outcome, the close-before-outcome lock, the simulated outcome, then closed.
- Approve locked while finance approval is open.
- TTL, LRU and item bounds, and path-safe session IDs.
- `Review.holds` and `Review.simulated` not leaking the role.

Live Gemini calls made: **0**.

### D0015 conversation through `Product` (deterministic path, published synthetic data, not hard-coded)

1. *Why is Dealer D0015 highlighted for priority review?* "D0015 (Corn Belt) is number 1 of 120 on the review list, ready for a manager's review. The model forecasts $8.8M against a $12.7M target for Nov 2026–Jan 2027, a projected shortfall of $3.9M with a 99.2% chance of missing. Measured: it sold 69.6% of target in Aug–Oct 2026. Also noted: open pipeline covers 100% of the gap. The list orders dealers by a provisional risk score; a person decides what happens."
2. *How has this dealer performed against its target, and what is its forecast for the next quarter?* "Measured: 69.6% of target. Retail sales were $8.2M against a target of $11.8M for Aug–Oct 2026, D0015 (Corn Belt). That is $3.6M below target. Forecast (provisional): $3.9M below target is the forecast for D0015 (Corn Belt) in Nov 2026–Jan 2027: $8.8M against $12.7M. The 80% range is $5.6M to $13.6M."
3. *What are the main factors contributing to its predicted shortfall?* "99.2% chance of missing target for D0015 (Corn Belt) in Nov 2026–Jan 2027. The estimate is raised most by the size of the next three-month target, the dealer's size and sales in the last six months, and lowered by the value of open quotes and the value of quotes due soon. This is what the model weighs, not a cause."
4. *Are there any inventory, pipeline or growth opportunities…?* "For D0015 (Corn Belt), against a projected shortfall of $3.9M: Stock: 3 of 21 units are over 180 days old, most in utility compact tractors (2); aged units could be offered to other dealers. Pipeline: 153 open quotes worth $50.8M; the likeliest to close is OP0155170 (84.6%, $351.8K). Growth: 20 customers with parts and service potential, worth $208.7K in gross potential. Quote and customer values are gross potential, not expected revenue."
5. *What would you recommend management do, and can we add that recommendation to the Decision Center?* "$3.9M projected shortfall for D0015 (Corn Belt) in Nov 2026–Jan 2027. It sold 69.6% of target in Aug–Oct 2026. Consider: Dealer performance discussion (ACT-03), led by the territory manager. No approval is open in the sample policy. It can be sent to the Decision Center for review; nothing is done until a reviewer decides." `reviewable: true`, ticket issued.
6. *What action should management consider for dealer D0015?* Same text as question 5. `reviewable: true`, ticket issued.
7. *Why was this suggested?* "Dealer performance discussion (ACT-03) comes first of the 10 playbook actions checked for D0015 (Corn Belt): its feasibility is verified and it applies because observed attainment 69.6% is below 90%. Policy check: trigger met by observed_attainment and model_forecast: attainment 0.696 vs 0.9; model risk 0.99, projected shortfall $3,899,109. Evidence: Sales against target, Aug–Oct 2026: 69.6% ($8.2M of $11.8M); Chance of missing target, Nov 2026–Jan 2027: 99.2%; Projected shortfall, Nov 2026–Jan 2027: $3.9M ($8.8M forecast against $12.7M target; 80% range $5.6M to $13.6M); Stock over 180 days old, 25 Oct 2026: 3 of 21 units. Expected benefit: No benefit amount is supported for this action. It addresses a projected shortfall of $3.9M, which is exposure, not money the action recovers. Feasibility: Every prerequisite in the sample policy is met and no approval is open. Approvals needed: a regional manager's decision in the Decision Center. Limits: Synthetic data and a synthetic sample policy, not an official AGCO policy. Thresholds are assumptions. Exposure is the model's projected shortfall for the dealer, not money any one action recovers." `context.metric` = "Recommendation explanation".

Questions 1 to 4 are dashboard-row answers with no recommendation, so they correctly offer no review. All seven answers have mode `deterministic_fallback`.

**Sandbox Decision Center item after the real workflow:**

- `dealer_name`: "D0015 (Corn Belt)"
- `issue`: "Projected shortfall of $3.9M in Nov 2026–Jan 2027; sold 69.6% of target in Aug–Oct 2026."
- `priority`: "1 of 120 on the review list (provisional risk order)"
- `estimated_impact`: $3,899,109.48, label "Projected", basis "Projected shortfall the action addresses, not money it recovers"
- `approvals`: "Regional manager decision (simulated reviewer)", approved
- `outcome`: retail_attainment 0.696 → 0.75 ratio, the test's typed simulated measurement, label "Simulated outcome (entered by reviewer)"
- `status`: `outcome_recorded`

## E. Latency research: would a faster free model help?

**Measured, from 537 saved investigation traces in `logs/demo/ops/traces`:**

| Path | Count | End-to-end latency, median | Breakdown, median |
| --- | --- | --- | --- |
| LLM-mode investigations (`gemini-3.1-flash-lite`) | 10 | 4,764 ms | Answer generation (`gemini.generate`) 1,375 ms. Passage relevance screen (`agent.screen_relevance`, a second Gemini call) 2,771 ms. Tools and retrieval 587 ms. Validation about 2 ms. Routing under 3 ms. Tokens: 7,930 in, 278 out. |
| LLM-mode data answers | 5 | 1,574 ms | Generation 1,356 ms |
| LLM-mode knowledge answers | 4 | 1,397 ms | Generation 1,274 ms |
| Deterministic path | 518 | 44 ms | Not broken down |

- Cold MCP server start: median 4.2 to 4.3 s locally (58 traces).
- My local probe: first D0015 investigation 10.1 to 15.1 s, including MCP start and embedding load. Later investigations 0.5 s.

**Hosted container smoke** (`../AgriIntel-Final-Demo/logs/final/r2.log`):

- First `/api/dashboard`: 39.4 s and 41.8 s.
- First investigation: 51.3 s in both the integrated and hosted runs, in `deterministic_fallback` mode, so no model was called.
- Knowledge answer: 2.0 s. Submit: 0.02 s. Decisions: 0.34 to 0.48 s.
- **The roughly 51 s is cold start (MCP subprocess, analytics and model artifacts, embeddings), not model generation.** A faster model cannot remove it.

**Current official Google documentation, fetched 2026-12-18.** `ai.google.dev/gemini-api/docs/*` now 301-redirects to `aistudio.google.com/docs/*`.

| Model | Free tier | Thinking levels (default) | Context and tools | Paid price per 1M tokens (input / output) |
| --- | --- | --- | --- | --- |
| `gemini-3.1-flash-lite` (deployed) | Input and output "Free of charge" | minimal / low / medium / high (default **minimal**) | 1,048,576 in, 65,536 out. Function calling and structured outputs supported. Described as "low-latency". Stable. | $0.25 / $1.50 |
| `gemini-3.5-flash-lite` (not on the reviewed free list) | Input and output "Free of charge" | minimal to high (default minimal) | 1,048,576 in, 65,536 out. Function calling and structured outputs supported. "optimized for high-throughput, low-cost execution for subagent tasks". Stable, updated July 2026. | $0.30 / $2.50 |
| `gemini-3.6-flash` | Input and output "Free of charge" | minimal to high (default **medium**) | Stronger reasoning class | $0.75 / $3.75 through 2026, doubling in 2027 |
| `gemini-3.8-flash` | Input and output "Free of charge" | low to high, no minimal (default **medium**) | Stronger reasoning class | $0.75 / $3.75 through 2026, doubling in 2027 |

- The rate-limits page gives no free-tier RPM, TPM or RPD for these models. It says limits "can be viewed in Google AI Studio".
- The thinking page: low means "Fewest tokens, lowest latency". To cut latency, "lower the thinking level" rather than limiting output tokens.

**Recommendation: do not change the model to reduce latency.**

- `gemini-3.1-flash-lite` is already in the lowest-latency class, and its thinking defaults to minimal.
- The 3.6 and 3.8 Flash models default to medium thinking, so they would likely be slower, though better at reasoning.
- `gemini-3.5-flash-lite` is the only plausible same-class alternative. Google publishes no latency figures, so any gain is unmeasured. It would also need a reviewed `FREE_MODELS` change and a benchmark, both outside this task.

The measured levers are elsewhere:

1. **Hosted cold start (about 40 to 51 s):** warm the MCP service, analytics and embeddings before the first request, and keep a minimum replica warm. This is Cloud agent work.
2. **The optional relevance-screen Gemini call (median 2.8 s, about 58% of LLM investigation time):** skip it, run it in parallel, or bound it. This is agent-repository work.
3. **Warm deterministic investigations take about 0.5 s.** They are already fast.

Sources:

- [Models](https://aistudio.google.com/docs/models)
- [gemini-3.1-flash-lite](https://aistudio.google.com/docs/models/gemini-3.1-flash-lite)
- [gemini-3.5-flash-lite](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite)
- [Pricing](https://aistudio.google.com/docs/pricing)
- [Rate limits](https://aistudio.google.com/docs/rate-limits)
- [Thinking](https://aistudio.google.com/docs/thinking)

## README updates

None. `docs/architecture/CHAT_CONTRACT.md` assigns `README.md`, `docs/project/PROGRESS.md` and `CHANGELOG.md` to the integration lead, who should reconcile them. The detailed contract is in `docs/architecture/CHAT_CONTRACT.md`.

## Limitations and open issues

- Hosted public mode needs the Cloud agent's `Handler` changes before the sandbox is reachable over HTTP.
- The UI needs the UI agent's changes to show the explanation, the blockers, the grouped sections and `allowed_events`. Existing fields are kept, so the current UI keeps working. The current button is enabled when `ticket` is present.
- The durable demo ledger still holds `prop_41a31723c97e` (ACT-03, D0015, Proposed). I did not modify it, because it is the owner's ledger. The owner can decide on it with the role keys.
- Sandbox ledgers live in memory and the temporary folder. They do not survive a restart, and they are per process. With several replicas a visitor needs session affinity.
- Proposals saved before this change have no stored notes. They show a reduced explanation, saying so.
- `test_browser` needs Playwright, which is not installed in this venv.

## Next steps

1. The Cloud agent wires `session` into `Handler` and lifts the demo-mode blocks for sandbox requests.
2. The UI agent renders the contract fields.
3. The lead reconciles README, PROGRESS and CHANGELOG, and decides on the stale durable D0015 proposal.
4. Optional, after a reviewed `FREE_MODELS` change: benchmark `gemini-3.5-flash-lite` against the current model, and test bounding the relevance screen.
