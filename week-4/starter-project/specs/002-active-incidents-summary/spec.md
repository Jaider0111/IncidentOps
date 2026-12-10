# Feature Specification: Resumen de incidentes activos

**Feature Branch**: `002-active-incidents-summary`

**Created**: 2026-12-01

**Status**: Clarified

**Input**: User description: "Necesitamos consultar el resumen de incidentes actualmente activos (OPEN e IN_PROGRESS) tanto por API HTTP como por CLI, indicando el total activo, cuántos incumplieron su SLA y el detalle de cada incidente (título, componente, severidad, estado, minutos transcurridos y si requiere escalamiento), permitiendo filtrar opcionalmente por componente."

## Clarifications

### Session 2026-12-01

- Q: ¿Por qué interfaces se consulta el resumen? → A: Web con `GET /api/v1/incidents/summary` y parámetro opcional `component`; terminal con el subcomando `summary [--component ...] [--reference-time ...]`.
- Q: ¿Qué se responde si no hay incidentes activos o ninguno coincide con el componente? → A: Éxito (`200 OK` / JSON válido con código 0) con `total_active=0`, `breached_count=0` e `incidents=[]`; nunca un error.
- Q: ¿Contra qué instante se mide el SLA? → A: Parámetro opcional `reference_time` (fecha y hora local, ISO 8601, sin zona horaria, igual que la fecha de creación de los incidentes); si se omite, el instante actual.
- Q: ¿Cuáles estados cuentan como activos? → A: Solo `OPEN` e `IN_PROGRESS`; `RESOLVED` (y cualquier otro) se excluye.
- Q: ¿En qué orden se listan los incidentes? → A: Del más antiguo al más reciente por fecha de creación (desempate por identificador), para que la respuesta sea determinista.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Resumen global de incidentes activos (Priority: P1)

Operaciones abre el dashboard y ve cuántos incidentes siguen activos, cuántos ya incumplieron su SLA y el detalle de cada uno.

**Why this priority**: es la vista mínima para decidir a qué incidente atender primero.

**Independent Test**: registrar incidentes activos y resueltos, consultar el resumen sin filtro y comprobar totales y detalle.

**Acceptance Scenarios**:

1. **Given** un incidente P0 de `payments-gateway` abierto desde las 08:15, un P2 de `auth-identity` en curso desde las 09:10, un P1 de `payments-gateway` en curso desde las 09:30, un P1 de `database-cluster` abierto desde las 11:45 y un P0 de `payments-gateway` ya resuelto, **When** Operaciones consulta el resumen el jueves 2026-11-05 a las 12:00, **Then** ve 4 incidentes activos, 1 con SLA incumplido, el resuelto no aparece y cada incidente muestra título, componente, severidad, estado, minutos transcurridos, si incumplió su SLA y si requiere escalamiento (el P0 abierto: 225 minutos, incumplido y con escalamiento).

---

### User Story 2 - Resumen filtrado por componente (Priority: P2)

El responsable de un componente consulta solo los incidentes activos de su componente.

**Why this priority**: reduce ruido para cada equipo, pero depende de la vista global.

**Independent Test**: con los mismos incidentes, consultar filtrando por `payments-gateway`.

**Acceptance Scenarios**:

1. **Given** los incidentes del escenario anterior, **When** se consulta el resumen del componente `payments-gateway` al mismo instante, **Then** aparecen solo sus 2 incidentes activos, 1 de ellos con SLA incumplido.

---

### User Story 3 - Sin incidentes activos (Priority: P2)

Operaciones consulta un componente (o el sistema completo) cuando no hay nada en curso.

**Why this priority**: un estado vacío mal tratado (error o `null`) rompe el dashboard justo cuando todo está bien.

**Independent Test**: consultar un componente sin incidentes activos y una base vacía.

**Acceptance Scenarios**:

1. **Given** un componente sin incidentes activos (o ningún incidente registrado), **When** se consulta el resumen, **Then** la consulta es exitosa y muestra 0 activos, 0 incumplidos y una lista vacía.

---

### User Story 4 - Consulta equivalente desde la terminal (Priority: P3)

Soporte consulta el mismo resumen desde la terminal.

**Acceptance Scenarios**:

1. **Given** los incidentes del escenario 1, **When** soporte ejecuta `summary --reference-time 2026-11-05T12:00:00`, **Then** obtiene JSON válido con código 0, 4 activos y 1 incumplido, idéntico a la respuesta web; **And** con `--component payments-gateway` obtiene 2 activos.

### Edge Cases

- Componente vacío o solo espacios → web `422`, terminal código `1`.
- `reference_time` inválido, con zona horaria o anterior a la creación de un incidente activo → web `422`, terminal código `1`.
- Incidentes P2/P3 creados fuera de horario hábil o en fin de semana: los minutos se cuentan con la regla de horario hábil vigente.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema DEBE listar solo los incidentes en estado `OPEN` o `IN_PROGRESS`.
- **FR-002**: El sistema DEBE informar `total_active`, `breached_count` y el detalle de cada incidente activo (`incident_id`, `title`, `component`, `severity`, `status`, `elapsed_minutes`, `is_breached`, `requires_escalation`).
- **FR-003**: El cálculo de minutos, incumplimiento y escalamiento DEBE seguir las reglas de SLA de la Constitución (24/7 para P0–P1, horario hábil para P2–P3, escalamiento al 75 %).
- **FR-004**: Los usuarios DEBEN poder filtrar opcionalmente por componente.
- **FR-005**: Los usuarios DEBEN poder fijar el instante de referencia; por defecto se usa el actual.
- **FR-006**: La web y la terminal DEBEN devolver el mismo contenido para la misma consulta.
- **FR-007**: Un resultado sin incidentes DEBE ser una respuesta exitosa y vacía.

### Key Entities

- **Incidente activo**: incidente registrado en estado `OPEN` o `IN_PROGRESS`, con su evaluación de SLA al instante de referencia.
- **Resumen de incidentes activos**: total de activos, total con SLA incumplido y lista de incidentes activos.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Los 4 escenarios de aceptación pasan de forma automatizada por web y terminal.
- **SC-002**: Para el mismo instante de referencia, la web y la terminal devuelven contenido idéntico en el 100 % de las pruebas.
- **SC-003**: La consulta filtrada sobre 10.000 incidentes tarda menos de 50 ms en promedio (sin regresión frente al benchmark de la Semana 1).

## Assumptions

- Aún no existe registro de incidentes desde las interfaces (llega en H003); los incidentes se cargan en el almacenamiento por otros medios (pruebas, semillas).
- Con la configuración por defecto el almacenamiento es en memoria y empieza vacío, por lo que el resumen devuelve 0 activos.
