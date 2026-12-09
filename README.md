# k8s-gitops-delivery

[![ci](https://github.com/Crypt0Dock/k8s-gitops-delivery/actions/workflows/ci.yml/badge.svg)](https://github.com/Crypt0Dock/k8s-gitops-delivery/actions/workflows/ci.yml)

The path from a commit to a running pod, built the way I would want it at work:
a small tested Python service, a non-root image scanned in CI, a Helm chart
with a locked-down pod spec, and Argo CD applying whatever is in Git. Everything
runs locally on k3d. CI never gets credentials for the cluster: it pushes an
image and commits the new tag, and Argo CD pulls the change.

The service is a tiny host inventory API (CRUD on `hostname / ip / environment
/ role`, stored in SQLite) with `/healthz`, `/readyz` and `/metrics`.

```mermaid
flowchart LR
  dev[push / PR] --> ci["GitHub Actions<br/>ruff, pytest, hadolint, shellcheck<br/>helm lint, kubeconform<br/>build + Trivy"]
  ci -->|main only| ghcr[("GHCR<br/>inventory-api:&lt;sha&gt;")]
  ci -->|main only| bump["bot commit<br/>values.yaml image.tag = &lt;sha&gt;"]
  bump --> git[(GitHub repo, main)]
  argo["Argo CD (in k3d)"] -->|polls| git
  argo -->|helm template + apply| ns["namespace inventory"]
  ns -->|pulls image| ghcr
```

## Quick start

Needs Docker, Python 3.13, `make`, `curl`, linux/amd64. Tested on WSL2 (Debian)
with Docker 29.

```bash
make tools          # pinned kubectl, k3d, helm, kubeconform, shellcheck -> ~/.local/bin (sha256 checked)
make test lint      # pytest + ruff, shellcheck, hadolint, helm lint, kubeconform
make scan           # build the image and run Trivy

make cluster        # k3d cluster "gitops-delivery", kubeconfig in ./.kubeconfig
make deploy-local   # build, k3d image import, helm upgrade --install (no GitOps)
make smoke          # /healthz, /readyz, POST+GET /hosts, /metrics through Traefik
make argocd         # Argo CD v3.6.4 + the AppProject and Application
make destroy        # delete this cluster (and only this one)
```

The k3d load balancer listens on `127.0.0.1:18088` and the API server on
`127.0.0.1:16443`; override with `LB_PORT` / `API_PORT`. To use `kubectl`
yourself: `export KUBECONFIG=$PWD/.kubeconfig`.

```bash
curl -H 'Host: inventory-dev.localhost' http://127.0.0.1:18088/readyz
curl -H 'Host: inventory-dev.localhost' -H 'Content-Type: application/json' \
  -d '{"hostname":"web-01","ip":"10.0.10.11","environment":"prod"}' \
  http://127.0.0.1:18088/hosts
```

`make deploy-local` is the fast loop while working on the chart or the app
(namespace `inventory-dev`). The Argo CD Application deploys to `inventory`
from `main` on GitHub, so it only syncs once the repository is pushed and the
first CI run has published an image.

## What happens when I push

- **Pull request**: `python` (ruff, pytest with a coverage floor of 85%),
  `manifests` (hadolint, shellcheck, helm lint, kubeconform on the chart
  rendered twice: defaults and every optional template on) and `image` (build,
  then Trivy fails the job on any HIGH/CRITICAL CVE that has a fix). Nothing is
  published.
- **Merge to main**: the same, then `publish` pushes the exact tarball Trivy
  scanned to `ghcr.io/crypt0dock/inventory-api:<short sha>`, and `bump-tag`
  commits that tag into `charts/inventory-api/values.yaml`.
- **Argo CD** sees the new commit (polling, 3 minutes by default), renders the
  chart and rolls the Deployment: new pod Ready first, then the old one gets a
  5 s `preStop` pause and SIGTERM.
- **Rollback**: `git revert` the bump commit. Argo CD rolls back the same way.

Each job only gets the permissions it needs: `packages: write` on `publish`,
`contents: write` on `bump-tag`, read-only everywhere else.

## Layout

```
app/                 FastAPI service + pytest suite (ruff/pytest config in app/pyproject.toml)
Dockerfile           two stages, python:3.13.18-slim-trixie pinned by digest, uid 10001
charts/inventory-api Helm chart; values.yaml (Argo CD), values-dev.yaml (local loop)
deploy/argocd/       AppProject + Application (automated sync, prune, selfHeal)
scripts/             cluster, deploy-local, smoke, argocd, install-tools (all set -euo pipefail)
.github/workflows/   ci.yml
docs/adr/            design decisions
```

## Security choices

- **No cluster credentials in CI** ([ADR 1](docs/adr/0001-gitops-pull-model.md)).
  Argo CD runs in a dedicated AppProject limited to this repo, the `inventory`
  namespace, and creating that one Namespace.
- **Image**: base pinned by digest; Debian security updates applied at build
  time because Trivy found fixed openssl/glibc CVEs that the upstream image did
  not have yet; pip removed from the runtime stage; numeric non-root user so
  `runAsNonRoot` can be enforced. No `HEALTHCHECK`: Kubernetes ignores it and
  uses the chart's probes.
- **Pod**: `runAsNonRoot`, `readOnlyRootFilesystem` (SQLite and `/tmp` on
  `emptyDir`), `allowPrivilegeEscalation: false`, all capabilities dropped,
  `seccompProfile: RuntimeDefault`, no service account token mounted, CPU and
  memory requests/limits.
- **Supply chain**: tool binaries and the Argo CD install manifest are checked
  against pinned sha256 sums; Trivy runs from its pinned container image rather
  than a third-party action; actions are pinned to major tags.

## Observability

- `/metrics`: `http_requests_total{method,route,status}` and
  `http_request_duration_seconds` (histogram). The `route` label is the route
  template (`/hosts/{hostname}`), not the raw path, so the series count does not
  grow with the number of hosts.
- Logs are one JSON object per line (`ts`, `level`, `logger`, `msg`, plus
  `method`, `path`, `status`, `duration_ms` for requests). Probe and scrape
  requests are logged at DEBUG only.
- `serviceMonitor.enabled: true` renders a ServiceMonitor for the Prometheus
  Operator. It is off by default so the chart installs on a bare cluster.
  [homelab-observability](https://github.com/Crypt0Dock/homelab-observability)
  can scrape the same endpoint, e.g. for an error ratio:
  `sum(rate(http_requests_total{status=~"5.."}[5m])) / sum(rate(http_requests_total[5m]))`.

The hosts this API would describe are built by
[ansible-debian-baseline](https://github.com/Crypt0Dock/ansible-debian-baseline).

## Design decisions

- [ADR 1: Argo CD pulls from Git instead of CI pushing to the cluster](docs/adr/0001-gitops-pull-model.md)
- [ADR 2: k3d for the local cluster](docs/adr/0002-k3d-for-local-cluster.md)
- [ADR 3: CI commits the image tag to Git (no Image Updater)](docs/adr/0003-image-tag-promotion.md)
- [ADR 4: Readiness checks the database, liveness does not](docs/adr/0004-readiness-is-not-liveness.md)

FastAPI rather than Flask because request validation (IP addresses, hostname
pattern, environment enum) comes from type hints through pydantic, with no
extra library, and the OpenAPI docs come for free at `/docs`.

## What I tested locally, and what I could not

Tested on k3d: the Helm release, all requests through the k3d load balancer
and Traefik, the read-only root filesystem and empty capability set inside the
pod, readiness failing without a restart, a rolling update with zero failed
requests, and Argo CD installing and accepting the Application.

Argo CD cannot sync from GitHub until the repository is pushed (it reports
`Repository not found`). To test the GitOps loop anyway, I served a bare clone
of this repo from a `git daemon` container on the k3d network and pointed the
Application at it: it synced and became Healthy, reverted a manual scale and a
deleted Service (`selfHeal`), applied a pushed values change and pruned the
PodDisruptionBudget again after the revert.

Not tested: the GitHub Actions workflow itself (checked with actionlint and by
running the same `make` targets and Trivy command locally), the push to GHCR,
and the bot commit to `main`.

## Known limitations and next steps

- **The store is a SQLite file in an `emptyDir`.** Each pod has its own data
  and loses it on restart or rollout. That is why `replicaCount` is 1 and the
  HPA and PDB templates are off by default. Next step: PostgreSQL (for example
  with CloudNativePG); then two replicas, the PDB and the HPA make sense.
- **One cluster, one environment, no cloud.** No dev/staging/prod promotion;
  ADR 3 describes how I would add it.
- **No secrets yet**, so no secrets manager. When the database arrives, Sealed
  Secrets or External Secrets Operator, never plain Secrets in Git.
- **GHCR package visibility**: k3d pulls anonymously, so the package must be
  public after the first push (or the chart needs an `imagePullSecrets` entry).
  I have not checked GitHub's default for this.
- **The bump commit needs to push to `main`.** With branch protection this needs
  a GitHub App token or a separate deploy branch (ADR 3).
- **Every commit to `main` ships a new image**, docs included. A `paths`
  filter would fix it.
- **`apt-get upgrade` in the Dockerfile** makes two builds of the same commit
  differ slightly. I prefer that to shipping fixed CVEs. Trivy also lists about
  47 HIGH CVEs in Debian packages with no fix available; `--ignore-unfixed`
  lets them through. A distroless or Chainguard base would cut most of them.
- **Not done yet**: SBOM (syft) and keyless signing with cosign, verified at
  admission by Kyverno; Argo CD notifications so a failed sync is visible
  outside the Argo CD UI.
- linux/amd64 only (tool installer and image).
