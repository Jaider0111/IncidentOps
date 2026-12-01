# Quickstart: Persistencia relacional dedicada y runtime en contenedores

```bash
uv sync
uv run ruff check src/
uv run pytest -v
uv run python -m src.adapters.inbound.cli health          # SQLite en memoria → status ok

docker compose config -q && echo "Compose OK"
docker compose up --build -d
curl http://localhost:8000/health                         # {"status":"ok","database":"connected"}
docker compose down                                       # agrega -v para borrar el volumen

# Prueba de contrato contra PostgreSQL real (opcional)
# PowerShell: $env:TEST_POSTGRES_URL = "postgresql://incidentops:incidentops@localhost:5432/incidentops"
TEST_POSTGRES_URL=postgresql://incidentops:incidentops@localhost:5432/incidentops uv run pytest -v -k postgres
```

Para exponer la base al host durante la prueba de contrato, publica el puerto `5432` del servicio `db` (por ejemplo con `docker compose run --service-ports db` o un `docker-compose.override.yml`).
