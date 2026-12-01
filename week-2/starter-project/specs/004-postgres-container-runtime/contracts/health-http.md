# Contrato HTTP — `GET /health`

| Situación | Código | Cuerpo |
|-----------|--------|--------|
| `SELECT 1` responde | `200 OK` | `{"status": "ok", "database": "connected"}` |
| La base no responde (o no hay repositorio) | `503 Service Unavailable` | `{"status": "error", "database": "unavailable"}` |
