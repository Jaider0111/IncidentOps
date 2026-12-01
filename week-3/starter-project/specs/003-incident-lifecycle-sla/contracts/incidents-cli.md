# Contrato CLI — `create` y `sla`

```
uv run python -m src.adapters.inbound.cli create --title TEXTO --raw-text TEXTO [--incident-id ID] [--created-at ISO] [--status ESTADO]
uv run python -m src.adapters.inbound.cli sla --incident-id ID [--reference-time ISO]
```

- Salida estándar: el mismo JSON que la respuesta REST equivalente; código `0`.
- Error (validación, fecha inválida, incidente inexistente): `Error: ...` por stderr y código `1`.
- Almacenamiento: `DATABASE_URL`; para encadenar `create` y `sla` en procesos distintos usa un archivo (`sqlite:///incidentops.db`).
