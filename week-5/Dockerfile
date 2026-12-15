# Imagen del servicio IncidentOps (ADR-004): Python 3.12 slim + uv, dependencias desde uv.lock.
FROM python:3.12-slim

# uv fijado por versión desde PyPI (solo necesita acceso a PyPI para construir).
RUN pip install --no-cache-dir uv==0.11.32

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

WORKDIR /app

# 1) Dependencias (capa cacheable mientras no cambien pyproject.toml / uv.lock)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 2) Código de la aplicación
COPY src ./src
COPY data ./data

# Semana 5 (V4): el proceso nunca corre como root dentro del contenedor.
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000

CMD ["uvicorn", "src.adapters.inbound.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
