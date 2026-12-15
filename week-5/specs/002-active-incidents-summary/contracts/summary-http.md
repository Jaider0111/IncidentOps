# Contrato HTTP — `GET /api/v1/incidents/summary`

| Query param | Tipo | Obligatorio | Descripción |
|-------------|------|-------------|-------------|
| `component` | string | No | Filtra por componente (no puede ser vacío). |
| `reference_time` | datetime ISO 8601 sin zona | No | Instante de evaluación del SLA (defecto: ahora). |

**200 OK**

```json
{
  "total_active": 2,
  "breached_count": 1,
  "incidents": [
    {
      "incident_id": "INC-2001",
      "title": "...",
      "component": "payments-gateway",
      "severity": "P0",
      "status": "OPEN",
      "elapsed_minutes": 225,
      "is_breached": true,
      "requires_escalation": true
    }
  ]
}
```

**422 Unprocessable Entity**: `component` vacío; `reference_time` inválido, con zona horaria o anterior a la creación de un incidente activo.
