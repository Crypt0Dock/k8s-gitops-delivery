#!/usr/bin/env bash
# Install a pinned Argo CD into the k3d cluster and register the Application.
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$0")/lib.sh"

ARGOCD_VERSION="v3.6.4"
# sha256 of manifests/install.yaml at that tag; bump both together.
ARGOCD_SHA256="e26d1a14dac27b38af2929a6936954da00f00d4b9721acae37d2fd1c59b2f88d"
MANIFEST_URL="https://raw.githubusercontent.com/argoproj/argo-cd/${ARGOCD_VERSION}/manifests/install.yaml"

require curl kubectl sha256sum
cluster_exists || die "cluster '${CLUSTER_NAME}' not found, run 'make cluster' first"

workdir="$(mktemp -d)"
trap 'rm -rf "$workdir"' EXIT

log "downloading Argo CD ${ARGOCD_VERSION} manifest"
curl --silent --show-error --fail --location -o "${workdir}/install.yaml" "$MANIFEST_URL"
echo "${ARGOCD_SHA256}  ${workdir}/install.yaml" | sha256sum --check --quiet \
  || die "checksum mismatch for ${MANIFEST_URL}"

kubectl create namespace argocd --dry-run=client -o yaml | kubectl apply -f -
# Server-side apply: the Argo CD CRDs are too big for the last-applied annotation.
kubectl apply --server-side --force-conflicts -n argocd -f "${workdir}/install.yaml"

log "waiting for Argo CD components"
kubectl -n argocd rollout status deployment/argocd-server --timeout=300s
kubectl -n argocd rollout status deployment/argocd-repo-server --timeout=300s
kubectl -n argocd rollout status statefulset/argocd-application-controller --timeout=300s

log "registering the inventory-api Application"
kubectl apply -f "${REPO_ROOT}/deploy/argocd/project.yaml"
kubectl apply -f "${REPO_ROOT}/deploy/argocd/application.yaml"
kubectl -n argocd get applications

cat >&2 <<MSG
==> Argo CD is up. UI:
      kubectl -n argocd port-forward svc/argocd-server 8443:443
    then https://127.0.0.1:8443, user admin, password from:
      kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d
MSG
