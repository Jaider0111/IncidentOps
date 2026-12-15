# `/speckit-analyze` — Hito 004 (Persistencia relacional dedicada y runtime en contenedores)

Ejecutado en Claude Code el 2026-12-01 sobre `specs/004-postgres-container-runtime/`, después de `/speckit-tasks` y antes de `/speckit-implement`. Se revisó contra la Constitución **v1.1.0** (ya enmendada con ADR-004). Sin `.specify/extensions.yml`, sin hooks. Solo lectura; abajo el reporte y la remediación.

## Specification Analysis Report

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| E1 | Coverage | MEDIUM | spec.md RNF-003; tasks.md | El límite de ~3 s del chequeo con la base caída no tiene prueba. Un `connect_timeout` mal puesto pasaría desapercibido hasta producción. | Prueba con una URL PostgreSQL inalcanzable real: `503` y tiempo acotado. |
| E2 | Coverage | MEDIUM | spec.md FR-005; tasks.md T010 | "Mismas operaciones en ambos motores" solo se verifica con `isinstance` (forma), no con comportamiento. Los dialectos (`?`/`%s`, `ON CONFLICT`) pueden divergir. | Prueba de contrato del puerto parametrizada por motor; la variante PostgreSQL corre solo si existe `TEST_POSTGRES_URL` (RNF-002 prohíbe exigir Docker). |
| E3 | Coverage | LOW | spec.md Edge Cases (caída a mitad y recuperación) | La recuperación de `503` a `200` sin reiniciar no tiene prueba automatizada. | Verificarla a mano con `docker compose stop db` / `start db` y dejar la evidencia en la bitácora. |
| C1 | Constitution | LOW | spec.md US4; Constitución §V | La spec nombra imágenes (`postgres:16-alpine`, `python:3.12-slim`), que son detalle técnico. | Aceptado: el hito las fija como contrato operativo; se dejan solo en US4 y RNF-001. |
| M1 | Measurability | LOW | spec.md SC-002 | "< 10 s" no tiene tarea explícita. | Se mide con la salida de `uv run pytest -v` en T015. |

**Coverage Summary Table:**

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-001 health-web-y-terminal | Sí | T005, T006, T007, T008 | |
| FR-002 consulta-real | Sí | T003, T008 | |
| FR-003 codigos-y-cuerpo | Sí | T006, T007, T008, T009 | |
| FR-004 seleccion-database-url | Sí | T004, T010 | |
| FR-005 mismas-operaciones | Parcial | T003, T010 | Solo forma (E2). |
| FR-006 imagen-y-orquestacion | Sí | T011, T012, T013 | |
| RNF-001 reproducibilidad | Sí | T011, T013 | |
| RNF-002 pruebas-sin-infra | Sí | T008–T013 | |
| RNF-003 tiempo-acotado | No | — | E1. |
| RNF-004 durabilidad | Sí | T012, T013 | Volumen `pgdata`. |
| RNF-005 config-externa | Sí | T004, T012 | |
| RNF-006 imagen-limpia | Sí | T011, T013 | |
| SC-001..003 | Sí | T008–T015 | SC-002 vía T015 (M1). |

**Constitution Alignment Issues:** ninguno bloqueante. §IV ya admite PostgreSQL sin ORM (v1.1.0); si este análisis se hubiera corrido con la Constitución v1.0.1, `psycopg` habría sido un hallazgo **CRITICAL** ("cambio de motor sin ADR"). Por eso el orden ADR → Constitución → Hito.

**Unmapped Tasks:** ninguna.

**Metrics:** 15 requisitos (6 FR + 6 RNF + 3 SC); 15 tareas; cobertura 93 % (14/15 con ≥1 tarea); ambigüedades 0; duplicaciones 0; issues críticos 0.

**Next Actions:** sin CRITICAL ni HIGH; se resuelven E1 y E2 antes de implementar.

## Remediación aplicada antes de `/speckit-implement`

- **E1**: tarea T016 y prueba con una URL PostgreSQL inalcanzable (`503` en menos de 5 s).
- **E2**: tarea T017 y prueba de contrato del puerto parametrizada por motor (SQLite siempre; PostgreSQL con `TEST_POSTGRES_URL`).
- **E3**: verificación manual con Compose registrada en `SDD_LOG.md`.
- **C1, M1**: aceptados.

Al repetir el análisis: 0 CRITICAL, 0 HIGH, 0 MEDIUM, cobertura 100 %.
