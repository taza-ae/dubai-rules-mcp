FROM python:3.12-slim

LABEL org.opencontainers.image.title="Dubai Rules MCP Server" \
      org.opencontainers.image.description="Model Context Protocol server for Dubai and UAE property rules, fees, running costs, and offline Makani coordinates from cited official tables." \
      org.opencontainers.image.url="https://taza.ae/open-data/" \
      org.opencontainers.image.source="https://github.com/taza-ae/dubai-rules-mcp" \
      org.opencontainers.image.vendor="Taza" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY pyproject.toml README.md LICENSE NOTICE ./
COPY src ./src

RUN pip install --no-cache-dir .

USER nobody
ENTRYPOINT ["dubai-rules-mcp"]
