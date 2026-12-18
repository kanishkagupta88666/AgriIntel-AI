#!/bin/sh
# Run the hosted wrapper in the approved image against a fake in-container blob, then replace the container.
# No network, Azure, Gemini or Slack contact. Run check.sh first for the base image.
set -eu
umask 077
cd "$(dirname "$0")/../.."
export PATH="$HOME/.docker/bin:$PATH"
unset DOCKER_HOST
case "$(docker context inspect --format '{{.Endpoints.docker.Host}}')" in
  unix://*) ;;
  *) echo "Select a local Docker context" >&2; exit 1 ;;
esac
tag=${1:?Pass a local image tag}
bundle=${2:?Pass the local private tar path}
test -f "$bundle"
vol=$(docker volume create)
blob=$(docker volume create)
id=
cleanup() {
  if [ -n "$id" ]; then docker rm -f "$id" >/dev/null; fi
  docker volume rm "$vol" "$blob" >/dev/null
}
trap cleanup EXIT
trap 'exit 1' INT TERM
docker run --pull=never --platform linux/amd64 --rm -i --user 0 --network none \
  --entrypoint python -v "$vol:/run" -v "$blob:/blob" "$tag" -c '
import os, secrets, shutil, sys
from pathlib import Path
os.umask(0o077)
for folder in ("private", "keys", "hosted"):
    Path("/run", folder).mkdir()
with open("/run/private/bundle.tar", "xb") as f:
    shutil.copyfileobj(sys.stdin.buffer, f)
for k in ("viewer", "manager", "finance"):
    Path("/run/keys", k).write_text(secrets.token_hex(32))
Path("/run/keys/slack").write_text("fake")
for root in ("/run", "/blob"):
    for f in [Path(root), *Path(root).rglob("*")]:
        os.chown(f, 10001, 10001)
' < "$bundle"
for f in hosted_start.py hosted_fake.py; do
  docker run --pull=never --platform linux/amd64 --rm -i --user 10001 --network none \
    --entrypoint sh -v "$vol:/run" "$tag" -c "cat > /run/hosted/$f" < "deploy/integrated/$f"
done
start() {
  id=$(docker run --pull=never -d --platform linux/amd64 --cpus=2 --memory=4g \
    --ulimit core=0 --ulimit stack=-1:-1 --read-only --cap-drop ALL \
    --security-opt no-new-privileges --network none \
    --tmpfs /tmp:rw,nosuid,nodev,size=1024m,mode=1777 -v "$vol:/run:ro" -v "$blob:/blob" \
    -e AGRI_HTTPS_HOST=check.invalid -e AGRI_BLOB_CLIENT_ID=fake \
    -e IDENTITY_ENDPOINT=http://fake.invalid -e IDENTITY_HEADER=fake \
    -e AGRI_LEDGER_URL=https://fake.blob.core.windows.net/ledger/ledger.tar \
    -e AGRI_SLACK_ALERTS="${AGRI_SLACK_ALERTS:-}" \
    --entrypoint python "$tag" /run/hosted/hosted_fake.py)
  for i in $(seq 1 80); do
    test "$(docker inspect -f '{{.State.Running}}' "$id")" = true || { docker logs "$id" | tail -20; exit 1; }
    if [ "$(docker inspect -f '{{.State.Health.Status}}' "$id")" = healthy ]; then return; fi
    sleep 5
  done
  echo "Readiness timeout" >&2
  exit 1
}
start
docker exec -i "$id" python - < deploy/integrated/smoke.py
ownercheck() {
  { sed '/^if __name__/,$d' deploy/integrated/azure/owner_check.py
    # smoke.py already decided D0015 in this ledger, so the local run asks about another dealer.
    printf '%s\n' 'QUESTION = QUESTION.replace("D0015", "D0035")' 'from pathlib import Path as P' 'k = {r: P("/run/keys", r).read_text().strip() for r in ROLES}' \
      "import sys; sys.exit(run(Client('http://127.0.0.1:3000', k['viewer'], 'check.invalid'), k, P('/blob/ownercheck.json'), $1))"
  } | docker exec -i "$id" python -
}
ownercheck False
docker exec "$id" python -c 'import json; assert json.load(open("/blob/usage.json"))["asks"] > 0'
docker logs "$id" 2>&1 | grep -E '^(Decision ledger|Slack|FAKE)' || true
docker kill "$id" >/dev/null
docker rm "$id" >/dev/null
id=
echo "Container destroyed. Starting a replacement."
start
docker logs "$id" 2>&1 | grep -E '^(Decision ledger|Slack|FAKE)' || true
docker exec -i "$id" python - <<'PY'
import json
from urllib.request import Request, urlopen
body = json.dumps({"build": "syn-interview-s42-v2.0-3a0ed2a85d"}).encode()
r = urlopen(Request("http://127.0.0.1:3000/api/dashboard", body, {
    "Host": "check.invalid", "Origin": "https://check.invalid", "X-AgriIntel": "product",
    "Content-Type": "application/json",
    "X-Review-Key": open("/run/keys/manager").read().strip()}), timeout=110)  # the owner ledger, not a visitor sandbox
d = json.load(r)
# smoke.py and the owner check each completed one decision
assert len(d["queue"]) == 2 and all(q["to_state"] == "Completed" for q in d["queue"])
print("Decisions survived container replacement:", len(d["queue"]), "Completed · notifications", len(d["notifications"]))
PY
ownercheck True
echo "Hosted wrapper check passed"
