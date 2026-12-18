# Integrated Linux amd64 demo · local release review

The [sample](../README.md#authenticated-sample-walkthrough) remains separate. This Linux package runs the React build, Python dashboard, approved v2 analytical services, LangGraph agents, real stdio MCP tools, local embeddings and decision simulation. The Azure baseline described below was deployed on 17 December 2026 (UTC) with owner approval.

## Reproduce privately on the prepared Mac

Start Docker Desktop in the local Linux context. To verify the existing release without rebuilding, run

```sh
cd ~/Projects/AgriIntel-Final-Demo
export PATH="$HOME/.docker/bin:$PATH"
unset DOCKER_HOST
case "$(docker context inspect --format '{{.Endpoints.docker.Host}}')" in unix://*) ;; *) exit 1 ;; esac
release=46607ab-687c4f5-5972952-amd64-r3
archive="logs/amd/integrated-$release.tar"
shasum -a 256 -c "$archive.sha256" || exit 1
docker image inspect "agriintel/integrated:$release" >/dev/null 2>&1 || docker image load -i "$archive"
test "$(docker image inspect -f '{{.Id}}' "agriintel/integrated:$release")" = sha256:62afee188654210b969549dfcb94e2d1ce04eca9719fcf7f422a4c1f1d3f7466 || exit 1
deploy/integrated/check.sh "agriintel/integrated:$release" logs/amd/34bbf9ef9061439af1dbb33692516c848fca0ff930e6397e07a7d152b5e275a0.tar
```

### Build a fresh candidate

Use the Final Demo checkout and existing offline BGE snapshot, logs/demo preview, sibling AgriIntel-RAG at 687c4f5 with its Python environment and sibling AgriIntel-Approved-Runtime at 5972952. Review the worktree first. The product uses current tracked source plus the explicit container helpers. Use a clean checkout for a new release. The build refreshes frontend dependencies and dist, downloads hash-locked wheels and builds from the restricted local context without network access during Dockerfile steps. It does not upload an image.

```sh
cd ~/Projects/AgriIntel-Final-Demo
git status --short
tag="agriintel/integrated:local-$(git rev-parse --short HEAD)-amd64"
deploy/integrated/build.sh "$tag"
sha=$(../AgriIntel-RAG/.venv/bin/python -c 'import json; print(json.load(open("logs/amd/build/code/bundle.json"))["sha256"])')
deploy/integrated/check.sh "$tag" "logs/amd/$sha.tar"
```

The check uses one disposable volume, fresh role keys, read-only root, a private temp filesystem, no host port and no networking. It waits for readiness, exercises actual HTTP calls inside the container and removes its own container and volume. The stack limit flag works around amd64 emulation on Apple Silicon. It is a local test setting. The image is non-root UID 10001. Do not substitute an untrusted image. Keep both archives and build outputs in private ignored storage. Rebuilding can produce a different digest.

### Check the hosted additions

`hosted_start.py` is mounted beside the approved image and starts its unchanged entrypoint. The image digest stays the same. It adds three things the image alone does not have: a durable ledger, Gemini and allowlisted Slack alerts.

```sh
.venv/bin/python -m pytest -q deploy/integrated/test_hosted.py deploy/integrated/test_bootstrap.py
deploy/integrated/check_hosted.sh agriintel/integrated:46607ab-687c4f5-5972952-amd64-r3 logs/amd/34bbf9ef9061439af1dbb33692516c848fca0ff930e6397e07a7d152b5e275a0.tar
```

The second command uses the real image with no network, a fake blob and a fake Slack transport. It completes a decision, destroys the container, starts a replacement and confirms the decision is still there. Set `AGRI_SLACK_ALERTS` to an exact alert key to exercise one fake delivery.

## Azure deployment · baseline deployed, Gemini off

Hosted address: `https://agriintel.calmsky-2767d913.northcentralus.azurecontainerapps.io` (also recorded owner-only in `~/.config/agriintel/hosted-url`). Image `46607ab-687c4f5-5972952-amd64-r3`, manifest digest `sha256:62afee18...f7466`, artifact `34bbf9ef...e275a0`, both verified in Azure after upload. Resources in `agriintel-demo`: registry `agriintelfbk4zi3s7hlv4`, storage `agrifbk4zi3s7hlv4`, identities `agriintel-pull` and `agriintel-app`, environment `agriintel-env` (WorkloadProfiles mode, Consumption profile) and app `agriintel`. The upload roles were revoked. Read in the Azure portal on 18 December 2026: the Azure for Students subscription is active and empty with 0.00 cost, the account is its Owner, and the 12-month free services expire on 17 December 2027. Its region policy allows `northcentralus` and does not show Central India, the earlier example, in the visible part of the list.

| Item | Setting |
| --- | --- |
| Resource group, region | `agriintel-demo`, North Central US |
| Registry | One Standard registry. No admin user, no anonymous pull |
| Storage | StorageV2, Hot LRS, TLS 1.2, HTTPS only. No public blobs, no account keys. Private containers `artifacts` and `ledger`. 7-day soft delete |
| Identities | `agriintel-pull` and `agriintel-app`, user assigned |
| App | Container Apps Consumption profile, 2 vCPU, 4 GiB, 0–1 replicas, single revision, port 3000 |
| Address | Azure-generated HTTPS hostname, external. Plain HTTP on port 80 only answers with a 301 redirect to HTTPS |
| Schedule | KEDA cron rule `daily-window`, 13:00 to 13:15 UTC, one replica, beside the default HTTP rule. Max 1, min 0 |
| Startup probe | GET `/healthz`, 30 s delay, every 45 s, 10 failures, about 8 minutes |
| Readiness, liveness | GET `/healthz` every 10 s and every 30 s, 3 failures, 5 s timeout |
| Logs | No log workspace. Live streaming only |

The earlier plan of 40 startup failures exceeds the [documented maximum of 10](https://learn.microsoft.com/en-us/azure/templates/microsoft.app/containerapps).

### Access

- **Public mode (default when hosted; `AGRI_PUBLIC_ACCESS=0` restores the old Basic-auth mode, described in the next paragraph).** No sign-in. Pages and `POST /api/dashboard|ask|cancel|submit|decision|scenario` are open; any other API path is 403. Kept: Host and Origin same-origin checks, `X-AgriIntel`, `Sec-Fetch-Site`, 16 KB body limit, security headers, per-client 429 with Retry-After (last `X-Forwarded-For` entry), concurrency bound. Privileged actions still need the manager or finance key in `X-Review-Key`; the Product decides which store a call may touch and the Handler passes the credential through unchanged. No request handler can send Slack: briefing and alert posts come only from the scheduler thread. Anonymous sessions: cookie `agri_session` (192-bit random id, HMAC-signed, HttpOnly, Secure, SameSite=Strict, Path=/, Max-Age 7200), at most 500 live sessions (LRU, 2 h lifetime), passed to `Product.handle(..., session=sid)`. Usage limits (per-replica sliding windows and shared UTC daily totals): 8 asks per minute and 60 per hour per session, double that per client address, `AGRI_DAILY_ASKS` (default 400) asks per day, `AGRI_DAILY_LLM_CALLS` (default 250) model calls per day, 60 dashboard calls per minute and 30 other actions per minute per session. The hosted wrapper stores daily totals in private `ledger/usage.json` using the managed identity and conditional writes. The question limit returns HTTP 429. Gemini calls reserve allowance before generation. When the model limit is reached or storage is unavailable, answers fall back to deterministic responses. During storage failures, questions are counted in memory only.

The r4 deployment mounts `hosted-start-r4`. Keep Git commit `f6a3603` available when generating Azure parameters because the rollback revision mounts its original `hosted-start` script. The offline check uses independent files for usage and decisions.
- Old review mode: every page and API needs HTTP Basic user `review` with a random 256-bit password. Only `/healthz` is open and returns status alone. Anyone with the address can reach the sign-in prompt and wake the app. The mounted `hosted_start.py` adds, per replica and in memory: five failed sign-ins per client in 300 s give 429 with Retry-After for that client (the client is the last `X-Forwarded-For` entry, which Azure appends); 30 failures in 60 s across all clients make wrong passwords answer 429 quickly while a correct password is never refused by that global limit; 120 `/api/*` calls per client per minute; at most 6 requests in flight (503 beyond that); 30 s socket timeout; at most 2048 tracked clients. `/healthz` stays open, status only and cached for 3 s. Every response carries nosniff, frame denial, no-referrer, HSTS and `frame-ancestors 'none'`, and the Server header names no interpreter. A request with no credentials, such as a browser's first one, is not counted as a failed guess. IP allowlisting remains available.
- Manager and finance decisions each need a separate 256-bit key. `azure/params.py` creates all three once as owner-only files `hosted-viewer`, `hosted-manager` and `hosted-finance` in `~/.config/agriintel`.
- Keys, the Gemini key and the webhook are Container Apps secrets mounted as files (secret volumes need a workload-profiles environment, see Express below). They are not in the image, Git, the command line or deployment outputs.

| Principal | Access |
| --- | --- |
| `agriintel-pull` | AcrPull on this registry |
| `agriintel-app` | Storage Blob Data Reader on `artifacts`, Storage Blob Data Contributor on `ledger` |
| Owner as uploader, temporary | AcrPush on the registry and Storage Blob Data Contributor on `artifacts`. Removed by the `revoke` stage |

### Decision history

The SQLite ledger and the traces its receipts need are saved as one private blob. A decision is acknowledged only after that save succeeds. If storage is down, the action fails and can be retried. Conditional writes stop an outdated replica from overwriting newer history: it exits and restores the saved copy. If the ledger cannot be read, the app does not start. Open investigation tickets that were not yet submitted are still lost on restart.

### Gemini and Slack

- Gemini is off until the owner confirms in [AI Studio](https://aistudio.google.com/projects) that the key's project shows the Free tier without billing. Only `gemini-3.1-flash-lite` is accepted and any failure falls back to deterministic answers. On the free tier Google may use submitted content to improve its products. That content is the typed question, synthetic results and public passages.
- Slack sends only the exact alert keys listed in `SLACK_ALERTS`. Each delivery claim is saved before sending, so a restart never repeats it. An interrupted send is not retried.

### Stages

Sign in once with `AZURE_CONFIG_DIR=$PWD/logs/azcli/config logs/azcli/bin/az login`. After approval run one stage at a time.

```sh
deploy/integrated/azure/deploy.sh preview      # read only
deploy/integrated/azure/deploy.sh foundation   # registry, storage, identities, roles
deploy/integrated/azure/deploy.sh transfer     # push the image and artifact, then verify both digests
deploy/integrated/azure/deploy.sh revoke       # remove upload access
GEMINI_FREE_CONFIRMED=yes SLACK_ALERTS=<exact key> deploy/integrated/azure/deploy.sh app   # also writes ~/.config/agriintel/hosted-url
deploy/integrated/azure/deploy.sh usage        # resources and recorded cost
```

Leave out either variable to keep that feature off. Model settings `GEMINI_MODEL`, `AGRIINTEL_MODEL_QUERY`, `AGRIINTEL_MODEL_CONTEXT`, `AGRIINTEL_MODEL_RECOMMENDATION` and `AGRIINTEL_MODEL_ALLOWLIST` (default `gemini-3.1-flash-lite,gemini-3.6-flash,gemini-3.8-flash`) pass through as plain environment settings, so models change without a rebuild.

### Deploy a newer image

The registry, storage and identities exist, so only upload access must be restored, then removed again. Build locally (`AGRI_AGENT_REPO=/path/to/agent-checkout deploy/integrated/build.sh <tag>` selects another agent checkout), then:

```sh
export AGRI_RELEASE=<tag> AGRI_IMAGE_DIGEST=sha256:<local image id> AGRI_ARTIFACT_SHA=<bundle sha>
deploy/integrated/azure/deploy.sh foundation   # re-grants the temporary upload roles
deploy/integrated/azure/deploy.sh transfer     # push, then verify both digests
deploy/integrated/azure/deploy.sh revoke
SLACK_ALERTS=<keys, or leave out> GEMINI_FREE_CONFIRMED=yes deploy/integrated/azure/deploy.sh app
python3 deploy/integrated/azure/owner_check.py     # owner, then again with --after-restart
```

The decision ledger blob is kept, so history and Slack delivery claims survive. Defaults in `deploy.sh` and `app.bicep` remain the r3 baseline.

### Owner tools

`azure/owner_check.py` signs in with the owner-only key files (hidden prompt for a missing one), checks the roles and one simulated decision, and with `--after-restart` that the decision survived. It never prints a secret and sends credentials only to the https address in `hosted-url`, which must be under `northcentralus.azurecontainerapps.io`. `azure/owner_keys.py copy <role>|clear|gemini` copies a key to the clipboard, clears it, or stores a Gemini key from hidden input.

### Express environments, found during deployment

The first environment, created with API 2024-03-01 and no explicit mode, came back as `environmentMode: Express`. Express rejected the app with `ExpressCustomScaleRulesNotSupported` and `ExpressVolumeStorageTypeNotSupported` (secret volumes), as the [Express overview](https://learn.microsoft.com/en-us/azure/container-apps/express-overview) lists. It was deleted (no ledger or Slack claim existed) and recreated with API 2026-07-01 and `environmentMode: 'WorkloadProfiles'`, which Azure accepted with the same Consumption profile and no new resource type. Why the default was Express is not documented in anything read. The subscription, region and policy were not the cause on the evidence available, since explicit mode worked. Role assignments can take a few minutes to apply, so a first `transfer` may need repeating. Then verify sign-in, cold start, D0015, refusal, public retrieval and a decision that survives a restart, with Docker stopped on the Mac. To remove everything, delete the `agriintel-demo` resource group. That also deletes the decision history.

### Measured on the hosted address (17 December 2026 UTC, no sign-in)

TLS 1.3 with a valid Microsoft certificate; port 80 only redirects; `/healthz` 200 with no body; 401 on every page and API path tried; wrong passwords throttled after five; cold start 65 s from zero replicas; scale to zero about 5 to 6 minutes after the last request; no secret values in logs or `az containerapp show`; Slack: one send, then "already handled" on three later starts. The signed-in owner check has not been run on the hosted address. Daily window arithmetic: about 15 min window plus 5 min cooldown is 20 min a day, about 10 h a month, against about 25 h free, leaving about 15 h for visits. Billing data had not appeared yet.

## Costs in USD

Rates are from the [retail price API](https://prices.azure.com/api/retail/prices) for North Central US. Free usage was read in the portal, except the Container Apps grant, which comes from [its billing page](https://learn.microsoft.com/en-us/azure/container-apps/billing).

| Item | Free allowance | Rate beyond it |
| --- | --- | --- |
| Standard registry | 31 registry-days a month, 0 used | 0.6666 a day |
| Hot LRS blob | 5 GB, 0 used. This needs about 0.23 GB | 0.0208 per GB-month |
| Container Apps | 180,000 vCPU-s and 360,000 GiB-s a month, about 25 active hours at this size | 0.216 per active hour |
| Data transfer out | 15 GB a month, 0 used | Not estimated |

Expected cost is 0 within these allowances. Time above 25 active hours a month uses the student credit. The app scales to zero when idle, but every wake, including one by an unknown visitor, uses active time. Azure states the subscription is disabled when the credit runs out unless the owner [chooses pay-as-you-go](https://azure.microsoft.com/en-us/free/students). Do not choose it. The remaining credit balance was not read.


## Daily Slack briefing (owner-authorized, synthetic data)

Schedule: weekdays 08:00 America/Chicago (DST-aware). KEDA cron `55 7 * * 1-5` to `15 8 * * 1-5` with `timezone: America/Chicago` brings one replica up; `cooldownPeriod` 600 s keeps it up after the window so the send and the Blob ledger save complete. The server's monitor thread (`--daily`) checks every minute; the full monitoring tick stays hourly. The brief is built from the active published snapshot and the dashboard feeds (revenue and attainment, three dealers furthest behind, projected shortfalls, aged and floorplan-expiring stock, growth opportunities, management attention, link from `AGRI_PUBLIC_URL`, default the app's own https host), labelled "SYNTHETIC DEMONSTRATION DATA". Dedup: the claim `brief:YYYY-MM-DD` (Central date) is written to the ledger and saved to Blob before the send; the outcome (`sent` or `failed` with an HTTP code or exception name, never the URL) is logged in `notification_log` (subject `daily-briefing`, shown in the app's notification area). A failure is recorded and not retried. A replica woken between 08:00 and 12:00 on a weekday by a visitor also sends if the day has no record; later wakes skip the day. `SLACK_BRIEFING=1` makes `azure/params.py` pass the webhook (bicep `slackBriefing` defaults true; no webhook means nothing is sent). `briefing_status` in the dashboard response gives timezone, schedule text, last run, last status, `delivered_to_slack`, detail, the latest brief excerpt and `next_scheduled`.

One-off test (not scheduled), from the repository root with a published snapshot:

    AGRIINTEL_DATA_ROOT=<root> AGRI_PUBLIC_URL=<app url> python -m automation.briefing_slack --test --dry-run
    AGRIINTEL_DATA_ROOT=<root> AGRI_PUBLIC_URL=<app url> python -m automation.briefing_slack --test --webhook-file <file>

It sends once ("AgriIntel Daily Briefing — Test", key `briefing-test` in `<root>/ops/ops.sqlite`) and a second run says "Refused: already sent at ...". Add `--data-repo <runtime repo>` to include forecast and growth sections (otherwise stated as not available). Dedup is in the ledger of the root it runs against: it does not see the hosted Blob ledger.

Active-hours estimate: a 20 min window plus 10 min cooldown is about 30 min per weekday, about 11 h per month (21.7 weekdays) against about 25 h of the free 2 vCPU grant (180,000 vCPU-s), leaving about 14 h for visits. This is arithmetic, not a billing measurement.
