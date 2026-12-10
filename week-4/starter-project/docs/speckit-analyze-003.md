# `/speckit-analyze` — Hito 003 (Ciclo de vida, duplicados y auditoría de SLA)

Ejecutado en Claude Code el 2026-12-01 sobre `specs/003-incident-lifecycle-sla/` (feature activa en `.specify/feature.json`), **después de `/speckit-tasks` y antes de `/speckit-implement`**, que es el orden de la Constitución. En la práctica guiada (Hito 002) se corrió al revés. No hay `.specify/extensions.yml`, así que no hubo hooks. El comando es de solo lectura; abajo está el reporte y luego la remediación.

## Specification Analysis Report

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| E1 | Coverage | MEDIUM | spec.md FR-003, FR-008; tasks.md T005, T002 | FR-003 (ID `INC-<HEX8>`, fecha y estado por defecto) y FR-008 (fechas con zona) tienen tarea de implementación pero ninguna prueba. | Agregar una tarea de pruebas que inyecte reloj e `id_factory` y envíe fechas con zona. |
| E2 | Coverage | MEDIUM | spec.md FR-002, Edge Cases | El estado no permitido (`422` / código `1`) no tiene prueba. | Cubrirlo en la misma tarea de pruebas de bordes. |
| I1 | Inconsistency | MEDIUM | spec 002 Edge Cases; spec 003 FR-008 | H002 rechaza `reference_time` con zona horaria (`422`) y H003 la normaliza. El mismo parámetro se comporta distinto según el endpoint. | No cambiar el contrato publicado de H002 en este hito; dejar la diferencia explícita en *Assumptions* de 003 y revisarla en un hito futuro. |
| T1 | Terminology | LOW | Constitución §I ("activos = OPEN e IN_PROGRESS"); spec 003 Clarifications | H003 introduce "abierto" (incluye `ESCALATION_REQUIRED`) junto a "activo". Sin glosario, alguien podría reutilizar `ACTIVE_STATUSES` para duplicados. | Definir ambos conjuntos en `data-model.md` (ya está) y llevar "abierto" a la Constitución en la próxima enmienda. |
| U1 | Underspecification | LOW | contracts/incidents-http.md; spec.md Edge Cases | El contrato rechaza un `incident_id` enviado vacío, pero la spec no lo menciona. | Agregar el caso borde a la spec. |

**Coverage Summary Table:**

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-001 registro-persistente | Sí | T004, T005, T006, T007 | |
| FR-002 validaciones | Parcial | T005, T014 | Falta estado inválido (E2). |
| FR-003 valores-por-defecto | Parcial | T005 | Sin prueba (E1). |
| FR-004 duplicado-abierto | Sí | T003, T004, T005, T008 | |
| FR-005 auditoria-sla | Sí | T002, T009, T010, T011 | |
| FR-006 errores-404-422 | Sí | T009, T010, T012, T014 | |
| FR-007 paridad | Sí | T013, T014 | |
| FR-008 normalizacion-fechas | Parcial | T002 | Sin prueba (E1). |
| SC-001 escenarios-automatizados | Sí | T007, T008, T011, T012, T014 | |
| SC-002 paridad-100 | Sí | T014 | |
| SC-003 determinismo | Sí | T011 | Instante fijo en la prueba. |

**Constrained-Field Coverage:**

| Field (`Entity.field`) | Canonical Location | Implementing Task IDs | Coverage / Consistency Notes |
|------------------------|--------------------|-----------------------|------------------------------|
| `Incident.status` | data-model.md (`VALID_STATUSES`) | T001, T005 | Sin prueba del rechazo (E2). |
| `Incident.recommended_team` | data-model.md | T001, T004 | |
| `IncidentRegistration.duplicate_of` | data-model.md (orden y exclusión del propio ID) | T003, T005, T008 | |

**Constitution Alignment Issues:** ninguno. §I se respeta porque el reloj y el generador de IDs se inyectan en la aplicación y el dominio solo recibe fechas explícitas. §II–§V se cumplen según el *Constitution Check* del plan.

**Unmapped Tasks:** ninguna (T015–T016 son de documentación y puertas de calidad).

**Metrics:** 11 requisitos (8 FR + 3 SC); 16 tareas; cobertura 100 % con ≥1 tarea (3 parciales sin prueba); ambigüedades 0; duplicaciones 0; issues críticos 0.

**Next Actions:** no hay CRITICAL ni HIGH, así que se podía implementar. Se resolvieron antes los MEDIUM porque son baratos y evitan descubrir los huecos después del código.

## Remediación aplicada antes de `/speckit-implement`

- **E1/E2**: nueva tarea T017 y pruebas de bordes (ID autogenerado y reloj inyectado, fecha con zona horaria, estado inválido en web y terminal).
- **I1**: *Assumptions* de la spec 003 deja explícito que el resumen de H002 mantiene su contrato.
- **T1**: queda pendiente para la enmienda de la Constitución del Reto 2 (se incluyó allí).
- **U1**: caso borde agregado a la spec.

Al repetir el análisis: 0 CRITICAL, 0 HIGH, 0 MEDIUM, cobertura 100 %.
