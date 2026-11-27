FROM python:3.12.8-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN pip install uv==0.5.11 \
 && uv pip install --system \
      pytest==8.3.4 \
      pytest-asyncio==0.25.0 \
      pytest-cov==6.0.0 \
      ruff==0.8.4 \
      mypy==1.13.0

RUN useradd --create-home --uid 1000 dev
USER dev

WORKDIR /workspace/user-auth-service