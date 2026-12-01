# Imagen única del backend (ADR-001, ADR-003): la usan portal-api, portal-tareas y el job de migraciones.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Librerías de sistema que WeasyPrint necesita para generar las libretas PDF.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Primero solo las dependencias, para reutilizar la capa mientras no cambie pyproject.toml.
COPY pyproject.toml ./
RUN mkdir app && touch app/__init__.py && pip install . && rm -rf app build *.egg-info

COPY alembic.ini ./
COPY migrations ./migrations
COPY scripts ./scripts
COPY app ./app
RUN pip install --no-deps .

RUN useradd --system --uid 10001 portal
USER portal
# El usuario no tiene home; Fontconfig (WeasyPrint) guarda su caché en /tmp, que Cloud Run permite escribir.
ENV XDG_CACHE_HOME=/tmp/cache

# Cloud Run inyecta PORT; los jobs reemplazan este comando (por ejemplo, alembic upgrade head).
# Sin --proxy-headers: la IP real la calcula la app con PROXIES_CONFIABLES (ADR-005).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
