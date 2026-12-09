#!/usr/bin/env bash
# Quick loop without GitOps: build the image, import it into k3d, helm upgrade.
set -euo pipefail
# shellcheck source=scripts/lib.sh
source "$(dirname "$0")/lib.sh"

NAMESPACE="${NAMESPACE:-inventory-dev}"
RELEASE="${RELEASE:-inventory-dev}"
IMAGE_REPO="inventory-api"

require docker k3d helm kubectl
cluster_exists || die "cluster '${CLUSTER_NAME}' not found, run 'make cluster' first"

log "building ${IMAGE_REPO}:dev"
docker buildx build --load -t "${IMAGE_REPO}:dev" "$REPO_ROOT"

# Tag with the image ID: an unchanged image keeps the same tag (no rollout),
# a rebuilt one gets a new tag, which changes the pod spec and rolls the pods.
image_id="$(docker image inspect --format '{{.Id}}' "${IMAGE_REPO}:dev")"
tag="dev-${image_id#sha256:}"
tag="${tag:0:16}"
docker tag "${IMAGE_REPO}:dev" "${IMAGE_REPO}:${tag}"

log "importing ${IMAGE_REPO}:${tag} into k3d"
k3d image import --cluster "$CLUSTER_NAME" "${IMAGE_REPO}:${tag}"

log "helm upgrade --install ${RELEASE} (namespace ${NAMESPACE})"
helm upgrade --install "$RELEASE" "${REPO_ROOT}/charts/inventory-api" \
  --namespace "$NAMESPACE" --create-namespace \
  --values "${REPO_ROOT}/charts/inventory-api/values-dev.yaml" \
  --set image.tag="$tag" \
  --wait --timeout 3m

kubectl -n "$NAMESPACE" get pods -o wide
