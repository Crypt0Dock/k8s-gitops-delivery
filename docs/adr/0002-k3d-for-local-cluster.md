# 2. k3d for the local cluster

## Status

Accepted

## Context

I want anyone (including me in six months) to go from a clone to a running
cluster with Argo CD in a few commands, on a laptop with only Docker, and to
throw it away afterwards. The machine I work on is WSL2 with Docker and several
containers already bound to common ports (8080, 8090, ...), so the cluster must
not need root, a VM, or fixed well-known ports.

Options I looked at:

- **minikube**: mature, many addons, but the default drivers want a VM or extra
  setup on WSL2, and it is heavier to start.
- **kind**: Kubernetes in Docker, very close to upstream, the standard for CI.
  It has no ingress controller or load balancer out of the box, so reaching a
  Service from the host needs extra manifests and port mappings.
- **k3d**: k3s in Docker. Starts in about 15 seconds, ships Traefik as ingress
  controller, metrics-server and a local-path storage class, and its load
  balancer maps a host port to the ingress with one flag.

## Decision

Use k3d with a pinned k3s image (`rancher/k3s:v1.36.7-k3s1`), one server node,
the load balancer bound to `127.0.0.1:18088`, and the API on `127.0.0.1:16443`.
`scripts/cluster.sh` writes the kubeconfig to `./.kubeconfig` and never touches
`~/.kube/config`, so it cannot change the context used for real clusters.

Local images go in with `k3d image import` rather than a local registry: one
container less, and the Helm chart does not need a registry-specific value.

## Consequences

- `make cluster` is idempotent and takes under a minute; `make destroy`
  deletes only this cluster by name.
- k3s is not exactly upstream Kubernetes (SQLite instead of etcd, bundled
  components). For this repo it does not matter; for testing controllers or
  etcd behaviour, kind would be the better choice.
- Traefik is k3s-specific. The chart only sets `ingressClassName`, so another
  controller works by changing a value.
- Single node: anti-affinity, PodDisruptionBudgets and node drains cannot be
  tested meaningfully here.
