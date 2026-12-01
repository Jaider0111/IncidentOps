# Implementation Plan: Resumen de incidentes activos

**Branch**: `002-active-incidents-summary` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/002-active-incidents-summary/spec.md`

## Summary

Exponer por REST (`GET /api/v1/incidents/summary`) y CLI (`summary`) un resumen de incidentes activos. Se introduce el puerto `IncidentRepositoryPort`, se extrae la persistencia SQLite optimizada de la Semana 1 a un adaptador secundario seleccionado por `DATABASE_URL`, y `IncidentService.get_active_incidents_summary` calcula el SLA con el dominio existente. Ruff pasa a verificar las fronteras hexagonales.

## Technical Context

**Language/Version**: Python ≥ 3.10 (gestionado con `uv`)

**Primary Dependencies**: FastAPI, Pydantic v2, Typer (ya instaladas en H001); Ruff (dev, nueva)

**Storage**: SQLite3 estándar vía `DATABASE_URL` (por defecto `sqlite:///:memory:`)

**Testing**: pytest + `fastapi.testclient.TestClient` + `typer.testing.CliRunner`

**Target Platform**: servicio backend local / CLI multiplataforma

**Project Type**: web-service + CLI sobre un único núcleo

**Performance Goals**: consulta filtrada en milisegundos sobre 10.000 filas (benchmark ADR-001)

**Constraints**: dominio sin imports externos; sin ORMs; sin N+1

**Scale/Scope**: 1 endpoint, 1 subcomando, 1 puerto, 1 adaptador secundario

## Constitution Check

| Principio | Cumplimiento |
|-----------|--------------|
| I. Núcleo determinista único | ✅ El SLA se calcula solo con `src/domain/sla_calculator.py`; `reference_time` es explícito. |
| II. Hexagonal estricta | ✅ Puerto en `application/ports.py`; SQLite solo en `adapters/outbound/`; inbound usa `factory`. Ruff lo verifica. |
| III. Paridad REST/CLI | ✅ Ambos llaman a `IncidentService.get_active_incidents_summary`; prueba de igualdad de JSON. |
| IV. Persistencia gobernada por ADR | ✅ Se mantiene SQLite (ADR-001); otros esquemas de `DATABASE_URL` se rechazan. |
| V. BDD + pytest | ✅ 4 escenarios → `tests/test_spec_002_summary.py`. |

## Project Structure

### Documentation (this feature)

```text
specs/002-active-incidents-summary/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── summary-http.md
│   └── summary-cli.md
├── checklists/requirements.md
└── tasks.md
```

### Source Code (repository root)

```text
pyproject.toml                       # [tool.ruff.lint] select = ["E4","E7","E9","F","TID"]
src/
├── domain/                          # sin cambios funcionales; ruff.toml (TID251/TID252)
├── application/
│   ├── ports.py                     # NUEVO: IncidentRepositoryPort (Protocol)
│   ├── services.py                  # + get_active_incidents_summary, ActiveIncidentsSummary
│   └── ruff.toml                    # NUEVO
└── adapters/
    ├── inbound/
    │   ├── api/schemas.py           # + ActiveIncidentItem, ActiveIncidentsSummaryResponse
    │   ├── api/app.py               # + GET /api/v1/incidents/summary
    │   ├── cli.py                   # + comando summary
    │   └── ruff.toml                # NUEVO
    └── outbound/
        ├── sqlite_repository.py     # NUEVO (extraído de src/incident_repository.py)
        └── factory.py               # NUEVO: DATABASE_URL → repositorio
tests/
├── conftest.py                      # + fixtures de repositorio aislado
└── test_spec_002_summary.py         # NUEVO
```

**Structure Decision**: proyecto único con capas hexagonales según ADR-003; `src/incident_repository.py` desaparece y su benchmark pasa a `python -m src.adapters.outbound.sqlite_repository`.

## Complexity Tracking

Sin violaciones a la Constitución.
