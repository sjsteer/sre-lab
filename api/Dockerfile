# Based on uv's multistage example:
# https://github.com/astral-sh/uv-docker-example/blob/main/multistage.Dockerfile
#
# Both stages are pinned by tag and digest, and must ship the same Python at the same
# path (/usr/local/bin/python): the venv built in the builder links to that interpreter.

# --- Build: resolve dependencies into /app/.venv ---------------------------------------
FROM ghcr.io/astral-sh/uv:0.14.0-python3.15-trixie-slim@sha256:864fec3566dc96fed76c6cc5aeb3b7d4f508f857b9ab976f418afcc502baafcf AS builder

# Precompile dependencies' bytecode so nothing needs writing at runtime (read-only FS).
# Copy rather than hardlink from the cache mount; skip dev dependencies; never download
# a Python, use the image's.
ENV UV_COMPILE_BYTECODE=1 \
  UV_LINK_MODE=copy \
  UV_NO_DEV=1 \
  UV_PYTHON_DOWNLOADS=0

WORKDIR /app

# Dependencies first, code second: editing code doesn't reinstall packages.
RUN --mount=type=cache,target=/root/.cache/uv \
  --mount=type=bind,source=uv.lock,target=uv.lock \
  --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
  uv sync --locked --no-install-project

COPY . /app

# A no-op while the project is virtual (no build system); installs it if that changes.
RUN --mount=type=cache,target=/root/.cache/uv \
  uv sync --locked

# --- Runtime: only Python, the venv and the code -----------------------------------------
FROM python:3.15.3-slim-trixie@sha256:614f36057c9e5cc2d5e0f537d9e6986170e27bc010d05aefe969ab3e11da9f5f

# Numeric, high UID/GID: Kubernetes runAsNonRoot can only verify a numeric user, and low
# IDs can collide with host groups. No home directory: a service user doesn't need one.
RUN groupadd --system --gid 10001 app \
  && useradd --system --gid 10001 --uid 10001 --no-create-home app

# Unbuffered logs so a crash doesn't swallow them; don't try to write .pyc files for our
# own code on a read-only filesystem.
ENV PYTHONUNBUFFERED=1 \
  PYTHONDONTWRITEBYTECODE=1 \
  PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Owned by root: the runtime user can read the code but not change it.
COPY --from=builder /app /app

USER 10001

EXPOSE 8000

# Exec form: uvicorn is PID 1 and receives SIGTERM directly.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
