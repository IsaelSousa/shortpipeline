FROM ghcr.io/astral-sh/uv:0.9.18 AS uv
FROM node:22-bookworm-slim

COPY --from=uv /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_PYTHON_INSTALL_DIR=/opt/python \
    PLAYWRIGHT_BROWSERS_PATH=/opt/playwright \
    PATH=/app/.venv/bin:$PATH \
    SHORTPIPELINE_HOST=0.0.0.0 SHORTPIPELINE_DATA=/data

RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates ffmpeg git \
    && rm -rf /var/lib/apt/lists/* \
    && npm install -g @openai/codex@0.167.2 @anthropic-ai/claude-code@2.1.322

WORKDIR /app
COPY motion-canvas/package*.json motion-canvas/
RUN cd motion-canvas && npm ci && npx playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock LICENSE ./
RUN uv sync --locked --no-dev --no-install-project --python 3.12
COPY . .
RUN uv sync --locked --no-dev && npm --prefix motion-canvas run build \
    && install -d -o node -g node /data

USER node
EXPOSE 8765
CMD ["shortpipeline"]
