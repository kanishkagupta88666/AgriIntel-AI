# Azure demo verification · 18 December 2026

Codex session r4 on `integrate/final-demo`. Resume the public integrated app from 5aa419f, keep the existing Azure for Students resources and stop for owner review.

The first offline replacement check found that the hosted wrapper requested managed identity credentials after the entrypoint cleared them. The wrapper now captures storage access once. The test transport separates usage and ledger blobs. Azure parameters retain the r3 startup script for rollback. The deployment uses the same private bundle (SHA-256 starting 34bbf9ef), model settings and analytical runtime. No dataset, partition, pointer or training changes.

The hosted r4 app submitted a recommendation successfully but rejected approval. Three evidence IDs used by the playbook were absent from the Gemini narrative citations. The product adapter now records missing references and their source tools in the decision trace only when successful tool results from the same build supply them. The original narrative summary stays intact. Approval still requires the saved receipt and fresh feasibility checks.

## Checks

- Linux amd64 build, `check.sh` and `check_hosted.sh` on r4. Two completed simulated decisions survived offline replacement, with eight events and 28 notifications. Azure restored the separate private owner ledger with zero decision events and 29 notifications.
- `uv pip check --python .venv/bin/python` passed. Focused pytest runs passed 38 hosting tests and six final gate tests. The earlier full verification was not repeated.
- Chromium opened the HTTPS dashboard without credentials, rendered charts, applied and reset D0088, and recovered via Retry after a deliberately interrupted browser request. The Sales vs. Target chart reported synthetic August–October retail of $480.6M against $443.1M. Fresh chat history and switching were verified visually. A burst of questions triggered the rate limit. A later conversation explained ACT-03 successfully.
- D0015 reached 69.6% of target. D0088 reached 50.4%. November–January model shortfalls of $3.90M and $3.03M are provisional synthetic forecasts. Neither is a measured recovery. D0088 displayed six evidence entries and four limitations.
- Separate browser sessions verified simulated rejection, deferral, an empty second queue and sandbox-only access with an invalid role key. The weekday 08:00 America/Chicago briefing is enabled. No Slack test was sent. Actual delivery remains unverified.
- Deployed with `deploy/integrated/azure/deploy.sh app`. Revision `agriintel--0000006` (r4.1) healthy at 100% traffic, Linux amd64 image `sha256:847bd3e989c27804631f9f33a916a363ab5396963526232c728940e1792a944f`. Azure confirmed Gemini available, 15 MCP tools, durable limits, the restored ledger and an empty alert allowlist. The earlier r3 revision remains inactive for rollback.
- On r4.1 the Gemini recommendation and explanation both returned HTTP 200. Submission, approval, assignment, completion, outcome review, recording and closure all returned HTTP 200. The simulated retail attainment example used 69.6% twice. No effect was measured.
- Azure Cost Management returned USD 0.0000028 month to date for agriintel-demo. Posting can lag. No new infrastructure. The app can scale to zero and a cold start can delay first use. Daily limits were checked by configuration, startup and restart tests without exhausting the live quota.

README and traceability updated for the hosted demo. Next step is personal review.
