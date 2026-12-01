# Implementation Plan: Persistencia relacional dedicada y runtime en contenedores

**Branch**: `004-postgres-container-runtime` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/004-postgres-container-runtime/spec.md` · Decisión: ADR-004 · Constitución v1.1.0

## Summary

Agregar un adaptador secundario `PostgresIncidentRepository` (psycopg, sin ORM) que cumple `IncidentRepositoryPort`, elegirlo en `factory.create_repository(database_url)` por `DATABASE_URL`, exponer el chequeo de salud por REST (`GET /health`, 200/503) y CLI (`health`) a través de `IncidentService.check_health()`, y empaquetar el servicio con `Dockerfile`, `.dockerignore` y `docker-compose.yml` (`api` + `db`).

## Technical Context

**Language/Version**: Python ≥ 3.10 (imagen: 3.12-slim), gestionado con `uv`

**Primary Dependencies**: `psycopg[binary]` (nueva, aprobada en ADR-004); FastAPI, Pydantic v2, Typer

**Storage**: SQLite3 (desarrollo/pruebas) y PostgreSQL 16 (contenedores), ambos sin ORM, fechas TEXT ISO 8601

**Testing**: pytest + `TestClient` + `CliRunner` sobre SQLite y dobles de prueba; prueba de contrato contra PostgreSQL real solo si `TEST_POSTGRES_URL` está definida

**Target Platform**: contenedores Linux (Docker Compose) y desarrollo local multiplataforma

**Project Type**: web-service + CLI

**Performance Goals**: `/health` responde en < 3 s aun con la base caída (`connect_timeout=3`)

**Constraints**: conexión perezosa y reconexión automática; sin credenciales en el código

**Scale/Scope**: 1 adaptador secundario, 1 caso de uso, 1 endpoint, 1 subcomando, 3 archivos de runtime

## Constitution Check

| Principio | Cumplimiento |
|-----------|--------------|
| I. Núcleo determinista único | ✅ El dominio no cambia. |
| II. Hexagonal estricta | ✅ `psycopg` solo en `adapters/outbound/`; se prohíbe en `domain`, `application` e `inbound` vía `ruff.toml` (TID251), igual que `postgres_repository` en inbound. |
| III. Paridad REST/CLI | ✅ Ambos llaman a `IncidentService.check_health()` y devuelven el mismo JSON. |
| IV. Persistencia gobernada por ADR | ✅ ADR-004 aprobado y Constitución v1.1.0 antes de este plan; SQL a mano, parametrizado (`%s`), `ON CONFLICT DO UPDATE`, mismos índices. |
| V. BDD + pytest | ✅ 4 escenarios → `tests/test_spec_004_runtime_health.py`, sin Docker. |

## Project Structure

### Documentation (this feature)

```text
specs/004-postgres-container-runtime/
├── spec.md · plan.md · research.md · data-model.md · quickstart.md · tasks.md
├── contracts/ (health-http.md, health-cli.md, runtime-compose.md)
└── checklists/requirements.md
```

### Source Code (repository root)

```text
pyproject.toml / uv.lock               # + psycopg[binary]
Dockerfile · .dockerignore · docker-compose.yml
src/
├── domain/ruff.toml · application/ruff.toml · adapters/inbound/ruff.toml   # + prohibición de psycopg
├── application/services.py           # + HealthReport, IncidentService.check_health()
└── adapters/
    ├── inbound/api/schemas.py        # + HealthResponse
    ├── inbound/api/app.py            # + GET /health (200/503)
    ├── inbound/cli.py                # + health
    └── outbound/
        ├── postgres_repository.py    # NUEVO: PostgresIncidentRepository
        └── factory.py                # + create_repository(database_url), esquemas postgresql/postgres
tests/test_spec_004_runtime_health.py
```

**Structure Decision**: el adaptador PostgreSQL es un hermano de `sqlite_repository.py`; ningún cambio en `src/domain/`.

## Complexity Tracking

Sin violaciones a la Constitución.
