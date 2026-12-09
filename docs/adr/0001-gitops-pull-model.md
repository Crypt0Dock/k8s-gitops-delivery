# 1. Argo CD pulls from Git instead of CI pushing to the cluster

## Status

Accepted

## Context

The usual first version of a Kubernetes pipeline ends with `helm upgrade` or
`kubectl apply` in a CI job. That works, but the CI system then needs a
kubeconfig with write access to the cluster, stored as a CI secret. Anyone who
can change a workflow file, or any compromised action in the workflow, gets that
access too.

At work our pipelines deploy to servers over SSH through an access proxy. Even
with short-lived credentials, the pipeline is a path into production, and the
state of a server is whatever the last successful job left behind. When
someone fixes something by hand, nothing notices.

## Decision

The cluster runs Argo CD, which watches this repository and applies the Helm
chart from `charts/inventory-api` (see `deploy/argocd/application.yaml`).
CI only builds, scans and publishes an image, then commits the new tag to Git.
It never gets credentials for the cluster.

Sync is automated with `prune` and `selfHeal`, so Git is the only way to change
what runs: a manual `kubectl scale` or a deleted Service is reverted within
seconds (tested on k3d, see the README). The Application runs in a dedicated
AppProject that only allows this repository and the `inventory` namespace.

## Consequences

- No cluster credentials in GitHub. The cluster only needs outbound HTTPS to
  GitHub and GHCR.
- Rollback is `git revert` of the tag bump commit, and the history of what ran
  when is the Git log.
- Deploys are not instant: Argo CD polls every 3 minutes by default. A GitHub
  webhook would fix that, but GitHub cannot reach a k3d cluster on a laptop.
- CI goes green before the rollout happens. Whether the new version became
  Healthy is visible in Argo CD, not in the GitHub run. For a real service I
  would add Argo CD notifications or a post-sync check.
- Debugging a failed sync means reading Argo CD's status, one more tool to learn.
