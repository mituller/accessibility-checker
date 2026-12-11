# Container image for the hosted MCP server (feature 002; research R10, ADR-0004), its page scanner (feature 004;
# ADR-0007) and the scanner page (feature 004; ADR-0006). Built for linux/arm64 (AWS Lambda on Graviton). Runs as
# an ordinary HTTP server; on Lambda, the AWS Lambda Web Adapter extension turns each invocation into an HTTP
# request to port 8080.

# --- Web: build the scanner page into one self-contained HTML file ---
# The output is plain HTML, so this stage runs on the build machine's own platform, without emulation.
FROM --platform=$BUILDPLATFORM node:22-slim@sha256:bb1bfa8eeb0ecbb463fc52f1b689d147b73f53cc57ab6cf0d22eb27504e27070 AS web

WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web ./
RUN npm run build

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

# Chromium's headless shell and the system libraries it needs, installed by the pinned Playwright (feature 004,
# research R1). Readable by every user; the browser writes only to a per-scan profile under /tmp. Playwright's
# bundled Node driver, which runs on every browser launch, needs libatomic1 on arm64. tini reaps the browser's
# exited child processes, which the server would otherwise leave as zombies until the process limit is reached.
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 tini \
    && /app/.venv/bin/playwright install --with-deps --only-shell chromium \
    && rm -rf /var/lib/apt/lists/* \
    && chmod -R a+rX /opt/ms-playwright
COPY --from=web /web/dist/index.html /app/web/index.html

RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app

# Lambda's filesystem is read-only except /tmp, so anything that writes to HOME goes there.
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    A11Y_WEB_DIR=/app/web \
    AWS_LWA_PORT=8080 \
    AWS_LWA_READINESS_CHECK_PROTOCOL=tcp

USER app
EXPOSE 8080
# No -s: Lambda refuses the subreaper call (prctl PR_SET_CHILD_SUBREAPER) and tini then exits, so the server never
# starts. Under Docker tini is PID 1 and reaps; on Lambda its own init is PID 1 and tini just passes signals on.
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["a11y-audit", "--transport", "http", "--host", "0.0.0.0", "--port", "8080"]
