# syntax=docker/dockerfile:1
# One code base, two images:
#   docker build -f deploy/docker/backend.Dockerfile --target api    -t cloudrca-api .
#   docker build -f deploy/docker/backend.Dockerfile --target worker -t cloudrca-worker .
# Build context is the repository root; .dockerignore lets in only backend/, shared/, eval/, scripts/demo_request.py,
# requirements.txt and deploy/docker/ files (never .env, .local or datasets).
# Experiment data (frozen case snapshots and results.json, never labels) comes from a separate named
# build context that build-push.ps1 stages: --build-context experiment-data=<folder>. Without it the
# stage below is empty and the UI simply lists no experiment cases.

ARG PYTHON_IMAGE=python:3.12-slim-bookworm

FROM scratch AS experiment-data

FROM ${PYTHON_IMAGE} AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    LANGSMITH_TRACING=false \
    LANGCHAIN_TRACING_V2=false \
    PYTHONPATH=/app
# kubectl: the worker reads Kubernetes events with it (shared/capture.py) and the API's
# source probe runs "kubectl auth can-i list events". Each pod uses only its own
# ServiceAccount token, through the kubeconfig the Helm chart mounts.
ARG KUBECTL_VERSION=v1.36.7
ADD https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl /usr/local/bin/kubectl
ADD https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl.sha256 /tmp/kubectl.sha256
RUN echo "$(cat /tmp/kubectl.sha256)  /usr/local/bin/kubectl" | sha256sum --check \
 && chmod 0755 /usr/local/bin/kubectl && rm /tmp/kubectl.sha256
WORKDIR /app
COPY requirements.txt deploy/docker/constraints.txt ./
RUN pip install -r requirements.txt -c constraints.txt
COPY backend ./backend
COPY shared ./shared
COPY eval ./eval
COPY scripts/__init__.py scripts/demo_request.py ./scripts/
COPY deploy/docker/k8s_bootstrap.py ./deploy/k8s_bootstrap.py
# datasets/snapshots/<case>/{request.json,manifest.json} and datasets/results/results.json, owned by root
# (read-only for the app user); backend/cases.py and /api/experiments/results read them at these default paths.
COPY --from=experiment-data / ./datasets/
RUN groupadd --system --gid 10001 cloudrca \
 && useradd --system --uid 10001 --gid cloudrca --home-dir /app --shell /usr/sbin/nologin cloudrca \
 && python -m compileall -q backend shared eval scripts
USER 10001:10001

FROM base AS api
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "backend.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]

FROM base AS worker
CMD ["python", "-m", "backend.worker"]
