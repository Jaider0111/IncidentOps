# Quickstart: Resumen de incidentes activos

```bash
uv sync
uv run ruff check src/
uv run pytest -v tests/test_spec_002_summary.py
uv run python -m src.adapters.inbound.cli summary
uv run python -m src.adapters.inbound.cli summary --component payments-gateway --reference-time 2026-11-05T12:00:00
uv run uvicorn src.adapters.inbound.api.app:create_app --factory --reload
# luego: GET http://127.0.0.1:8000/api/v1/incidents/summary?component=payments-gateway
```

Con la base por defecto en memoria el resumen es `{"total_active": 0, "breached_count": 0, "incidents": []}` (escenario 3). Para datos persistentes usa `DATABASE_URL=sqlite:///incidentops.db`.
