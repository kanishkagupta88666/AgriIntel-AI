# AgriIntel AI hosted demo · 18 December 2026

The [Azure demo](https://agriintel.calmsky-2767d913.northcentralus.azurecontainerapps.io) uses synthetic commercial records through October 2026, provisional model outputs, public market documents and simulated decisions. Release r5 is ready for personal review. Independent production acceptance remains outside this release.

## Response time

One sequential pass per release used the same four questions, snapshot and HTTPS client. Times in seconds include the entire response body. Each pass started after the service was ready. No percentile or reliability claim follows from individual requests.

| Question | r4.1 | r5 | r5 fresh Chromium session |
|---|---:|---:|---:|
| Last available quarter retail sales | 0.36 | 0.29 | 0.30 |
| Best territory | 0.32 | 0.28 | 0.30 |
| What action should management consider for dealer D0015? | 4.89 | 5.44 | 3.28 |
| Why is D0088 at risk of missing target and what should we do? | 12.45 | 5.21 | 3.95 |

The matched D0015 request took 0.55 seconds longer. The D0088 request was 7.24 seconds faster. Neither warm pass reproduced a multi-minute model call. Network transfer, quota checks and other work outside the agent trace can add delay. The traces do not explain all of the earlier D0088 wait.

| Measured stage in seconds | D0015 r4.1 → r5 | D0088 r4.1 → r5 |
|---|---:|---:|
| Routing | <0.001 → 0.003 | <0.001 → <0.001 |
| Initial commercial tools | 0.164 → 0.292 | 0.154 → 0.165 |
| Two public document searches combined | 0.133 → 0.121 | 0.121 → 0.106 |
| Gemini relevance screens combined | 1.992 → 0.999 | 1.957 → 0.912 |
| Playbook evaluation | 0.795 → 1.226 | 0.782 → 0.883 |
| Gemini generation | 0.832 → 1.082 | 1.120 → 1.463 |
| Answer validation | 0.001 → 0.002 | 0.005 → 0.005 |
| Reported server latency | 4.127 → 5.134 | 11.605 → 4.924 |
| Response headers to last byte | 0.46 → <0.01 | 0.55 → <0.01 |

The generation and screening timings include provider handling and local allowance checks. Neither pass showed a model rate limit or a validation retry. The earlier browser run hit an application request limit. The hosted adapter budgets up to 24 seconds less elapsed time for investigations, with about 18 seconds for the graph. The browser stops waiting after 35 seconds. Classification, screening and generation have budgets of 2.5, 3 and 6 seconds. SDK auto-retries are disabled and validation can request one retry. A provider failure can produce a verified calculation or an explicit refusal.

Azure created revision 7 at 07:44:43 UTC. The ledger restored at 07:45:31 and the server began listening at 07:45:51.8, about 69 seconds from creation. This measures deployment startup. An idle wake was not timed separately. Analytical startup took 7.61 seconds in parallel with 16.08 seconds to connect 15 MCP tools. Retrieval readiness then took 0.24 seconds. Subsequent reads reuse the isolated analytical process. The API reuses scoped dashboard results, screens combined document results once when possible and compresses larger responses.

## Hosted verification

- A fresh Chromium context opened the dashboard without credentials in 3.09 seconds and rendered five charts. Applying D0088 and resetting restored the expected scopes. Sales were $480.6M against $443.1M. South led at 121.1% attainment. New Chat separated the questions and switching restored the first answer. Details showed deterministic calculation and passed validation.
- The [activity panel](../screenshots/final/synthetic-v2-activity.png) reported real stages for D0088. Cancellation returned true and the panel showed Cancelled at 1.4 seconds. A new investigation validated with Gemini. Observed attainment was 50.4%. The follow-up took 0.28 seconds and reported $3.9M below target in August–October. The November–January forecast showed 92.8% miss risk and approximately $3.0M projected shortfall.
- D0015 reached 69.6% of target and had a provisional $3.9M projected gap. The validated Gemini investigation suggested ACT-03, a territory manager discussion. A deterministic explanation reused the receipt in 0.28 seconds. The browser displayed six evidence items and four limitations. Submission and simulated approval both returned HTTP 200. The next available action was Assign owner.
- A separate anonymous session saw an empty practice queue. The cookie was Secure, HttpOnly and SameSite Strict. A privileged route returned 403. The [r4 and r4.1 browser record](2026-12-18_codex_integrate-final-demo_r4.md) covers interrupted-request Retry, chart context, rejection, deferral and a simulated outcome through closure. These unchanged paths were not exercised again.
- Azure restored the private ledger with zero owner decision events and 29 notifications. Startup confirmed durable usage storage. Daily caps remain 400 questions and 250 Gemini calls. Tests cover enforcement and restoration without spending the public quota. The weekday 08:00 America/Chicago briefing is enabled with a scheduled wake. The dashboard reported no briefing sent yet. No test was sent. The individual alert list is empty.

## Build and regression evidence

Product and agent source `6cc8cf85f99e9fab852dc8a87faa8af7ffd8d7f3` and approved analytics `5972952` produced Linux amd64 image `agriintel/integrated:6cc8cf8-amd64-r5`. The registry and Azure agree on `sha256:0554a993a2727f7ecc5e30145933523f835cba0173c0a22b031751bda9f59faa`. The verified private bundle SHA-256 remains `34bbf9ef9061439af1dbb33692516c848fca0ff930e6397e07a7d152b5e275a0`. No model, publication or shared pointer changed. Revision `agriintel--0000007` is healthy at 100% traffic. Revision `agriintel--0000006` remains available for rollback.

The offline amd64 container under Apple Silicon emulation passed startup, dashboard and permissions checks. Its investigation reached the deadline at about 20 seconds. The same HTTP smoke assertions on native hardware with a loopback server, identical source and disposable copy of the verified inputs passed, including a 1.20-second D0015 investigation, public retrieval, role checks and completion. The live Azure amd64 checks above separately verified the deployed image.

One pytest run over tests, frontend and deploy/integrated recorded 802 passes, 23 failures and 16 skips. Focused reruns passed 20 and then the remaining three. Fixes covered legacy snapshot selection, validation attempts, approval safeguards, browser fixture compatibility, waterfall totals and the approved provisional ranking score. The projected monetary gap calculation remains unchanged. The React build, finance tests and Python dependency check passed.

## Consolidation

The final tree incorporates the product work from #16 and #17, browser dependencies and review evidence from #18, the verified data history from #19, and the approved data and agent branches. Commit `2c45315` retains unique release notes and the read-only evaluation viewer and test from #20 and #21. The older pipeline variants remain in their branches. Historical material includes the [evaluation protocol](https://github.com/kanishkagupta88666/AgriIntel-AI/blob/53fa9a6d3c726048985030e2a790a75b9d50020f/docs/ML_EVALUATION_PROTOCOL.md), [independent agent findings](https://github.com/kanishkagupta88666/AgriIntel-AI/blob/8cffb7267fe32663a60edc8bd82df6da0194f4a1/docs/P04_VERIFICATION.md) and [remediation record](../rag/P04_REMEDIATION_STATUS.md). Those findings apply to earlier revisions. This release does not claim independent reapproval.

Azure for Students retained HTTPS, private storage, managed identities and zero-to-one scaling. The consumption details available through December 17 showed USD 0.0000028 for this resource group in December. Billing data can lag. No additional infrastructure was provisioned.
