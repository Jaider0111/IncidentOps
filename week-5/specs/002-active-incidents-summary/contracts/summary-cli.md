# Contrato CLI — `summary`

```
uv run python -m src.adapters.inbound.cli summary [--component TEXTO] [--reference-time YYYY-MM-DDTHH:MM:SS]
```

- Salida estándar: el mismo JSON que `GET /api/v1/incidents/summary`; código de salida `0`.
- Error (componente vacío, fecha inválida o con zona horaria): mensaje `Error: ...` por stderr y código `1`.
- Almacenamiento: `DATABASE_URL` (por defecto `sqlite:///:memory:`, vacío).
