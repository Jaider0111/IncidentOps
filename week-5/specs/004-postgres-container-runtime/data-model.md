# Data Model: Persistencia relacional dedicada y runtime en contenedores

## HealthReport (aplicación)

| Campo | Tipo | Valores |
|-------|------|---------|
| `status` | str | `ok` \| `error` |
| `database` | str | `connected` \| `unavailable` |

`status == "ok"` ⇔ `database == "connected"` ⇔ `IncidentRepositoryPort.check_health()` devolvió `True`.

## Tablas en PostgreSQL (idénticas a SQLite)

- `incidents(incident_id TEXT PRIMARY KEY, title TEXT NOT NULL, component TEXT NOT NULL, severity TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL, resolved_at TEXT NULL, duplicate_group_key TEXT NULL, recommended_team TEXT NULL)`
- `sla_policies(severity TEXT PRIMARY KEY, max_resolution_minutes INTEGER NOT NULL, operates_24x7 BOOLEAN NOT NULL)`
- Índices `idx_incidents_component_status (component, status)` e `idx_incidents_dup_key (duplicate_group_key, status)`.
