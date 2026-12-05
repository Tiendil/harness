FROM ghcr.io/astral-sh/uv:0.13.13-python3.12-trixie-slim

ARG UID=1000
ARG GID=1000

RUN groupadd --gid "$GID" harness \
    && useradd --no-log-init --create-home --uid "$UID" --gid harness --shell /bin/bash harness

USER harness

ENV UV_PROJECT_ENVIRONMENT=/home/harness/.venv \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /repository

COPY --chown=harness:harness pyproject.toml uv.lock ./
RUN uv sync --locked --no-cache

ENV PATH="${UV_PROJECT_ENVIRONMENT}/bin:${PATH}"
