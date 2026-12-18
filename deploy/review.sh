#!/bin/sh
# Private synthetic sample only. No shared warehouse, keys or persistent ledger.
set -eu
: "${DEMO_DOMAIN:?Set the Access hostname}"
: "${DEMO_PASSWORD_FILE:?Set an absolute path outside the checkout}"
docker run --rm -i --name agri-review --read-only --cap-drop ALL \
  --security-opt no-new-privileges --tmpfs /tmp --tmpfs /app/logs/react-product:uid=10001 \
  -p 127.0.0.1:3301:3000 -e DEMO_PASSWORD_FILE=/tmp/access \
  --entrypoint sh agri-review -ec '
    umask 077
    cat > /tmp/access
    exec python -m frontend.server --sample --demo-domain "$1"
  ' review "$DEMO_DOMAIN" < "$DEMO_PASSWORD_FILE"
