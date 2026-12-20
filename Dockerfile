# syntax=docker/dockerfile:1

# python:3.13-slim, pinned by index digest. Bump tag and digest together.
ARG PYTHON_IMAGE=python:3.13-slim@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534

# ---- build: resolve the locked dependencies and install the app into /app/.venv ----
FROM ${PYTHON_IMAGE} AS build

ARG UV_VERSION=0.14.0
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN pip install --no-cache-dir "uv==${UV_VERSION}"

WORKDIR /src
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

# ---- runtime: no build tools, no secrets, non-root ----
FROM ${PYTHON_IMAGE}

RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid 10001 --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin app

COPY --from=build /app/.venv /app/.venv

# Bytecode is compiled at build time, so the root filesystem can be read-only.
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["player-three"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8080"]
