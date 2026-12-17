#!/bin/sh
# One approved stage at a time: preview | foundation | transfer | revoke | app | usage.
# Every stage except preview and usage changes Azure. Get owner approval first. Never upgrades the subscription.
set -eu
umask 077
cd "$(dirname "$0")/../../.."
export PATH="$PWD/logs/azcli/bin:$HOME/.docker/bin:$PATH"
export AZURE_CONFIG_DIR="$PWD/logs/azcli/config" AZURE_CORE_COLLECT_TELEMETRY=0
unset DOCKER_HOST
here=deploy/integrated/azure
group=agriintel-demo
location=${AGRI_REGION:-northcentralus}
# Defaults are the r3 baseline. Override all three together to deploy a newer image, for example
#   AGRI_RELEASE=<tag> AGRI_IMAGE_DIGEST=sha256:<id> AGRI_ARTIFACT_SHA=<hash> deploy.sh transfer
release=${AGRI_RELEASE:-46607ab-687c4f5-5972952-amd64-r3}
digest=${AGRI_IMAGE_DIGEST:-sha256:62afee188654210b969549dfcb94e2d1ce04eca9719fcf7f422a4c1f1d3f7466}
sha=${AGRI_ARTIFACT_SHA:-34bbf9ef9061439af1dbb33692516c848fca0ff930e6397e07a7d152b5e275a0}
printf '%s' "$release" | grep -Eq '^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$' || { echo "Bad AGRI_RELEASE" >&2; exit 2; }
printf '%s' "$digest" | grep -Eq '^sha256:[0-9a-f]{64}$' || { echo "Bad AGRI_IMAGE_DIGEST" >&2; exit 2; }
printf '%s' "$sha" | grep -Eq '^[0-9a-f]{64}$' || { echo "Bad AGRI_ARTIFACT_SHA" >&2; exit 2; }
export AGRI_IMAGE_DIGEST="$digest" AGRI_ARTIFACT_SHA="$sha"
# The account can also see a university subscription. Pin the student one by name.
az account set --subscription "Azure for Students"
output() { az deployment group show -g "$group" -n foundation --query "properties.outputs.$1.value" -o tsv; }
uploader() { az ad signed-in-user show --query id -o tsv; }

case "${1:-}" in
preview)
  az account show --query '{subscription:name,state:state}' -o table
  if [ "$(az group exists -n "$group")" = true ]; then
    az deployment group what-if -g "$group" -f "$here/foundation.bicep" -p location="$location" uploaderId="$(uploader)"
  else
    echo "Resource group $group does not exist yet. Templates: $here"
  fi ;;
foundation)
  for p in Microsoft.App Microsoft.ContainerRegistry Microsoft.Storage Microsoft.ManagedIdentity; do
    az provider register -n "$p" --wait
  done
  az group create -n "$group" -l "$location" -o none
  az deployment group create -g "$group" -n foundation -f "$here/foundation.bicep" \
    -p location="$location" uploaderId="$(uploader)" --query properties.provisioningState -o tsv ;;
transfer)
  registry=$(output registryName)
  storage=$(output storageName)
  test "$(docker image inspect -f '{{.Id}}' "agriintel/integrated:$release")" = "$digest"
  remote="$registry.azurecr.io/agriintel/integrated"
  az acr login -n "$registry"
  docker tag "agriintel/integrated:$release" "$remote:$release"
  docker push --platform linux/amd64 "$remote:$release"
  docker logout "$registry.azurecr.io"
  stored=$(az acr manifest show-metadata -r "$registry" -n "agriintel/integrated:$release" --query digest -o tsv)
  test "$stored" = "$digest" || { echo "Remote digest differs: $stored" >&2; exit 1; }
  blob="--account-name $storage -c artifacts -n $sha.tar --auth-mode login"
  az storage blob upload $blob -f "logs/amd/$sha.tar" --overwrite false -o none
  check=$(mktemp -d)
  trap 'rm -rf "$check"' EXIT
  az storage blob download $blob -f "$check/copy" -o none
  echo "$sha  $check/copy" | shasum -a 256 -c -
  echo "Verified image $stored and artifact $sha" ;;
revoke)
  az role assignment delete --ids $(output uploaderRoleIds) ;;
app)
  params=logs/azcli/params.json
  trap 'rm -f "$params"' EXIT
  logs/azcli/bin/python "$here/params.py" "$params" "$location" "$(output registryName)" "$(output storageName)"
  url=$(az deployment group create -g "$group" -n app -f "$here/app.bicep" -p "@$params" \
    --query properties.outputs.url.value -o tsv)
  # The owner check sends credentials only to this recorded address.
  printf '%s' "$url" > "$HOME/.config/agriintel/hosted-url"
  chmod 600 "$HOME/.config/agriintel/hosted-url"
  echo "$url" ;;
usage)
  az resource list -g "$group" --query '[].{name:name,type:type}' -o table
  az containerapp replica list -g "$group" -n agriintel --query '[].name' -o tsv 2>/dev/null || true
  az consumption usage list --query '[].{service:consumedService,cost:pretaxCost,currency:currency}' -o table ;;
*) sed -n 2,3p "$0"; exit 2 ;;
esac
