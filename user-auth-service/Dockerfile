# syntax=docker/dockerfile:1.7
# Build context = repo root:  docker build -f user-auth-service/Dockerfile --target <target> .
# Targets: dev-tools (tests, ruff, mypy, alembic) and runtime (production-style service image).
ARG PYTHON_IMAGE=python:3.12.8-slim-bookworm

# base (uv available)
FROM ${PYTHON_IMAGE} AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy
RUN pip install uv==0.5.11
WORKDIR /workspace/user-auth-service
COPY user-auth-service/pyproject.toml user-auth-service/uv.lock ./

# deps (runtime only)
FROM base AS deps-runtime
RUN uv sync --frozen --no-install-project --no-dev

# deps (runtime + dev group)
FROM base AS deps-dev
RUN uv sync --frozen --no-install-project

# dev-tools
FROM base AS dev-tools
ENV PATH="/opt/venv/bin:${PATH}"
COPY --from=deps-dev /opt/venv /opt/venv
RUN useradd --create-home --uid 1000 dev
USER dev
WORKDIR /workspace/user-auth-service

# runtime (non-root, no uv, no dev tools)
FROM ${PYTHON_IMAGE} AS runtime
ARG APP_MODULE
RUN test -n "${APP_MODULE}" || (echo "build-arg APP_MODULE is required, e.g. package.module:app" && exit 1)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:${PATH}" \
    APP_MODULE=${APP_MODULE} \
    POLICY_FILE=/app/policy/role-permissions.yaml
COPY --from=deps-runtime /opt/venv /opt/venv
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --chown=app:app user-auth-service/src ./src
COPY --chown=app:app user-auth-service/migrations ./migrations
COPY --chown=app:app user-auth-service/alembic.ini ./alembic.ini
COPY --chown=app:app shared/policy ./policy
USER app
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn ${APP_MODULE} --host 0.0.0.0 --port 8000"]