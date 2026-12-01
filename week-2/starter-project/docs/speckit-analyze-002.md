# `/speckit-analyze` — Hito 002 (Resumen de incidentes activos)

Ejecutado en Claude Code el 2026-12-01 sobre `specs/002-active-incidents-summary/` (feature activa en `.specify/feature.json`). No hay `.specify/extensions.yml`, así que no se ejecutaron hooks. El comando es de solo lectura. Abajo está el reporte tal como salió y, después, la remediación aplicada.

## Specification Analysis Report

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| E1 | Coverage | HIGH | tasks.md:L26, L33-34; data-model.md | Ninguna tarea cita `data-model.md` con `Entity.field`. Esto afecta a los campos restringidos `Incident.severity` (P0–P3), `Incident.duplicate_group_key` (nullable) y `ActiveIncidentsSummary.incidents` (orden fijo). | Citar `data-model.md` + `Entity.field` en T007, T011 y T012, y declarar las restricciones en data-model.md. |
| B1 | Ambiguity | MEDIUM | spec.md:L96 (SC-003) | "responde en milisegundos" no tiene umbral medible. | Fijar un umbral, por ejemplo < 50 ms de promedio por consulta filtrada sobre 10.000 incidentes. |
| E2 | Coverage | MEDIUM | spec.md:L96; tasks.md | SC-003 exige trabajo verificable (rendimiento), pero ninguna tarea lo mide. T008 solo conserva el benchmark. | Agregar una tarea y una prueba de rendimiento con el umbral de SC-003. |
| E3 | Coverage | MEDIUM | spec.md:L69-70 (Edge Cases) | Varios casos borde no tienen prueba: `reference_time` con zona horaria, `reference_time` anterior a la creación y componente vacío en la terminal. | Agregar una tarea y pruebas para cada uno. |
| C1 | Underspecification | LOW | spec.md:L51 (User Story 3) | A US3 le faltan *Why this priority* e *Independent Test*, que la plantilla marca como obligatorios. | Completar ambos campos. |
| F1 | Inconsistency | LOW | tasks.md (todas en `[x]`) | Las tareas ya estaban implementadas antes del análisis, al revés del flujo de la Constitución (analyze → implement). | Dejarlo registrado en la bitácora. No bloquea. |

**Coverage Summary Table:**

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-001 solo-activos | Sí | T008, T011, T014 | |
| FR-002 totales-y-detalle | Sí | T011, T012, T013, T014 | |
| FR-003 reglas-sla | Sí | T011, T014 | Usa el dominio existente. |
| FR-004 filtro-componente | Sí | T015, T016 | |
| FR-005 instante-referencia | Sí | T011, T013, T018 | Faltan los bordes (E3). |
| FR-006 paridad-web-terminal | Sí | T018, T019 | |
| FR-007 vacio-exitoso | Sí | T017 | |
| SC-001 escenarios-automatizados | Sí | T014, T016, T017, T019 | |
| SC-002 paridad-100 | Sí | T019 | |
| SC-003 rendimiento | Parcial | T008 | Sin umbral ni prueba (B1, E2). |

**Constrained-Field Coverage:**

| Field (`Entity.field`) | Canonical Location | Implementing Task IDs | Coverage / Consistency Notes |
|------------------------|--------------------|-----------------------|------------------------------|
| `Incident.severity` | data-model.md:L4 | — | Sin cita (E1). |
| `Incident.duplicate_group_key` | data-model.md:L4 | T007 (sin cita) | Sin cita (E1). |
| `ActiveIncidentsSummary.incidents` | data-model.md:L15 | T011 (sin cita) | Sin cita (E1). |

**Constitution Alignment Issues:** ninguno. Se cumplen I–V: el SLA solo se calcula en el dominio, Ruff verifica las fronteras, la paridad tiene prueba, se mantiene SQLite según ADR-001 y cada escenario tiene su prueba BDD.

**Unmapped Tasks:** ninguna. T001–T005 y T020–T022 son de setup y calidad exigidos por la Constitución.

**Metrics:** 10 requisitos (7 FR + 3 SC); 22 tareas; cobertura 100 % (≥1 tarea por requisito, SC-003 parcial); ambigüedades 1; duplicaciones 0; issues críticos 0.

**Next Actions:** no hay CRITICAL, así que se podía continuar. Antes de cerrar el hito convenía resolver E1 (HIGH) y los MEDIUM editando `data-model.md`, `spec.md` y `tasks.md` a mano y agregando las pruebas que faltaban.

## Remediación aplicada (aprobada para la práctica)

- **E1**: `data-model.md` ahora declara las restricciones, y T007, T011 y T012 citan `data-model.md` con `Entity.field`.
- **B1/E2**: SC-003 quedó en "< 50 ms de promedio por consulta filtrada sobre 10.000 incidentes". Se agregaron la tarea T023 y la prueba `test_rendimiento_consulta_filtrada_sobre_10000_incidentes`.
- **E3**: se agregaron la tarea T024 y pruebas para `reference_time` con zona horaria, `reference_time` anterior a la creación y componente vacío en la CLI.
- **C1**: se completó US3.
- **F1**: queda registrado en `docs/practica-semana2.md`.

Al repetir el análisis después de la remediación: 0 CRITICAL, 0 HIGH, 0 MEDIUM, cobertura 100 %.
