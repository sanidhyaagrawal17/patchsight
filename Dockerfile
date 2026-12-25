FROM node:20-slim AS node_base

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

COPY --from=node_base /usr/local /usr/local

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml LICENSE README.md ./
COPY src ./src
COPY static ./static

RUN pip install --upgrade pip \
    && pip install -e ".[visual]" \
    && playwright install --with-deps chromium \
    && chmod -R a+rX /ms-playwright

RUN useradd --create-home --shell /bin/bash patchsight \
    && chown -R patchsight:patchsight /app

USER patchsight

ENTRYPOINT ["patchsight"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8000"]
