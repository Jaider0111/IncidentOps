# Quickstart: Ciclo de vida, duplicados y auditoría de SLA

```bash
uv run ruff check src/
uv run pytest -v tests/test_spec_003_lifecycle_sla.py

# PowerShell: $env:DATABASE_URL = "sqlite:///incidentops.db"
export DATABASE_URL=sqlite:///incidentops.db
uv run python -m src.adapters.inbound.cli create --incident-id INC-3003 --title "Reportes lentos" \
  --raw-text "El dashboard de reportes históricos tarda cerca de 4.5 segundos en cargar cuando un cliente tiene más de 10,000 órdenes registradas." \
  --created-at 2026-11-06T17:00:00
uv run python -m src.adapters.inbound.cli sla --incident-id INC-3003 --reference-time 2026-11-09T09:00:00
```

Resultado esperado de `sla`: `elapsed_minutes=120`, `allowed_minutes=480`, `remaining_minutes=360`.
