---
description: "Tareas del Hito 004 — Persistencia relacional dedicada y runtime en contenedores"
---

# Tasks: Persistencia relacional dedicada y runtime en contenedores

**Input**: Design documents from `/specs/004-postgres-container-runtime/`

**Prerequisites**: ADR-004, Constitución v1.1.0, plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: obligatorios por la Constitución (principio V).

## Format: `[ID] [P?] [Story] Description`

## Phase 1: Setup

- [x] T001 `uv add "psycopg[binary]"` (ADR-004)
- [x] T002 [P] Prohibir `psycopg` en `src/domain/ruff.toml`, `src/application/ruff.toml` y `src/adapters/inbound/ruff.toml`, y `src.adapters.outbound.postgres_repository` en inbound

## Phase 2: Foundational

- [x] T003 `PostgresIncidentRepository` en `src/adapters/outbound/postgres_repository.py` (research R1–R3, data-model.md): `dict_row`, `%s`, `ON CONFLICT DO UPDATE`, índices, `check_health()`
- [x] T004 `create_repository(database_url)` en `src/adapters/outbound/factory.py` (research R4)

## Phase 3: User Story 1 + 2 — Chequeo de salud (P1) 🎯 MVP

- [x] T005 [US1] `HealthReport` (data-model.md) e `IncidentService.check_health()` en `src/application/services.py`
- [x] T006 [US1] `HealthResponse` y `GET /health` (200/503) en `src/adapters/inbound/api/`
- [x] T007 [US1] Comando `health` en `src/adapters/inbound/cli.py`
- [x] T008 [US1] `test_bdd_escenario_1_health_operativo_api_y_cli` en `tests/test_spec_004_runtime_health.py`
- [x] T009 [US2] `test_bdd_escenario_2_health_503_si_la_base_no_responde` (doble de prueba + CLI código `1`)

## Phase 4: User Story 3 — Selección por `DATABASE_URL` (P2)

- [x] T010 [US3] `test_bdd_escenario_3_seleccion_transparente_por_database_url` (ambos cumplen `IncidentRepositoryPort`, esquema no soportado falla)

## Phase 5: User Story 4 — Contenedores (P2)

- [x] T011 [P] [US4] `Dockerfile` (`python:3.12-slim` + `uv`, `--frozen --no-dev`) y `.dockerignore`
- [x] T012 [P] [US4] `docker-compose.yml` con `db` y `api` (contracts/runtime-compose.md)
- [x] T013 [US4] `test_bdd_escenario_4_orquestacion_api_y_db` (estructura de archivos Docker)

## Phase 6: Polish

- [x] T014 [P] Actualizar `AGENTS.md`, `README.md` y docstring de `factory.py`
- [x] T015 Puertas de calidad: `uv run ruff check src/`, `uv run pytest -v`, CLI `health`, `docker compose config` y, si hay daemon, `docker compose up --build`

## Phase 7: Remediación de `/speckit-analyze` (antes de implementar)

- [x] T016 [P] Prueba de RNF-003: `DATABASE_URL` PostgreSQL inalcanzable → `/health` `503` en < 5 s
- [x] T017 [P] Prueba de contrato de `IncidentRepositoryPort` parametrizada por motor (SQLite siempre; PostgreSQL si `TEST_POSTGRES_URL`) cubriendo registro, consulta, duplicados abiertos, resumen y salud (FR-005)

## Dependencies

Setup → Foundational → US1/US2 → US3 → US4 → Polish.
