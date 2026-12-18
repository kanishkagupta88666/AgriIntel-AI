# Private review at zero additional hosting cost

## Integrated Linux demonstration

Use the [integrated image runbook](integrated/README.md) for Azure review. The code image and matching private bundle are separate. This path was tested offline under linux/amd64 emulation. The sample Dockerfile below serves only the earlier fixture walkthrough. No Azure release has been made.

## Current Mac path

Use [the pinned launcher](../docs/handover/FINAL_DEMO.md) for the integrated application. `scripts/demo start` includes a local-only hourly scheduler. Do not add a second scheduler or set a webhook for that process. Use `scripts/demo health` for readiness and `scripts/demo stop` for a controlled stop. The analytical ledger on port 3000 must stay on loopback. This session exercised real MCP locally and the protected sample HTTP boundary in tests. The earlier sample walkthrough did not exercise Docker or cloudflared. The subsequent integrated image checks are documented separately. The manual [protected sample procedure](#authenticated-sample-walkthrough) below is conditional on an existing hostname, free entitlement and explicit access policy. Keep the CI spending gate off unless the owner enables it.

Keep the project private. The owner controls the host, reviewer access, installation of the verified artifacts and whether Slack is allowed to send anything. No public release or external messaging is part of this checkpoint.

## Local product

Use the feature checkout with an existing compatible Python environment, Node 24 and npm. Avoid switching a dirty Mac worktree. For a clean export fetch feat/product-demo and use the [archive instructions](../src/frontend/README.md) with that branch. From its root run

```sh
npm --prefix src/frontend ci
npm --prefix src/frontend run build
PYTHONPATH=src python -m frontend.server --sample
# In another terminal
curl -f http://127.0.0.1:3000/healthz
```

Open http://127.0.0.1:3000 on the host. Stop with Ctrl+C. Keep this single-user server on loopback. Sample mode uses an invented DuckDB fixture, fixed browser response and a separate SQLite ledger. The saved HTML review has no server. Only the local Python app supports durable decisions. No commercial execution endpoint exists.

For actual analytical review, follow the [isolated v2 instructions](../src/frontend/README.md) using existing R and D. A is a clean checkout of fix/p04-remediation at b52f355a45d7e866ffc53e2d24cad240ce20c535. Run from the Product root with the existing agent interpreter containing the shared project dependencies and its approved offline index and embedding cache.

```sh
unset GEMINI_API_KEY AGRIINTEL_INVESTIGATE_ENTRY
"$A/.venv/bin/python" -m frontend.server --root "${R:?isolated v2}" --data-repo "${D:?approved runtime}" --agent-repo "${A:?pinned agent repo}"
```

Without A omit the last flag to keep v2 investigations unavailable. Never fall back to a test answer for a missing agent. With A, frontend.agent_runtime loads the existing agents.workflow.investigate, passes the same root and runtime through MCP, disables dotenv and uses deterministic generation. Both Copilot surfaces share /api/ask and browser-session history. Full Copilot retains evidence, traces and human review. This pairing was exercised locally with the clean documentation successor 687c4f5. No shared publication changes.

## Authenticated sample walkthrough

Use a dedicated sample container. Build from the repo root. The build context is allowlisted, the two base images use SHA256 digests, dependencies are locked, and the container is non-root with temporary storage. The app refuses external access to real operational data. Demo routes allow dashboard and fixture questions only, with tickets and ledger history removed. Health checks test the publication pointer and built entry page, not downstream intelligence.

```sh
docker build -f deploy/Dockerfile -t agri-review .
# Set DEMO_DOMAIN to the actual protected hostname, without scheme.
export DEMO_DOMAIN=review.example.org
export DEMO_PASSWORD_FILE="$HOME/.agri-review-password"
(umask 077; set -C; openssl rand -hex 32 > "$DEMO_PASSWORD_FILE")
deploy/review.sh
```

Use a unique secret outside Git. The script supplies it via stdin to a temporary file inside the container. Retrieve it privately through your password manager. The Docker binding is 127.0.0.1:3301. Do not publish the port on a LAN. No keys go in Vite variables, Actions, command arguments, screenshots or container layers.

1. Only proceed with an existing Cloudflare-managed hostname and free Access entitlement. Otherwise keep the review local. Never use a public quick tunnel.
2. Create a self-hosted Access app for the exact hostname, restrict to named reviewer emails with one-time PIN or SSO and deny everyone else. Disable caching for the host. Create a locally managed named tunnel using cloudflared tunnel login and cloudflared tunnel create agri-review.
3. Copy `deploy/tunnel.example.yml` to `$HOME/.cloudflared/agri-review.yml` outside Git. Replace UUID, credential path, hostname, Access team and application AUD. Run `chmod 600 "$HOME/.cloudflared/agri-review.yml"` and keep the tunnel credential private. Use the following commands from a second terminal with the same domain exported.

   ```sh
   CFG="$HOME/.cloudflared/agri-review.yml"
   cloudflared tunnel --config "$CFG" ingress validate
   cloudflared tunnel route dns agri-review "$DEMO_DOMAIN"
   cloudflared tunnel --config "$CFG" run agri-review
   ```
4. Verify anonymous denial in a private window, then log in via Access and HTTP Basic user review. Verify chart rendering and disabled writes before sharing. Stop cloudflared with Ctrl+C, run docker stop agri-review, revoke reviewer access and rotate the secret. No tunnel has been provisioned here.

## Automation and Slack

Run one [host scheduler](../src/automation/README.md) with AGRIINTEL_DATA_ROOT pointing at the intended isolated publication. Run PYTHONPATH=src python -m automation.schedule --zone America/Chicago --hour 8 first without delivery. Inspect ops, the daily brief and duplicate handling. For authorized synthetic alerts create a Slack app with Incoming Webhooks enabled, select a private test channel and inject SLACK_WEBHOOK_URL into the scheduler process from a secret store. Only then add --send-slack. HTTPS Slack destinations only, no redirects. Failed reservations require review before any resend. No automatic commercial actions. Never connect the external sample container to Slack.

## Evidence and hosting choice

- Linux x86-64, already-built production sample, existing test warehouse, single process. One launch measured 1.06 s to health, 329 ms initial dashboard, 3 ms cached, 24 ms fixture question, 1.75 CPU seconds cumulative and 213 MiB peak RSS via /proc. Build 5.1 MiB, sample state 2.6 MiB, test environment 723 MiB, Docker image about 741 MB. Excludes browser, indexing, models and agent workers. The [integrated Mac measurements](../docs/sessions/2026-12-17_codex_integrate-final-demo_application.md) are separate observations.
- [Render Free](https://render.com/docs/free) sleeps after 15 idle minutes and uses ephemeral storage. [Spaces CPU Basic](https://huggingface.co/docs/hub/spaces-overview) offers 2 vCPU, 16 GB and 50 GB nonpersistent disk. Neither provides the durable local SQLite ledger and always-on scheduling required here. [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages) is static only. No hosted backend selected. The local host must remain running during a review.
- GitHub Actions uses read-only repository permissions with no deployment or secrets. Set a hard zero overage budget for Actions and verify included minutes before setting repository variable FREE_CI_ENABLED=true. Trigger Product sample manually or on subsequent branch pushes. Leave off without a spending block. Run locally with python -m pytest src/frontend/test_product.py tests/ui/test_automation.py -q after building and configuring Playwright.
- The tracked tip was checked for large files and common document, warehouse, model and key extensions. No release clearance. Historical scanner matches, commit identities, document rights and all screenshots still require human review and a full history scan before any public proposal.
