# Linux amd64 integrated image review

Session linux-amd64-r3 · 18 December 2026 IST · Codex · integrate/final-demo

## Scope and release identity

The goal was to prepare a local private release for Container Apps review. The existing Mac experience, the earlier fixture sample, frozen benchmarks, analytical artifacts and publication pointers remain in place. No data, partition, model or index regeneration. No cloud writes, repository upload, production activation or independent acceptance.

- Local image `agriintel/integrated:46607ab-687c4f5-5972952-amd64-r3` built on product 46607ab plus the packaging changes in this session. Intelligence 687c4f5, analytical services 5972952, approval d25be7d.
- Local manifest `sha256:62afee188654210b969549dfcb94e2d1ce04eca9719fcf7f422a4c1f1d3f7466`. Docker reported linux/amd64 and 2,638,526,843 bytes. The private Docker save archive is 566,484,480 bytes. Verify its separate checksum file before using it for recovery.
- Keep the 221,726,720-byte SHA-addressed tar separate from the image. Both files reside under ignored logs/amd on the prepared Mac. The tag identifies the source base and packaging iteration. The image manifest identifies the built bytes. No remote tag or digest exists from this session.

## Changes and checks

[Integrated runbook](../../deploy/integrated/README.md) describes the assembler, wheel lock, Azure identity flow, secret files, probes, costs and access requirements. README, deployment guide, integration progress and changelog link the new path. frontend/sealed.py verifies exported sources and warms the pinned offline search service. The normal Mac paths retain their Git checks. Container authentication is separate from fixture routing. The isolated SQLite simulation and local-only scheduled alerts live in temporary storage.

Ran npm --prefix frontend run build, the private context assembler, docker buildx build --platform linux/amd64 --network=none --load with a pinned base and 137 locked wheels, and docker image save. The first trial exposed an omitted demand-validation import. The next exposed a missing Linux account for PyTorch cache discovery. The reviewed build packages the validation code and uses non-login UID 10001. Apple Silicon emulation used the local stack flag documented in the test script.

- Offline HTTP smoke, 2 vCPU and 4 GiB under Docker Desktop emulation. First successful health response approximately 125 seconds after container start. All 15 MCP tools registered, pinned offline retrieval returned passages. The first dashboard took 39.88 s. Sampled memory was 2.43 GiB during dashboard work and 1.71 GiB after the checks. These are samples, not peak or Azure performance estimates.
- Verified synthetic v2 retail revenue against the fixed reference, D0015 provisional projected shortfall, three agents, ten action assessments, explanation tool call, trace persistence and public evidence. D0015 took 11.22 s and returned four charts. Public retrieval took 1.89 s. A second run using deploy/integrated/check.sh and a new disposable volume also passed. The dashboard took 40.57 s, investigation 11.56 s and public retrieval 1.87 s. Both runs used the same verified local image. Only a subset of the registered tools was exercised.
- Unauthenticated UI and API requests returned 401, wrong origin returned 403. An unsupported direct approval request abstained without a ticket. Finance attempting manager approval returned 409. Manager approval, assignment and simulated completion returned 200 and the disposable ledger showed Completed.
- Ran .venv/bin/python -m pytest -q frontend/test_product.py frontend/test_context.py tests/ui/test_final_gate.py deploy/integrated/test_bootstrap.py with 27 passed. Azure identity and blob requests were mocked. Ran uv pip check --python .venv/bin/python with 140 compatible host packages. The running image also passed python -m pip check. Ruff checks passed for the new Python helpers. The full merge suite, independent verification and native cloud trial remain separate.
- Original package validation covered 58 entries. Seven checksums for shared and isolated pointers and index files were unchanged. The local archive audit checked nine layers for application paths, matched the staged code and found no listed sensitive filenames under /opt or credential settings in the image configuration. The focused credential scan covered 19 staged files and 165 exported files. These checks do not certify vulnerability status.

## Release boundary

Subscription entitlements were reviewed read-only. Use the [proposed configuration](../../deploy/integrated/README.md#azure-configuration--awaiting-owner-approval) to confirm region, registry endpoint policy, actual prices, internal reviewer access and disposable ledger semantics. Require owner approval before provisioning or uploading. Verify the exact ACR manifest and artifact bytes before a separately approved deployment. No real messages, commercial operations, paid model evaluations or external transfers were requested for this gate.
