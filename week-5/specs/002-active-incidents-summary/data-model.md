# Data Model: Resumen de incidentes activos

## Incident (dominio, existente)

| Campo | Tipo | Restricciones |
|-------|------|---------------|
| `incident_id` | str | Obligatorio, único |
| `title`, `component` | str | Obligatorios; `component` en kebab-case |
| `severity` | enum | `P0`, `P1`, `P2`, `P3` (debe existir en `sla_policies`) |
| `status` | enum | `OPEN`, `IN_PROGRESS`, `ESCALATION_REQUIRED`, `RESOLVED`; activos = `OPEN`, `IN_PROGRESS` |
| `created_at`, `resolved_at` | datetime | Local sin zona horaria; `resolved_at` nullable |
| `duplicate_group_key` | str | **Nuevo**, nullable; formato `<component>:<symptom-category>` (lo usará H003) |

## ActiveIncidentDetail (aplicación)

| Campo | Tipo | Origen |
|-------|------|--------|
| `incident_id`, `title`, `component`, `severity`, `status` | str | Incident |
| `elapsed_minutes` | int ≥ 0 | `evaluate_sla_status` |
| `is_breached` | bool | `evaluate_sla_status` |
| `requires_escalation` | bool | `evaluate_sla_status` |

## ActiveIncidentsSummary (aplicación)

| Campo | Tipo | Restricciones |
|-------|------|---------------|
| `total_active` | int ≥ 0 | `= len(incidents)` |
| `breached_count` | int ≥ 0 | `= #incidents con is_breached`, ≤ `total_active` |
| `incidents` | list[ActiveIncidentDetail] | Orden: `created_at` ascendente, desempate `incident_id`; vacía si no hay activos |

## Tabla `incidents` (SQLite)

Columnas anteriores + `duplicate_group_key TEXT NULL`. Índice `idx_incidents_component_status (component, status)`. Tabla `sla_policies` sin cambios.
