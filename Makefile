SHELL := bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := help

VENV        := .venv
PY          := $(VENV)/bin/python
CHART       := charts/inventory-api
IMAGE       := inventory-api:dev
K8S_VERSION := 1.36.0
CLUSTER_NAME ?= gitops-delivery
export CLUSTER_NAME

# Same tool versions as .github/workflows/ci.yml.
HADOLINT_IMAGE := hadolint/hadolint:v2.16.1
TRIVY_IMAGE    := aquasec/trivy:0.77.0
CRD_SCHEMAS    := https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json

.PHONY: help tools venv test lint lint-python lint-shell lint-docker lint-chart image scan \
        cluster deploy-local smoke argocd destroy

help: ## Show targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

tools: ## Install pinned kubectl, k3d, helm, kubeconform, shellcheck into ~/.local/bin
	./scripts/install-tools.sh

$(VENV)/.installed: app/requirements.txt app/requirements-dev.txt
	python3 -m venv $(VENV)
	$(PY) -m pip install --quiet --upgrade pip
	$(PY) -m pip install --quiet -r app/requirements-dev.txt
	touch $@

venv: $(VENV)/.installed ## Create the Python venv with dev dependencies

test: venv ## Run pytest with coverage
	cd app && ../$(PY) -m pytest

lint: lint-python lint-shell lint-docker lint-chart ## Run every linter

lint-python: venv
	cd app && ../$(VENV)/bin/ruff check . && ../$(VENV)/bin/ruff format --check .

lint-shell:
	shellcheck -x scripts/*.sh

lint-docker:
	docker run --rm -i $(HADOLINT_IMAGE) < Dockerfile

# Render twice: defaults (what Argo CD applies) and with every optional
# template switched on, so HPA/PDB/Ingress/ServiceMonitor are validated too.
lint-chart:
	helm lint $(CHART) -f $(CHART)/values-dev.yaml
	mkdir -p build
	helm template inventory-api $(CHART) > build/default.yaml
	helm template inventory-api $(CHART) -f $(CHART)/values-dev.yaml \
	  --set replicaCount=2,autoscaling.enabled=true,serviceMonitor.enabled=true > build/all-on.yaml
	kubeconform -strict -summary -kubernetes-version $(K8S_VERSION) \
	  -schema-location default -schema-location '$(CRD_SCHEMAS)' build/default.yaml build/all-on.yaml
	kubeconform -strict -summary -kubernetes-version $(K8S_VERSION) \
	  -schema-location default -schema-location '$(CRD_SCHEMAS)' deploy/argocd/

image: ## Build the container image locally
	docker buildx build --load -t $(IMAGE) .

scan: image ## Trivy scan, fails on fixable HIGH/CRITICAL
	docker run --rm -v /var/run/docker.sock:/var/run/docker.sock $(TRIVY_IMAGE) \
	  image --quiet --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 $(IMAGE)

cluster: ## Create the k3d cluster (kubeconfig in ./.kubeconfig)
	./scripts/cluster.sh

deploy-local: ## Build, import and helm install into the k3d cluster (no GitOps)
	./scripts/deploy-local.sh

smoke: ## Call /healthz, /readyz, /hosts and /metrics through the load balancer
	./scripts/smoke.sh

argocd: ## Install pinned Argo CD and register the Application
	./scripts/argocd.sh

destroy: ## Delete the k3d cluster created by 'make cluster' (only that one)
	k3d cluster delete $(CLUSTER_NAME)
	rm -f .kubeconfig
