# ---------- Etapa 1: dependencias ---------- #
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /install

# psycopg2 y otras dependencias nativas necesitan herramientas de compilación.
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --prefix=/install/deps -r requirements.txt


# ---------- Etapa 2: imagen final (ligera) ---------- #
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    BUDGET_PARAMETERS_FILE=/app/config/budget_parameters.yaml

WORKDIR /app

# Copiamos solo las dependencias ya instaladas, no las herramientas de build.
COPY --from=builder /install/deps /usr/local
COPY src/ ./src/
COPY config/ ./config/

# Usuario sin privilegios: buena práctica de seguridad en contenedores.
RUN useradd --create-home --uid 1001 appuser
USER appuser

EXPOSE 8000

# Healthcheck a nivel de contenedor.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0) if urllib.request.urlopen('http://localhost:8000/health').status==200 else sys.exit(1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
