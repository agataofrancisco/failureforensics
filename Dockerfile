# Imagem da API. Verificada com Docker em 2026-11-27.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FF_SEMANTIC_MAP_PATH=/app/config/semantic_map.yaml

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY targets ./targets
COPY config ./config
RUN pip install --no-cache-dir . && mkdir -p /app/data

# Os tokens por omissão são só de desenvolvimento: definir FF_TOKEN_* em runtime.
EXPOSE 8000
CMD ["uvicorn", "failureforensics.api.server:app", "--host", "0.0.0.0", "--port", "8000"]
