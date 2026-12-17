#!/bin/sh
# Local Apple Silicon or Linux builder. Never push, provision, change Docker settings or mount a live ledger.
set -eu
umask 077
cd "$(dirname "$0")/../.."
export PATH="$HOME/.docker/bin:$PATH"
unset DOCKER_HOST BUILDX_BUILDER
case "$(docker context inspect --format '{{.Endpoints.docker.Host}}')" in
  unix://*) ;;
  *) echo "Select a local Docker context" >&2; exit 1 ;;
esac
ctx="$PWD/logs/amd/build"
tag=${1:-agriintel/integrated:local-$(git rev-parse --short HEAD)-amd64}
if docker image inspect "$tag" >/dev/null 2>&1; then
  echo "Choose a fresh local tag" >&2; exit 1
fi
mkdir -p "$ctx/wheels"
npm --prefix frontend ci --prefer-offline --no-audit --no-fund
npm --prefix frontend run build
"${AGRI_AGENT_REPO:-../AgriIntel-RAG}/.venv/bin/python" deploy/integrated/prepare.py
base=$(awk 'NR==1 {print $2}' deploy/integrated/Dockerfile)
docker run --rm --platform linux/amd64 --cpus=2 --memory=3g \
  -v "$ctx/wheels:/wheels" -v "$ctx/linux-amd64.lock:/pins:ro" "$base" sh -ec '
    grep -v "^torch==" /pins > /tmp/base
    grep "^torch==" /pins > /tmp/cpu
    pip download --disable-pip-version-check --no-deps --only-binary=:all: --require-hashes -d /wheels -r /tmp/base
    pip download --disable-pip-version-check --no-deps --only-binary=:all: --require-hashes -d /wheels -r /tmp/cpu --index-url https://download.pytorch.org/whl/cpu
  '
docker buildx build --builder "$(docker context show)" --platform linux/amd64 --provenance=false \
  --network=none --load -t "$tag" -f deploy/integrated/Dockerfile "$ctx"
docker image inspect --format '{{.Os}}/{{.Architecture}} {{.Id}}' "$tag"
