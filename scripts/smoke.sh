#!/usr/bin/env bash
# Hit the API through the k3d load balancer and Traefik, like a real client would.
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$0")/lib.sh"

HOST_HEADER="${HOST_HEADER:-inventory-dev.localhost}"
BASE_URL="http://127.0.0.1:${LB_PORT}"

require curl

call() {
  curl --silent --show-error --fail --max-time 5 -H "Host: ${HOST_HEADER}" "$@"
}

log "waiting for ${HOST_HEADER} to answer on ${BASE_URL}"
# Traefik returns empty replies/404 for a few seconds after a fresh install.
ready=false
for _ in $(seq 1 30); do
  if curl --silent --fail --max-time 5 -o /dev/null -H "Host: ${HOST_HEADER}" "${BASE_URL}/readyz"; then
    ready=true
    break
  fi
  sleep 2
done
[[ "$ready" == true ]] || die "${HOST_HEADER} not ready after 60s"

log "GET /healthz";  call "${BASE_URL}/healthz"; echo
log "GET /readyz";   call "${BASE_URL}/readyz"; echo

log "POST /hosts (web-01)"
code="$(curl --silent --output /dev/null --write-out '%{http_code}' --max-time 5 \
  -H "Host: ${HOST_HEADER}" -H 'Content-Type: application/json' \
  -d '{"hostname":"web-01","ip":"10.0.10.11","environment":"prod","role":"nginx"}' \
  "${BASE_URL}/hosts")"
case "$code" in
  201) echo "created" ;;
  409) echo "already there (pod kept its data since the last run)" ;;
  *) die "unexpected status ${code} from POST /hosts" ;;
esac
log "GET /hosts/web-01"; call "${BASE_URL}/hosts/web-01"; echo

log "GET /metrics (http_requests_total)"
call "${BASE_URL}/metrics" | grep '^http_requests_total' || die "no request metrics exposed"
log "smoke test passed"
