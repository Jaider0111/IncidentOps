# Contrato CLI — `health`

```
uv run python -m src.adapters.inbound.cli health
```

Imprime el mismo JSON que `GET /health`. Código `0` si `status == "ok"`, `1` si no. Usa `DATABASE_URL`.
