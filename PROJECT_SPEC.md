# AgriIntel AI — project specification
Status: v2.0, aligned with README.md on 2026-12-13. **README.md is the confirmed specification and wins any conflict.** This file keeps the capability contracts and metric definitions in short form. Implementation status: see README, "Implementation status".

## Purpose and boundaries
Independent proof of concept for agricultural equipment commercial intelligence, inspired by the AGCO North America Sales Risk & Opportunity Intelligence internship. Not an AGCO product; no access to AGCO private datasets, programs, dealer identities, or architecture. Use US territories as the initial geographic scope; USD throughout. Explicitly distinguish synthetic commercial data, real public evidence, and assumptions. No real CRM writes, email, financing decisions or outreach. The only external message allowed is an optional Slack briefing to a channel the user has authorized.

## Users and workflow
Regional directors, district directors and account managers need to detect risks, investigate evidence and prioritize interventions. One application, three workspaces sharing filters (as-of date, territory, dealer, product family/HP class):
1. Commercial Command Center: retail sales versus target, forecast and inventory exposure, dealer risk ranking, opportunities and market signals. Select a dealer or chart period and investigate.
2. Agentic AI Copilot: contextual question, actual MCP tool calls through LangGraph, quantitative evidence, SHAP where applicable, retrieved source passages and citations, validation status. No unsupported causal claims.
3. Decision & Impact Center: ranked recommendations with owner, supporting evidence, value definition, uncertainty and constraints; inventory proposals, scenario controls, approve/reject/modify/defer history, assigned owners, outcome tracking and feedback. Recommendations come from the versioned Commercial Action Playbook (README section 16). Approval only records a simulated internal action.

## Twelve capabilities and implementation contracts
| Capability | Minimum working implementation | Workspace |
|---|---|---|
| Dealer sales risk | Train and compare logistic baseline and boosted classifier for next-three-month target miss; calibrated scores where feasible | 1,2 |
| Inventory redistribution | Integer-constrained proposals for same compatible product, surplus and destination demand, transfer cost | 1,2,3 |
| Replacement | Fleet age, hours, service and prior purchase; propensity model if adequate labels, otherwise explicit rules | 2,3 |
| Precision agriculture cross-sell | Simulated compatibility matrix plus retrieved product evidence; abstain if compatibility unknown | 2,3 |
| Agricultural market risk | Dated public macro/crop observations and relevant cited market documents | 1,2 |
| Aftermarket | Service due and parts purchase signals; ranked rule or validated model | 2,3 |
| Customer win-back | Inactivity relative to purchasing cycle, prior value and engagement; rule-based ranking | 2,3 |
| Geographic opportunities | County/territory demand proxy and dealer coverage; never claim actual county market share | 1,2,3 |
| Demand forecasting | Seasonal naive baseline and lag-based boosted forecast; test forecast error and intervals if available | 1,2 |
| Pricing/financing simulation | Explicit user-adjustable assumptions and conditional revenue/margin calculations; no causal effect claims | 3 |
| Market research | On-demand workflow over cached public documents; optional scheduled refresh only if implemented | 2 |
| Next-best action | Conditional tool orchestration, evidence checks, ranked options and simulated approval | 2,3 |

## Shared metric definitions
- Manufacturer wholesale revenue: sum of shipment invoice value; dealer retail revenue: sum of customer sale value. Never add them together as enterprise revenue.
- Target attainment: retail revenue divided by matching retail revenue target, same grain and dates. Null if target zero or unavailable.
- Dealer risk: predicted probability that retail revenue in the next three complete calendar months is below the planned target for that window. Model prediction at month-end; not a credit score.
- Headline risk window: the next three complete months, never called "the quarter". Calendar-quarter attainment (realized to date plus forecast) is a separate, separately labeled metric.
- Revenue at risk: expected positive target shortfall from forecast scenarios, E[max(target - revenue, 0)]. If only point forecast exists, label max(target - forecast, 0) projected shortfall, not expected shortfall. Avoid double-counting dealer and regional values.
- Months of supply: inventory on hand divided by projected monthly retail units (forward 12-month forecast divided by 12). If only trailing or shorter-horizon forecast available, label as proxy with definition; zero demand => undefined, not zero. Aggregate units before division. Six months is a contextual benchmark mentioned in provided research, not a universal dealer rule; verify before public attribution.
- Aging: units in dealer stock beyond configurable 180/365-day thresholds; floor-plan expiry exposure is distinct from aging.
- Opportunity value: potential gross transaction value or explicitly labeled probability-weighted value; not incremental revenue or uplift unless measured. Deduplicate mutually exclusive opportunities; inventory transfer value is not automatically sales revenue.

## Nonfunctional requirements
Reproducible seeded generation, local-first Mac compatibility, exact measured row counts/latency, date-aware analytics, parameterized read-only tools, bounded graph retries, evidence IDs for claims, source dates and synthetic flags, no secrets in logs/git, local fallback if cloud/API unavailable. Support missing public data without inventing observations. No hardcoded demo KPIs or prewritten tool traces. UI may use cached computed artifacts, marked with build timestamp. All twelve capabilities are targets; report any incomplete feature accurately.

## Definition of done
All three workspaces render using shared services; at least one complete live investigation from selection through approval; actual model/forecast baseline evaluation, retrieval evaluation, genuine MCP protocol call and trace, three-agent LangGraph routing, live Copilot chart, persisted human decision and simulated outcome review, deterministic validators, automated tests, measured data pipeline and reproducible setup. Supplemental Tableau export and cloud deployment only after core is working.
