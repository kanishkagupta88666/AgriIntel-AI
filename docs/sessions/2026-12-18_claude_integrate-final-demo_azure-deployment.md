# Azure deployment session

- Session: 2026-12-18 (Azure timestamps are 17 December 2026 UTC), agent Claude (cloud infrastructure), branch `integrate/final-demo`.
- Objective: harden the hosted wrapper, deploy the r3 baseline (Gemini off) to the Azure for Students subscription, verify from outside, hand the owner a credential check.

## What changed (only under `deploy/`)
- `hosted_start.py`: `Guard` and `harden()` subclass the product `Handler` through `authorized`, `do_GET`, `do_POST` (and `do_HEAD` if present). Per-client and global failed sign-in throttling (429 plus Retry-After), per-client `/api/*` rate, bounded concurrency (503), bounded memory, cached status-only `/healthz`, security headers, no Server version. Refuses to start unhardened if a hook is missing. Slack text is prefixed "SYNTHETIC DEMONSTRATION TEST". `materialize()` can write keys from secret variables (kept as a harmless fallback).
- `azure/app.bicep`: image digest and artifact hash are parameters; model settings pass-through; cron rule `daily-window` (13:00 to 13:15 UTC) beside the HTTP rule; explicit `environmentMode: WorkloadProfiles` (API 2026-07-01).
- `azure/deploy.sh`, `params.py`, `build.sh`, `prepare.py`: `AGRI_RELEASE`, `AGRI_IMAGE_DIGEST`, `AGRI_ARTIFACT_SHA`, `AGRI_AGENT_REPO`; app stage records the URL in `~/.config/agriintel/hosted-url`; `params.py --keys-only`.
- New: `azure/owner_check.py`, `azure/owner_keys.py`, `test_owner_check.py`; `check_hosted.sh` also runs the owner check against the local container before and after replacement.

## Commands and real results
- Tests: `.venv/bin/python -m pytest -q deploy/integrated/test_hosted.py deploy/integrated/test_owner_check.py` gave 30 passed.
- `check_hosted.sh`: an early run failed only because the owner check asked about D0015 after smoke.py had decided it. The local run asks about D0035 instead. The final run passed: smoke, 16 owner-check lines before replacement, and after replacement both decisions Completed plus the owner check `--after-restart` PASS.
- Azure: providers registered, `foundation` succeeded (registry, storage, 2 identities, roles). `transfer` pushed the image and artifact and verified `sha256:62afee18...f7466` and `34bbf9ef...e275a0`. `revoke` removed both upload roles; the remaining roles are AcrPull, Blob Reader on `artifacts`, Blob Contributor on `ledger`.
- App stage, three attempts: (1) Express environment rejected the cron rule; (2) rejected secret volumes, and an EmptyDir plus secret-variable workaround then failed with `PermissionError` on `/run/keys` (the app never reached the ledger or Slack); (3) environment and app deleted and recreated as WorkloadProfiles, which succeeded. A second app deployment added the cron rule (it had defaulted off).
- Exposure checks (no sign-in): TLS 1.3, Microsoft certificate valid to 26 Mar 2027, verify ok. Plain HTTP on port 80 returns 301 to HTTPS, no content. `/healthz` 200, empty body, headers present. 401 on every page and API path tried (20 paths including `/ops/ops.sqlite`, `/.env`, `/frontend/server.py`, traversal forms). Ports 22, 3000, 8080, 5432 closed. Seven wrong passwords gave five 401 then 429 with Retry-After; a spoofed first `X-Forwarded-For` entry did not evade it; `/healthz` stayed 200.
- Cold start: replica none to `/healthz` 200 in 65 s (ledger restore, warm-up). Scale to zero came about 5 to 6 minutes after the last request (cooldown 300 s).
- Logs, `az containerapp show` and deployment records contained none of the five secret values (checked by substring, nothing printed). Secrets show as `None`.
- Slack: first start logged `Slack: 1 sent, 0 already handled, 0 failed`; each later start (two restarts and one cold start) logged `0 sent, 1 already handled`. One message in total.
- Cost: `az consumption usage list` returned no rows yet (billing lags). Active time so far is under one hour of the 25 hour free grant.

## Limits
- The owner check has not run against the hosted address, by instruction. It passed against the real image in a local container (before and after replacement) and against a fake server in unit tests.
- Throttle state is per replica and resets on restart.
- Cron window: about 15 min plus 5 min cooldown a day is roughly 10 hours a month, leaving about 15 hours of the 25 for visits. Measured only for cold start and scale-in, not over a month.
- Gemini is off. The final image is needed for its outbound content guard.
