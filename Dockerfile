FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    curl \
    ca-certificates \
    gnupg \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml LICENSE ./
COPY src ./src
COPY static ./static

RUN pip install --upgrade pip \
    && pip install -e ".[visual]" \
    && playwright install --with-deps chromium

RUN useradd --create-home --shell /bin/bash patchsight \
    && chown -R patchsight:patchsight /app

USER patchsight

ENTRYPOINT ["patchsight"]
