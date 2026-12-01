# Data Model: Ciclo de vida, duplicados y auditoría de SLA

## Incident (dominio, extendido)

| Campo | Tipo | Restricciones |
|-------|------|---------------|
| `incident_id` | str | Obligatorio, único; si falta se genera `INC-<HEX8>` (8 hex en mayúsculas) |
| `title` | str | Obligatorio, no vacío tras `strip()` |
| `component` | str | Kebab-case, lo asigna el triaje |
| `severity` | enum | `P0`–`P3`, lo asigna el triaje |
| `status` | enum | `VALID_STATUSES` = `OPEN`, `IN_PROGRESS`, `ESCALATION_REQUIRED`, `RESOLVED`; por defecto `OPEN` |
| `created_at` | datetime | Naive en hora local de Operaciones (normalizada, ver R3); por defecto el reloj del servicio |
| `resolved_at` | datetime | Nullable |
| `duplicate_group_key` | str | Nullable; `<component>:<symptom-category>` |
| `recommended_team` | `TeamName` | **Nuevo**, nullable; `Backend-Core`, `Platform-SRE`, `Data-DBA`, `Security-IAM` |

Conjuntos de estados: `ACTIVE_STATUSES` = `OPEN`, `IN_PROGRESS` (resumen H002); `OPEN_STATUSES` = `OPEN`, `IN_PROGRESS`, `ESCALATION_REQUIRED` (duplicados H003).

## IncidentRegistration (aplicación)

| Campo | Tipo | Origen |
|-------|------|--------|
| `incident_id`, `title`, `status`, `created_at` | str / datetime | Entrada normalizada |
| `severity`, `component`, `recommended_team`, `duplicate_group_key`, `rationale` | str | `TriageResult` |
| `is_duplicate` | bool | `len(duplicate_of) > 0` |
| `duplicate_of` | list[str] | IDs abiertos con la misma clave, orden `created_at`, `incident_id`; nunca incluye el propio ID |

## SLAEvaluation (dominio, existente)

`incident_id`, `severity`, `elapsed_minutes`, `allowed_minutes`, `remaining_minutes` (puede ser negativo si incumplió), `is_breached`, `requires_escalation`.

## Tabla `incidents` (SQLite)

Columnas de H002 + `recommended_team TEXT NULL`. Índices: `idx_incidents_component_status (component, status)` e `idx_incidents_dup_key (duplicate_group_key, status)`. Fechas en TEXT ISO 8601.
