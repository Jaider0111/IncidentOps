# Contrato HTTP — registro y auditoría de SLA

## `POST /api/v1/incidents`

```json
{"title": "Pasarela caída", "raw_text": "HTTP 502 Bad Gateway en pasarela de pagos",
 "incident_id": "INC-3001", "created_at": "2026-11-06T17:00:00", "status": "OPEN"}
```

`incident_id`, `created_at` y `status` son opcionales.

**201 Created**

```json
{"incident_id": "INC-3001", "title": "Pasarela caída", "status": "OPEN",
 "created_at": "2026-11-06T17:00:00", "severity": "P0", "component": "payments-gateway",
 "recommended_team": "Backend-Core", "duplicate_group_key": "payments-gateway:http-502-outage",
 "rationale": "...", "is_duplicate": false, "duplicate_of": []}
```

**422**: `title` o `raw_text` vacíos, `status` no permitido, `incident_id` enviado vacío.

## `GET /api/v1/incidents/{incident_id}/sla?reference_time=...`

**200 OK**

```json
{"incident_id": "INC-3003", "severity": "P2", "elapsed_minutes": 120, "allowed_minutes": 480,
 "remaining_minutes": 360, "is_breached": false, "requires_escalation": false}
```

**404**: incidente inexistente. **422**: `reference_time` inválido o anterior a la creación.
