# Research: Persistencia relacional dedicada y runtime en contenedores

## R1. Conexión perezosa y reconexión
- **Decision**: `PostgresIncidentRepository` no se conecta en el constructor; abre la conexión al primer uso (`autocommit=True`, `row_factory=dict_row`, `connect_timeout=3`), crea el esquema una vez y la descarta ante `psycopg.OperationalError` para reintentar en la siguiente llamada.
- **Rationale**: cumple la clarificación "arranca aunque la base no esté y se reconecta solo"; además permite probar la selección de motor sin un servidor.
- **Alternatives**: `psycopg_pool` (otra dependencia, innecesaria para un solo proceso); conectar en el constructor (el servicio no arrancaría con la base caída).

## R2. Dialecto SQL
- **Decision**: mismas tablas e índices que SQLite; marcadores `%s`; `INSERT … ON CONFLICT (incident_id) DO UPDATE SET … = EXCLUDED.…`; `<>` para excluir el propio ID; `INNER JOIN sla_policies` en el resumen.
- **Rationale**: paridad de comportamiento con el adaptador SQLite y con ADR-001.

## R3. Fechas
- **Decision**: columnas TEXT con `datetime.isoformat()` (ADR-004).
- **Rationale**: orden lexicográfico = cronológico y el dominio recibe el mismo `datetime` naive desde ambos motores.

## R4. Selección de motor
- **Decision**: `create_repository(database_url=None)`; `postgresql://` y `postgres://` → PostgreSQL (import perezoso del módulo); `sqlite:///` o ausencia → SQLite; otro esquema → `ValueError`. Se conserva `create_incident_repository` como alias para los adaptadores existentes.

## R5. Health en la aplicación
- **Decision**: `IncidentService.check_health() -> HealthReport(status, database)`; sin repositorio o si el puerto devuelve `False` o lanza → `error/unavailable`.
- **Rationale**: el contenido se decide una vez (paridad); el adaptador REST solo traduce a 200/503 y la CLI a 0/1.

## R6. Imagen y orquestación
- **Decision**: `python:3.12-slim` + binario `uv` copiado de `ghcr.io/astral-sh/uv`, `uv sync --frozen --no-dev` en dos capas (dependencias y luego código), usuario sin privilegios, `uvicorn … --factory`. Compose: `db` con `pg_isready`, volumen `pgdata`; `api` con `depends_on: condition: service_healthy` y healthcheck con `python -c urllib…/health` (la imagen slim no trae `curl`).
