#!/usr/bin/env bash
# Create (or reuse) the local k3d cluster and write its kubeconfig to ./.kubeconfig.
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$0")/lib.sh"

require docker k3d kubectl

if cluster_exists; then
  log "cluster '${CLUSTER_NAME}' already exists, reusing it"
else
  log "creating k3d cluster '${CLUSTER_NAME}' (${K3S_IMAGE})"
  # Traefik (bundled with k3s) answers on port 80 inside the cluster; the k3d
  # load balancer publishes it on 127.0.0.1:${LB_PORT} only.
  k3d cluster create "$CLUSTER_NAME" \
    --image "$K3S_IMAGE" \
    --servers 1 --agents 0 \
    --api-port "127.0.0.1:${API_PORT}" \
    --port "127.0.0.1:${LB_PORT}:80@loadbalancer" \
    --kubeconfig-update-default=false \
    --kubeconfig-switch-context=false \
    --wait
fi

k3d kubeconfig get "$CLUSTER_NAME" > "$KUBECONFIG"
chmod 600 "$KUBECONFIG"
kubectl wait --for=condition=Ready node --all --timeout=120s
log "cluster ready. Use it with: export KUBECONFIG=${KUBECONFIG}"
