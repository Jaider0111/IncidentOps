---
description: "Tareas del Hito 003 — Ciclo de vida, duplicados y auditoría de SLA"
---

# Tasks: Ciclo de vida, duplicados y auditoría de SLA

**Input**: Design documents from `/specs/003-incident-lifecycle-sla/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: obligatorios por la Constitución (principio V).

## Format: `[ID] [P?] [Story] Description`

## Phase 1: Foundational

- [x] T001 `TeamName`, `VALID_STATUSES`, `OPEN_STATUSES` e `Incident.recommended_team` (data-model.md) en `src/domain/models.py`
- [x] T002 `normalize_timestamp` y su uso en `evaluate_sla_status` en `src/domain/sla_calculator.py` (research R3)
- [x] T003 `find_open_duplicates(duplicate_group_key, exclude_incident_id=None)` con criterio `OPEN_STATUSES` en `src/application/ports.py`
- [x] T004 `src/adapters/outbound/sqlite_repository.py`: columna `recommended_team` + migración, índice `idx_incidents_dup_key`, `save_incident`/`get_incident`/`find_open_duplicates` actualizados

## Phase 2: User Story 1 + 2 — Registro y duplicados (P1) 🎯 MVP

- [x] T005 [US1] `IncidentRegistration` (data-model.md) y `IncidentService.create_incident` con reloj e `id_factory` inyectables en `src/application/services.py`
- [x] T006 [US1] `CreateIncidentRequest` e `IncidentCreatedResponse` en `src/adapters/inbound/api/schemas.py`; `POST /api/v1/incidents` (201) en `app.py`
- [x] T007 [US1] `test_bdd_escenario_1_registro_inicial_sin_duplicados` en `tests/test_spec_003_lifecycle_sla.py`
- [x] T008 [US2] `test_bdd_escenario_2_duplicado_abierto_ignora_resueltos`

## Phase 3: User Story 3 + 4 — Auditoría de SLA (P1/P2)

- [x] T009 [US3] `IncidentNotFoundError` e `IncidentService.evaluate_incident_sla` en `src/application/services.py`
- [x] T010 [US3] `SLAEvaluationResponse` y `GET /api/v1/incidents/{incident_id}/sla` (404/422)
- [x] T011 [US3] `test_bdd_escenario_3_auditoria_sla_horario_habil`
- [x] T012 [US4] `test_bdd_escenario_4_sla_inexistente_404_y_anterior_422`

## Phase 4: User Story 5 — Paridad CLI (P2)

- [x] T013 [US5] Comandos `create` y `sla` en `src/adapters/inbound/cli.py`
- [x] T014 [US5] `test_bdd_escenario_5_paridad_cli_create_y_sla` (incluye código `1` para inexistente y título vacío)

## Phase 5: Polish

- [x] T015 [P] Actualizar `AGENTS.md` y `README.md` con los comandos nuevos
- [x] T016 Puertas de calidad: `uv run ruff check src/`, `uv run pytest -v`, CLI `create` y `sla`

## Phase 6: Remediación de `/speckit-analyze` (antes de implementar)

- [x] T017 [P] Pruebas de bordes en `tests/test_spec_003_lifecycle_sla.py`: ID `INC-<HEX8>` y fecha por defecto con reloj inyectado (FR-003), fecha con zona horaria (FR-008), estado inválido web/CLI (FR-002)

## Dependencies

Foundational → US1/US2 → US3/US4 → US5 → Polish.
