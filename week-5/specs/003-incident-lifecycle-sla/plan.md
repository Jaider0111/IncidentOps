# Implementation Plan: Ciclo de vida, duplicados y auditoría de SLA

**Branch**: `003-incident-lifecycle-sla` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/003-incident-lifecycle-sla/spec.md`

## Summary

Registrar incidentes (`POST /api/v1/incidents`, CLI `create`) clasificándolos con el triaje existente, detectar duplicados abiertos por `duplicate_group_key` y auditar el SLA de un incidente (`GET /api/v1/incidents/{incident_id}/sla`, CLI `sla`). Se extiende `Incident`, se normalizan fechas naive/aware en el dominio, `IncidentService` gana `create_incident` y `evaluate_incident_sla`, y el adaptador SQLite agrega columnas e índice. El puerto ya tenía `save_incident`, `get_incident` y `find_open_duplicates` desde H002 (research R1 de 002); solo cambia el criterio de "abierto".

## Technical Context

**Language/Version**: Python ≥ 3.10 (gestionado con `uv`)

**Primary Dependencies**: FastAPI, Pydantic v2, Typer (sin dependencias nuevas)

**Storage**: SQLite3 estándar vía `DATABASE_URL` (por defecto `sqlite:///:memory:`)

**Testing**: pytest + `TestClient` + `CliRunner`, base SQLite aislada por prueba

**Target Platform**: servicio backend local / CLI multiplataforma

**Project Type**: web-service + CLI sobre un único núcleo

**Performance Goals**: búsqueda de duplicados indexada (`idx_incidents_dup_key`), sin escaneo completo

**Constraints**: dominio sin imports externos ni reloj implícito; generación de identificador y reloj inyectables en el servicio

**Scale/Scope**: 2 endpoints, 2 subcomandos, 2 casos de uso, 1 migración de esquema

## Constitution Check

| Principio | Cumplimiento |
|-----------|--------------|
| I. Núcleo determinista único | ✅ Clasificación con `classify_incident_report` y SLA con `evaluate_sla_status`; la normalización de fechas vive en `sla_calculator.py`. El reloj y el generador de IDs se inyectan en `IncidentService` (el dominio no los usa). |
| II. Hexagonal estricta | ✅ `domain` solo stdlib; `application` usa el puerto; inbound solo `IncidentService` + `factory`. Ruff lo verifica. |
| III. Paridad REST/CLI | ✅ `create`/`POST` y `sla`/`GET` llaman al mismo método; prueba de igualdad de JSON. `IncidentNotFoundError` → `404` / código `1`. |
| IV. Persistencia gobernada por ADR | ✅ Se mantiene SQLite (ADR-001); solo columnas nuevas e índice. |
| V. BDD + pytest | ✅ 5 escenarios → `tests/test_spec_003_lifecycle_sla.py`. |

## Project Structure

### Documentation (this feature)

```text
specs/003-incident-lifecycle-sla/
├── spec.md · plan.md · research.md · data-model.md · quickstart.md · tasks.md
├── contracts/ (incidents-http.md, incidents-cli.md)
└── checklists/requirements.md
```

### Source Code (repository root)

```text
src/
├── domain/
│   ├── models.py            # + Incident.recommended_team, TeamName, OPEN_STATUSES, VALID_STATUSES
│   └── sla_calculator.py    # + normalize_timestamp (naive/aware → hora local de Operaciones)
├── application/
│   ├── ports.py             # find_open_duplicates(key, exclude_incident_id=None), criterio "abierto"
│   └── services.py          # + IncidentNotFoundError, IncidentRegistration, create_incident, evaluate_incident_sla
└── adapters/
    ├── inbound/api/schemas.py   # + CreateIncidentRequest, IncidentCreatedResponse, SLAEvaluationResponse
    ├── inbound/api/app.py       # + POST /api/v1/incidents (201), GET /api/v1/incidents/{incident_id}/sla
    ├── inbound/cli.py           # + create, sla
    └── outbound/sqlite_repository.py  # + recommended_team, idx_incidents_dup_key, migración ALTER TABLE
tests/test_spec_003_lifecycle_sla.py
```

**Structure Decision**: mismas capas de ADR-003; ningún archivo nuevo en `src/`.

## Complexity Tracking

Sin violaciones a la Constitución.
