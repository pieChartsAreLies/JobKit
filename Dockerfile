# Stage 1: Build
FROM python:3.11-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml .
COPY src/ src/
COPY templates/ templates/
COPY obsidian-vault/ obsidian-vault/
RUN pip install --no-cache-dir . && pip install --no-cache-dir ".[dev]"

# Stage 2: Runtime
FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpango-1.0-0 libpangocairo-1.0-0 libgdk-pixbuf-2.0-0 \
    libffi8 libcairo2 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --shell /bin/bash jobkit
WORKDIR /app

COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY . .

RUN mkdir -p /data && chown jobkit:jobkit /data
USER jobkit

VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "from src.config import Config; print('ok')"

ENTRYPOINT ["python", "-m", "src.cli.commands"]
CMD ["--help"]
