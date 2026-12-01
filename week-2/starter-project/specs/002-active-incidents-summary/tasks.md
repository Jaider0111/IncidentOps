---
description: "Tareas del Hito 002 — Resumen de incidentes activos"
---

# Tasks: Resumen de incidentes activos

**Input**: Design documents from `/specs/002-active-incidents-summary/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: obligatorios por la Constitución (principio V).

## Format: `[ID] [P?] [Story] Description`

## Phase 1: Setup

- [x] T001 Agregar Ruff como dependencia de desarrollo (`uv add --dev ruff`)
- [x] T002 Configurar `[tool.ruff]` y `[tool.ruff.lint] select = ["E4","E7","E9","F","TID"]` en `pyproject.toml`
- [x] T003 [P] Crear `src/domain/ruff.toml` (extend + TID251 + TID252)
- [x] T004 [P] Crear `src/application/ruff.toml` (extend + TID251 + TID252)
- [x] T005 [P] Crear `src/adapters/inbound/ruff.toml` (extend + TID251 + TID252)

## Phase 2: Foundational

- [x] T006 Definir `IncidentRepositoryPort` en `src/application/ports.py`
- [x] T007 Agregar `Incident.duplicate_group_key` (nullable, data-model.md) y `ACTIVE_STATUSES` según `Incident.status` (data-model.md) en `src/domain/models.py`
- [x] T008 Extraer `SQLiteIncidentRepository` a `src/adapters/outbound/sqlite_repository.py` (INNER JOIN `sla_policies`, índice compuesto, benchmark heredado) y eliminar `src/incident_repository.py`
- [x] T009 Crear `src/adapters/outbound/factory.py` (`DATABASE_URL`, defecto `sqlite:///:memory:`)
- [x] T010 Fixtures de repositorio aislado en `tests/conftest.py`

## Phase 3: User Story 1 — Resumen global (P1) 🎯 MVP

- [x] T011 [US1] `ActiveIncidentDetail`, `ActiveIncidentsSummary` (campos `ActiveIncidentsSummary.total_active`, `ActiveIncidentsSummary.breached_count`, `ActiveIncidentsSummary.incidents` con su orden, data-model.md) e `IncidentService.get_active_incidents_summary` en `src/application/services.py`; `Incident.severity` se valida contra `sla_policies` (data-model.md)
- [x] T012 [US1] `ActiveIncidentItem` (campos de `ActiveIncidentDetail`, data-model.md) y `ActiveIncidentsSummaryResponse` (campos de `ActiveIncidentsSummary`, data-model.md) en `src/adapters/inbound/api/schemas.py`
- [x] T013 [US1] `GET /api/v1/incidents/summary` en `src/adapters/inbound/api/app.py`
- [x] T014 [US1] `test_bdd_escenario_1_resumen_global_excluye_resueltos` en `tests/test_spec_002_summary.py`

## Phase 4: User Story 2 — Filtro por componente (P2)

- [x] T015 [US2] Filtro `component` validado en servicio y endpoint
- [x] T016 [US2] `test_bdd_escenario_2_resumen_filtrado_por_componente`

## Phase 5: User Story 3 — Sin incidentes activos (P2)

- [x] T017 [US3] `test_bdd_escenario_3_sin_incidentes_activos_devuelve_resumen_vacio`

## Phase 6: User Story 4 — Paridad CLI (P3)

- [x] T018 [US4] Comando `summary [--component] [--reference-time]` en `src/adapters/inbound/cli.py`
- [x] T019 [US4] `test_bdd_escenario_4_paridad_cli_summary` y prueba de `--reference-time` inválido

## Phase 7: Polish

- [x] T020 [P] Prueba de cumplimiento de `IncidentRepositoryPort` sobre `SQLiteIncidentRepository`
- [x] T021 [P] Actualizar `AGENTS.md` y `README.md` con la estructura y comandos nuevos
- [x] T022 Puertas de calidad: `uv run ruff check src/`, `uv run pytest -v`, CLI `triage` y `summary`

## Phase 8: Remediación de `/speckit-analyze`

- [x] T023 [P] Prueba de rendimiento SC-003 (< 50 ms promedio, 10.000 incidentes) en `tests/test_spec_002_summary.py`
- [x] T024 [P] Pruebas de casos borde: `reference_time` con zona horaria y anterior a la creación (web `422`), componente vacío en CLI (código `1`)

## Dependencies

Setup → Foundational → US1 → (US2, US3, US4 en paralelo) → Polish.
