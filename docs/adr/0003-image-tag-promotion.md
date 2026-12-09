# 3. CI commits the image tag to Git (no Image Updater)

## Status

Accepted

## Context

With a pull model (ADR 1), something has to tell Argo CD that a new image
exists. Two common ways:

1. **CI commits the tag**: after pushing the image, a job edits
   `image.tag` in `values.yaml` and commits it to `main`.
2. **Argo CD Image Updater**: a controller in the cluster polls the registry
   and updates the Application, either through Argo CD's API or by writing back
   to Git.

The tag itself matters as much as how it moves. `latest` or a branch name is
mutable: the same tag points to different images over time, `IfNotPresent`
nodes keep running old ones, and you cannot tell from the manifest what is
deployed.

## Decision

Tag images with the 7-character commit SHA (`ghcr.io/crypt0dock/inventory-api:<sha>`)
and never reuse a tag. The `bump-tag` job in `.github/workflows/ci.yml` runs
only after the image was scanned and pushed, rewrites the single
`image.tag` line in `values.yaml` and commits it as `github-actions[bot]`.

I chose this over Image Updater because the whole chain stays visible in one
place: the commit that changed the code, the CI run, and the commit that
deployed it are all in the Git history, and rolling back is a `git revert` of
the bump. Image Updater would be one more controller to install, configure and
debug, and in its default mode the deployed tag is not in Git at all.

## Consequences

- The bump job needs `contents: write`, the only job with it. If `main` gets
  branch protection that blocks direct pushes, this job breaks; the fix would be
  a GitHub App token allowed to bypass the rule, or keeping deploy state in a
  separate branch or repository.
- Every push to `main`, including docs-only changes, builds a new image and
  rolls the pod. A `paths` filter on the publish jobs would avoid that.
- With several environments, promotion would be a commit that copies a tag
  from one values file to another (dev to prod), reviewed as a PR. This repo has
  a single environment, so that part is not built.
- A push made with `GITHUB_TOKEN` does not start a new workflow run, so the
  bump commit does not loop back into CI.
