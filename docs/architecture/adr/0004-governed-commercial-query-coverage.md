# ADR 0004: Governed query and growth-opportunity tools (gap G-21)
Status: accepted by the integration lead 2026-12-15, on the project lead's instruction to resolve G-21. The C5 interface change is reviewed with Agent 2 before implementation; Agent 3 is consulted for the outcome-store read.

**Context.** The 11 README section 14 tools cover metrics, risk, forecasts, retrieval, trades, feasibility and scenarios. 21 of the 136 questions in [DATA_QUESTION_COVERAGE.md](../../data/DATA_QUESTION_COVERAGE.md) have no fitting tool: customer and unit lists (replacement, PTx, win-back, aftermarket), flexible groupings, and reads of past decisions. This count is separate from the 21 questions blocked by data gaps; 7 questions are in both lists (FOR-06, REP-03, PTX-03, WIN-03, AFT-04, NBA-04, NBA-06) and need the data fix as well as the tool.

**Decision**
1. **All 11 confirmed tools stay**, with their names and contracts.
2. **Add `query_metrics`**, a governed analytical query. The caller passes a typed request, never SQL:
   - `metric`: one name from the C4 metric registry (allowlist), with its definition version;
   - `group_by`: up to 3 allowlisted dimensions (territory, dealer, family, HP band, size band, crop segment, state, month, quarter, year);
   - `filters`: the shared filter object (`as_of_date`, territory, dealer, family, HP band, period);
   - `sort` on a returned column, `limit` 1 to 500 (default 50).
   The service compiles the request into parameterized SQL over the read-only published snapshot. It enforces a 10 s timeout, caps rows, and returns a `ToolResult` with evidence IDs, `data_build_id`, units and scope. Unknown metrics, dimensions or values are refused.
3. **Add `find_growth_opportunities`**, with `type` ∈ {`replacement`, `ptx`, `winback`, `aftermarket`}, the same filters, and a limit. It reads a Gold opportunity mart built by Agent 1 with versioned rules. Each candidate carries:
   - rule ID and version;
   - eligibility evidence (ownership, age, hours, compatibility, inactivity);
   - unknown prerequisites, listed as unknown;
   - gross potential value, labelled as gross;
   - a model probability only when that model has passed its backtest; otherwise the score is labelled heuristic.
4. **Add `get_action_outcomes`**: a read of the decision and outcome store (C9) by action, owner, status and review date. Approval writes stay outside MCP (README 14).
5. **No unrestricted SQL anywhere.** Neither the LLM nor any client can submit query text. Every tool reuses C4 metrics and published models, so the dashboard and MCP give the same numbers.

**Mapping of the 21 questions**
| Question | Tool | Also needs |
|---|---|---|
| REP-01, REP-02, REP-04, REP-05, EDG-21 | `find_growth_opportunities(replacement)`; REP-05 and EDG-21 via `query_metrics` | REP-02 carries the R1 limitation |
| REP-03 | `find_growth_opportunities(replacement)` with model score | G-03, then a passing backtest |
| PTX-01 | `find_growth_opportunities(ptx)` | — |
| PTX-03 | `find_growth_opportunities(ptx)` with model score | G-07 |
| WIN-01, WIN-02, WIN-04 | `find_growth_opportunities(winback)`; WIN-04 via `query_metrics` | — |
| WIN-03 | `find_growth_opportunities(winback)` | G-04 |
| AFT-01, AFT-08 | `find_growth_opportunities(aftermarket)` | AFT-01 maintenance interval is an assumption |
| AFT-04 | `find_growth_opportunities(aftermarket)` with model score | G-03 |
| GEO-03 | `query_metrics` (demand proxy ÷ dealers by state) | Labelled synthetic proxy |
| FOR-06 | `query_metrics` (lost opportunities by reason) | G-05: a stockout flag |
| NBA-04, NBA-06 | `get_action_outcomes` | G-18: outcome store |
| EDG-13, EDG-18 | `query_metrics` (customer grain, capped) | Synthetic identities only |

**Rejected**
- **Text-to-SQL by the LLM:** it can't be constrained to the metric definitions, and it would expose the schema to injected instructions.
- **Keeping these questions dashboard-only:** the Copilot could then neither answer them nor abstain for the right reason.
- **One tool per question:** this duplicates C4 logic.

**Consequences**
- The MCP tool count rises from 11 to 14. README section 14, the C5 contract and the traceability rows are updated when the tools are implemented, not before.
- Agent 1 owns the metric registry and the opportunity mart; Agent 2 owns the three wrappers and their protocol tests; Agent 3 owns the C9 read service used by `get_action_outcomes`.
- **Acceptance:** every one of the 21 questions returns the value computed by the lead's independent SQL, or abstains with the reason its data gap names. Requests for an unknown metric, a dimension outside the allowlist, a limit over 500 or a 10 s timeout return typed errors. A test proves no tool accepts SQL text.
