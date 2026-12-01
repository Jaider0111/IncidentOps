# Contrato de runtime — `docker-compose.yml`

| Servicio | Imagen | Claves obligatorias |
|----------|--------|---------------------|
| `db` | `postgres:16-alpine` | `POSTGRES_DB/USER/PASSWORD`, volumen `pgdata:/var/lib/postgresql/data`, `healthcheck` con `pg_isready` |
| `api` | build `Dockerfile` (`python:3.12-slim` + `uv`) | `DATABASE_URL=postgresql://…@db:5432/…`, `depends_on.db.condition: service_healthy`, puerto `8000`, `healthcheck` sobre `/health` |
