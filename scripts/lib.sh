#!/usr/bin/env bash
# Shared settings for the scripts in this directory. Source it, do not run it.

# Override any of these from the environment, e.g. CLUSTER_NAME=demo make cluster.
CLUSTER_NAME="${CLUSTER_NAME:-gitops-delivery}"
K3S_IMAGE="${K3S_IMAGE:-rancher/k3s:v1.36.7-k3s1}"
LB_PORT="${LB_PORT:-18088}"
API_PORT="${API_PORT:-16443}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# A kubeconfig inside the repo, so nothing here touches ~/.kube/config or
# switches the context you use for real clusters.
export KUBECONFIG="${KUBECONFIG_FILE:-${REPO_ROOT}/.kubeconfig}"
# kubectl writes a discovery cache to ~/.kube/cache even with KUBECONFIG set.
export KUBECACHEDIR="${REPO_ROOT}/.cache/kube"

log() { printf '==> %s\n' "$*" >&2; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

require() {
  local cmd
  for cmd in "$@"; do
    command -v "$cmd" >/dev/null 2>&1 || die "'$cmd' not found in PATH"
  done
}

cluster_exists() {
  k3d cluster list --no-headers 2>/dev/null | awk '{print $1}' | grep -qx "$CLUSTER_NAME"
}
