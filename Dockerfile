# syntax=docker/dockerfile:1

# Pinned by digest so a rebuild of the same commit gets the same base layers.
# Bump it on purpose (Dependabot or by hand), not by accident.
ARG PYTHON_IMAGE=python:3.13.18-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

FROM ${PYTHON_IMAGE} AS build
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
COPY app/requirements.txt /tmp/requirements.txt
RUN /opt/venv/bin/pip install -r /tmp/requirements.txt \
    && /opt/venv/bin/pip uninstall -y pip

FROM ${PYTHON_IMAGE}
# Debian security fixes land before the python image is rebuilt (Trivy flagged
# fixed openssl/glibc CVEs on the pinned digest), so apply them here. This trades
# a bit of build reproducibility for not shipping known, already-fixed CVEs.
# Nothing installs packages at runtime, so the base image's pip goes too.
# /data is where SQLite lives; Kubernetes mounts an emptyDir over it.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip \
    && useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin app \
    && install -d -o 10001 -g 10001 /data
COPY --from=build /opt/venv /opt/venv
COPY app/inventory_api /app/inventory_api
WORKDIR /app
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    INVENTORY_HOST=0.0.0.0 \
    INVENTORY_DB_PATH=/data/inventory.db
# Numeric UID so Kubernetes can enforce runAsNonRoot without guessing.
USER 10001:10001
EXPOSE 8000
# No HEALTHCHECK: Kubernetes ignores it and uses the probes from the Helm chart.
ENTRYPOINT ["python", "-m", "inventory_api"]
