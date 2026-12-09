#!/usr/bin/env bash
# Install the pinned CLI tools (linux/amd64) into BIN_DIR, checking sha256.
# Used by CI and locally, so both run the same versions.
#   scripts/install-tools.sh                 # everything
#   scripts/install-tools.sh helm kubeconform
set -euo pipefail

BIN_DIR="${BIN_DIR:-${HOME}/.local/bin}"

KUBECTL_VERSION="v1.36.8"
KUBECTL_SHA256="ce77dd448bc306a1dee7b5913fa805b2dd1d6039340b8032b17be1b1c0c79f4d"
K3D_VERSION="v5.9.0"
K3D_SHA256="06d8f25bc3a971c4eb29e0ff08429b180402db0f4dec838c9eac427e296800a0"
HELM_VERSION="v4.3.3"
HELM_SHA256="6cdf79e68da335e67f615c89c9ff090ff4733dbfef5ee8fd5f93ffbdd7460656"
KUBECONFORM_VERSION="v0.8.0"
KUBECONFORM_SHA256="9bc2bffbf71f261128533edaf912153948b7ff238f9a531ae6d34466ec287883"
# ShellCheck publishes no checksums; this hash was recorded on first download.
SHELLCHECK_VERSION="v0.12.0"
SHELLCHECK_SHA256="28827970d4166f58329182a0593f506ea54b40e34f18414ff43392baff9dc754"

workdir="$(mktemp -d)"
trap 'rm -rf "$workdir"' EXIT

fetch() {
  local url="$1" sha="$2" out
  out="${workdir}/${url##*/}"
  curl --silent --show-error --fail --location -o "$out" "$url"
  echo "${sha}  ${out}" | sha256sum --check --quiet || { echo "checksum mismatch: $url" >&2; exit 1; }
  printf '%s' "$out"
}

install_kubectl() {
  install -m 0755 "$(fetch "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl" "$KUBECTL_SHA256")" "${BIN_DIR}/kubectl"
}

install_k3d() {
  install -m 0755 "$(fetch "https://github.com/k3d-io/k3d/releases/download/${K3D_VERSION}/k3d-linux-amd64" "$K3D_SHA256")" "${BIN_DIR}/k3d"
}

install_helm() {
  tar -xzf "$(fetch "https://get.helm.sh/helm-${HELM_VERSION}-linux-amd64.tar.gz" "$HELM_SHA256")" -C "$workdir"
  install -m 0755 "${workdir}/linux-amd64/helm" "${BIN_DIR}/helm"
}

install_kubeconform() {
  tar -xzf "$(fetch "https://github.com/yannh/kubeconform/releases/download/${KUBECONFORM_VERSION}/kubeconform-linux-amd64.tar.gz" "$KUBECONFORM_SHA256")" -C "$workdir"
  install -m 0755 "${workdir}/kubeconform" "${BIN_DIR}/kubeconform"
}

install_shellcheck() {
  tar -xJf "$(fetch "https://github.com/koalaman/shellcheck/releases/download/${SHELLCHECK_VERSION}/shellcheck-${SHELLCHECK_VERSION}.linux.x86_64.tar.xz" "$SHELLCHECK_SHA256")" -C "$workdir"
  install -m 0755 "${workdir}/shellcheck-${SHELLCHECK_VERSION}/shellcheck" "${BIN_DIR}/shellcheck"
}

[[ "$(uname -sm)" == "Linux x86_64" ]] || { echo "only linux/amd64 is supported" >&2; exit 1; }
mkdir -p "$BIN_DIR"

tools=("$@")
[[ ${#tools[@]} -gt 0 ]] || tools=(kubectl k3d helm kubeconform shellcheck)
for tool in "${tools[@]}"; do
  case "$tool" in
    kubectl|k3d|helm|kubeconform|shellcheck) "install_${tool}"; echo "installed ${tool} -> ${BIN_DIR}/${tool}" ;;
    *) echo "unknown tool: ${tool}" >&2; exit 1 ;;
  esac
done
