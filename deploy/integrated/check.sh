#!/bin/sh
# Run one offline test in a private disposable container. No host ports or live ledger.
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
test "$(docker image inspect -f '{{.Os}}/{{.Architecture}}' "$tag")" = linux/amd64
bundle=${2:?Pass the local private tar path}
test -f "$bundle"
vol=$(docker volume create)
id=
cleanup() {
  if [ -n "$id" ]; then docker stop -t 30 "$id" >/dev/null; docker rm "$id" >/dev/null; fi
  docker volume rm "$vol" >/dev/null
}
trap cleanup EXIT
trap 'exit 1' INT TERM
docker run --pull=never --platform linux/amd64 --rm -i --user 0 --network none \
  --entrypoint python -v "$vol:/run" "$tag" -c '
import os, secrets, shutil, sys
from pathlib import Path
os.umask(0o077)
for folder in (Path("/run/private"), Path("/run/keys")):
    folder.mkdir(exist_ok=True)
with open("/run/private/bundle.tar", "xb") as f:
    shutil.copyfileobj(sys.stdin.buffer, f)
for k in ("viewer", "manager", "finance"):
    Path("/run/keys", k).write_text(secrets.token_hex(32))
for d in (Path("/run/private"), Path("/run/keys")):
    for f in [d, *d.iterdir()]:
        os.chown(f, 10001, 10001)
' < "$bundle"
id=$(docker run --pull=never -d --platform linux/amd64 --cpus=2 --memory=4g \
  --ulimit core=0 --ulimit stack=-1:-1 --read-only --cap-drop ALL \
  --security-opt no-new-privileges --network none \
  --tmpfs /tmp:rw,nosuid,nodev,size=1024m,mode=1777 -v "$vol:/run:ro" \
  -e AGRI_HTTPS_HOST=check.invalid "$tag")
for i in $(seq 1 80); do
  test "$(docker inspect -f '{{.State.Running}}' "$id")" = true || exit 1
  if [ "$(docker inspect -f '{{.State.Health.Status}}' "$id")" = healthy ]; then
    docker exec -i "$id" python - < deploy/integrated/smoke.py
    exit
  fi
  sleep 5
done
echo "Readiness timeout" >&2
exit 1
