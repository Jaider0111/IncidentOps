# Research: Resumen de incidentes activos

## R1. Definición del puerto
- **Decision**: `IncidentRepositoryPort(Protocol)` con `save_incident`, `get_incident`, `find_open_duplicates`, `list_active_incidents` y `check_health`, marcado `@runtime_checkable`.
- **Rationale**: tipado estructural sin herencia; `save_incident`, `find_open_duplicates` y `check_health` adelantan lo que H003/H004 necesitarán sin cambiar el contrato después.
- **Alternatives**: `abc.ABC` (obliga a heredar, acopla el adaptador a la aplicación).

## R2. Consulta SQL
- **Decision**: una sola consulta parametrizada `WHERE status IN ('OPEN','IN_PROGRESS') [AND component = ?]` con `INNER JOIN sla_policies` y `ORDER BY created_at, incident_id`, apoyada en `idx_incidents_component_status`.
- **Rationale**: conserva ADR-001 (sin escaneo completo ni N+1); el JOIN descarta severidades sin política.
- **Alternatives**: filtrar en Python (rechazado en ADR-001).

## R3. Selección de motor
- **Decision**: `factory.create_incident_repository()` lee `DATABASE_URL`; acepta `sqlite:///:memory:` (defecto) y `sqlite:///<ruta>`; cualquier otro esquema lanza error.
- **Rationale**: los adaptadores primarios no conocen el repositorio concreto; un motor nuevo exige ADR.

## R4. Instante de referencia
- **Decision**: `reference_time` local sin zona horaria; con zona horaria se rechaza (422 / código 1).
- **Rationale**: las fechas de creación son locales sin zona; mezclar ambas rompería la comparación y el cálculo hábil.

## R5. Fronteras estáticas
- **Decision**: Ruff `TID251` (banned-api) y `TID252` (`ban-relative-imports = "parents"`) en `ruff.toml` jerárquicos con `extend = "<ruta>/pyproject.toml"`.
- **Rationale**: falla rápido y sin ejecutar código si una capa importa lo que no debe.
