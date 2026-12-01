# Research: Ciclo de vida, duplicados y auditoría de SLA

## R1. Criterio de "abierto" para duplicados
- **Decision**: `OPEN_STATUSES = ("OPEN", "IN_PROGRESS", "ESCALATION_REQUIRED")` en `models.py`, distinto de `ACTIVE_STATUSES` (H002).
- **Rationale**: un incidente que requiere escalamiento sigue sin resolver; ignorarlo abriría un frente duplicado justo en el caso más grave.
- **Alternatives**: reutilizar `ACTIVE_STATUSES` (dejaría fuera `ESCALATION_REQUIRED`, contradice la clarificación).

## R2. Exclusión del propio incidente
- **Decision**: `find_open_duplicates(key, exclude_incident_id)`; el servicio consulta duplicados **antes** de guardar y además excluye su propio ID.
- **Rationale**: registrar de nuevo el mismo ID (upsert) no debe marcarlo como duplicado de sí mismo.

## R3. Normalización naive/aware
- **Decision**: `normalize_timestamp(dt)` en `sla_calculator.py`: naive se deja igual (ya es hora local); aware se convierte a `OPERATIONS_TZ = UTC−05:00` y se quita la zona. `evaluate_sla_status` normaliza `created_at`, `resolved_at` y `reference_time`.
- **Rationale**: el horario hábil se define en hora local; un offset fijo evita depender de `tzdata` (no viene en Windows) y Colombia no tiene horario de verano.
- **Alternatives**: rechazar fechas con zona (como H002) — más estricto pero rompe clientes que envían `Z`; normalizar a UTC — desplazaría la ventana hábil 5 horas.

## R4. Reloj e identificadores
- **Decision**: `IncidentService(repository, clock=datetime.now, id_factory=_new_incident_id)` con `INC-{uuid4().hex[:8].upper()}`.
- **Rationale**: el dominio sigue determinista y las pruebas inyectan valores fijos.

## R5. Errores
- **Decision**: `IncidentNotFoundError(LookupError)` → `404` / código `1`; `ValidationError` → `422` / código `1`.

## R6. Migración SQLite
- **Decision**: `CREATE TABLE IF NOT EXISTS` con `recommended_team`, más `ALTER TABLE ADD COLUMN` si una base de H002 no la tiene (`PRAGMA table_info`). Índice `idx_incidents_dup_key (duplicate_group_key, status)`.
- **Rationale**: archivos `sqlite:///incidentops.db` creados antes siguen funcionando.
