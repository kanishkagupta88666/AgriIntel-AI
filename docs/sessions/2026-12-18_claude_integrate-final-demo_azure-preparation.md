# Azure deployment preparation

Session azure-preparation · 18 December 2026 · Claude Code · integrate/final-demo, starting at 3094f86

## Objective and status

Prepare the approved image for Azure for Students and stop for owner approval. **Nothing was created, uploaded or exposed in Azure.** No data, partition, model, index, image or activation pointer changed. No real Gemini or Slack call was made.

## Verified identities

- Image `sha256:62afee188654210b969549dfcb94e2d1ce04eca9719fcf7f422a4c1f1d3f7466`, linux/amd64, UID 10001. It is a single-platform manifest, so the registry should store the same digest. The saved archive matched its checksum file.
- Artifact `34bbf9ef9061439af1dbb33692516c848fca0ff930e6397e07a7d152b5e275a0.tar`, 221,726,720 bytes, matched its name.
- Checkpoint 3094f86 pushed to the private repository after a secret pattern scan. The two matches in older branch history are a fake key in a redaction test. The real Gemini key and webhook do not occur in Git history or the image build context.

## Changes

| File in deploy/integrated | Purpose |
| --- | --- |
| hosted_start.py | Wraps the image entrypoint: durable ledger, optional Gemini, allowlisted Slack |
| test_hosted.py | 11 tests against an in-memory blob |
| check_hosted.sh, hosted_fake.py | Offline check in the real image with container replacement |
| azure/foundation.bicep | Registry, storage, identities and roles |
| azure/app.bicep | Container Apps environment and app |
| azure/params.py, azure/deploy.sh | Private parameters and one approved stage at a time |

## Design decisions

- The image entrypoint removes Gemini and Slack settings and its ledger is temporary. Mounting a wrapper avoids a rebuild and keeps the approved digest. The wrapper is code outside the image, so review it with the release.
- One conditional blob instead of SQLite on a network file share, where file locking is a risk. A write is acknowledged only once saved.
- Slack sends only exact listed keys, because the snapshot has 28 open alerts (9 critical, 19 warning, synthetic data).
- The startup probe allows 10 failures at 45 s. The earlier proposal of 40 exceeds the schema maximum.

## Results

- Focused tests: 38 passed (deploy/integrated, frontend/test_product.py, frontend/test_context.py, tests/ui/test_final_gate.py). This worktree's environment lacks Playwright, so test_browser fails there. It passed with Playwright added from the sibling Product environment and PLAYWRIGHT_CHROMIUM_EXECUTABLE pointing at the cached Chromium 1255 build.
- check_hosted.sh ran twice under amd64 emulation and passed. The existing smoke test passed inside it. After the first container was destroyed, the replacement restored the ledger and showed the decision as Completed. With the key for dealer D0035 the first container made 1 fake delivery and the replacement made 0.
- Both templates compile with Bicep 0.50.24 without warnings. params.py was run with a throwaway home folder. deploy.sh passed a syntax check only.
- Not run: the full test suite, ruff (absent from this environment), any Azure stage, real Gemini or Slack, independent review.

## Azure facts read in the portal

Azure for Students is active, owned by this account, empty and at 0.00 cost. A university subscription is also visible, so scripts select the student one by name. `northcentralus` is in the allowed regions. Standard registry 0 of 31 days, Hot LRS blob 0 of 5 GB and data transfer 0 of 15 GB used, free until 17 December 2027. The credit balance was not read.

## Limitations and next steps

- Cold start on Azure is unmeasured. It was about two minutes under local emulation, plus image pull. Ingress requests [time out after 240 s](https://learn.microsoft.com/en-us/azure/container-apps/ingress-overview), so the first visit after idle may fail and need a refresh.
- Monitoring and Slack run only while the app is awake.
- The Gemini project tier is unconfirmed. AI Studio in the available browser profile showed first-time onboarding, so the key likely belongs to another Google account.
- Sign-in is a shared password without rate limiting. Unknown visitors can wake the app.
- Next: owner approval, CLI sign-in, then the stages in the [runbook](../../deploy/integrated/README.md#initial-provisioning).
