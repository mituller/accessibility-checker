# Container image for the hosted MCP server (feature 002; research R10, ADR-0004).
# Built for linux/arm64 (AWS Lambda on Graviton). Runs as an ordinary HTTP server; on Lambda, the AWS Lambda Web
# Adapter extension turns each invocation into an HTTP request to port 8080.

# --- Build: install the locked runtime dependencies and the package (no dev or infra groups) ---
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS build

COPY --from=ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

WORKDIR /src
# Dependencies first, so code changes don't invalidate this layer.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-default-groups --no-install-project --no-editable
COPY src ./src
RUN uv sync --locked --no-default-groups --no-editable

# --- Runtime ---
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:1.1.0@sha256:17cfd08eff1dfea3f6a9a1e9c65fdac80aa4919b6085e746615530f43f57d2f1 /lambda-adapter /opt/extensions/lambda-adapter
COPY --from=build /app/.venv /app/.venv

RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app

# Lambda's filesystem is read-only except /tmp, so anything that writes to HOME goes there.
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    AWS_LWA_PORT=8080 \
    AWS_LWA_READINESS_CHECK_PROTOCOL=tcp

USER app
EXPOSE 8080
# ROLLBACK DRILL (quickstart scenario 12): the server listens on 8081 but the adapter waits on 8080, so this
# version never becomes ready and the deploy check must fail and roll back. Revert this commit afterwards.
CMD ["a11y-audit", "--transport", "http", "--host", "0.0.0.0", "--port", "8081"]
