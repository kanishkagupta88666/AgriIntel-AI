# Integrated Linux amd64 demo · local release review

The [sample](../README.md#authenticated-sample-walkthrough) remains separate. This Linux package runs the React build, Python dashboard, approved v2 analytical services, LangGraph agents, real stdio MCP tools, local embeddings and decision simulation. The following Azure configuration is proposed only. Obtain owner approval before any provisioning, transfer or deployment.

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

## Proposed configuration for review

1. Confirm the Azure for Students subscription, actual deployment region, policy restrictions, [remaining grants](https://learn.microsoft.com/en-us/azure/cost-management-billing/manage/check-free-service-usage) and budget again. Keep the app, registry and storage together. Use a dedicated Standard Azure Container Registry, disable anonymous pulls and admin credentials, and keep the repository private. Standard has an authenticated public service endpoint. If the owner requires network isolation, stop for a separate [Premium Private Link](https://learn.microsoft.com/en-us/azure/container-registry/container-registry-skus) and networking estimate.
2. After transfer approval, tag the verified local image with the registry's actual login server plus `/agriintel/integrated:<reviewed-tag>`. Use an Entra identity to push only this tag. Verify the stored linux/amd64 manifest against the local manifest and pin the remote image by digest for subsequent approval. Do not push the fixture, a mutable latest tag, the Docker archive as a blob or a build context.
3. Use a dedicated private block blob container, Hot LRS, HTTPS only, public blob access and shared-key authorization disabled. The transfer identity uploads only the matching owner-only `logs/amd/<sha256>.tar` as `<sha256>.tar` via Entra with overwrite disabled. Verify the remote bytes against the SHA-256 before release, then revoke temporary write access. Keep access logs free of credentials. The bundle contains the v2 warehouse, isolated pointers, package inventory, models and marts, index and offline BGE files. It excludes local operations, review credentials and independent test evidence. The image contains its expected SHA-256. A failed identity request, download, hash or inventory check prevents startup.
4. Set single revision, Consumption, 2 vCPU, 4 GiB, 0–1 replicas, HTTP ingress restricted to the environment, insecure ingress disabled, target port 3000. Allow several minutes for cold start, including artifact retrieval. Configure the [HTTP startup probe](https://learn.microsoft.com/en-us/azure/container-apps/health-probes) GET `/healthz` every 10 s with 40 failures allowed, readiness every 10 s and liveness every 30 s, 5 s timeout. Verify probe limits and cold startup on native Azure before inviting users. Use an already approved private access path. [Internal ingress](https://learn.microsoft.com/en-us/azure/container-apps/ingress-overview) alone does not make a Mac browser able to reach the app.
5. Use the image entrypoint. Set `AGRI_HTTPS_HOST` to the exact lowercase ingress FQDN without scheme or port, `AGRI_BLOB_URL` to `https://<account>.blob.core.windows.net/<container>/<sha256>.tar` and `AGRI_BLOB_CLIENT_ID` to the runtime user-assigned identity client ID. The platform provides IDENTITY_ENDPOINT and IDENTITY_HEADER for [managed identity](https://learn.microsoft.com/en-us/azure/container-apps/managed-identity). No SAS query, storage key or registry password. A local check uses a read-only /run/private/bundle.tar mount instead of Azure.
6. Generate three independent random 32-byte values encoded as lowercase hex through secure secret management. Use [Container Apps secret references](https://learn.microsoft.com/en-us/azure/container-apps/manage-secrets) and a read-only secret volume mapping only those three files under `/run/keys`. File `viewer` is the HTTPS Basic password for user `review`, `manager` authorizes simulated management decisions, and `finance` authorizes separate finance resolution. Keep these with distinct reviewers. Rotate via a new revision or restart. No model API key, Slack hook, production ledger or shared publication pointer. The health endpoint returns status only. Keep access restricted even with application authentication.
7. Once separately authorized to deploy, verify private access, cold startup, identity permissions, hash validation, D0015, refusal, public retrieval and review controls. On failure stop the trial, preserve redacted diagnostics, revoke grants and follow the approved resource cleanup plan. The SQLite ledger, trace summaries and notifications are ephemeral per replica. Recycling or scaling to zero loses them. Monitoring runs only while awake. Durable operations need separate storage design and review.

## Least privilege

| Principal | Required access |
| --- | --- |
| Container Apps image pull identity | Pre-create and attach a user-assigned identity. Select it for the registry. Enable [ACR ARM audience authentication](https://learn.microsoft.com/en-us/azure/container-apps/managed-identity-image-pull). Assign AcrPull at registry scope in RBAC mode, or Container Registry Repository Reader conditioned on agriintel/integrated at registry scope in ABAC mode. |
| Application identity | Separate user-assigned identity with [Storage Blob Data Reader](https://learn.microsoft.com/en-us/azure/storage/blobs/assign-azure-role-data-access) scoped to the dedicated artifact container. Only when using Key Vault references, grant Key Vault Secrets User for the required secrets in a dedicated vault. No registry write, storage write or role-management permissions. |
| Temporary uploader | [AcrPush or Container Registry Repository Writer](https://learn.microsoft.com/en-us/azure/container-registry/container-registry-rbac-built-in-roles-overview) according to the registry mode, repository condition in ABAC mode. Storage Blob Data Contributor on only the dedicated container. |
| Provisioning operator | Resource creation/update permissions on the dedicated group and Managed Identity Operator on the identities to attach them. Role assignments require separate scoped RBAC administration authority. Never give those privileges to the app. |

## Illustrative costs in USD

[Azure for Students](https://azure.microsoft.com/en-us/free/students) lists one Standard registry for 12 months. Confirm the specific Standard Registry Unit meter before spending. Central India is an example pending actual region confirmation. [Retail registry rates](https://prices.azure.com/api/retail/prices?$filter=serviceName%20eq%20%27Container%20Registry%27%20and%20armRegionName%20eq%20%27centralindia%27) showed $0.6666/day outside the grant, roughly $20 per 30 days. The bundle fits within an unused 5 GB Hot LRS grant. [Consumption grants](https://learn.microsoft.com/en-us/azure/container-apps/billing) cover about 25 active hours at 2 vCPU and 4 GiB if entirely unused. At [Central India active rates](https://prices.azure.com/api/retail/prices?$filter=serviceName%20eq%20%27Azure%20Container%20Apps%27%20and%20armRegionName%20eq%20%27centralindia%27) the example costs $0.216 per active hour before grants. Budget separately for excess requests, storage operations, transfer, logs, secrets and networking. Avoid dedicated plans, paid private networking and always-on replicas without a cost review.
