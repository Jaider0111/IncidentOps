# Feature Specification: Ciclo de vida, duplicados y auditoría de SLA

**Feature Branch**: `003-incident-lifecycle-sla`

**Created**: 2026-12-01

**Status**: Clarified

**Input**: User description: "Necesitamos guardar los incidentes cuando llegan, avisar si ya había otro equivalente abierto, y consultar cómo va su SLA tanto por API como desde nuestra herramienta CLI."

## Clarifications

### Session 2026-12-01

- Q: ¿Qué datos son obligatorios al registrar un incidente y cuáles se completan solos? → A: Obligatorios: título y texto del reporte (vacíos o solo espacios se rechazan: web `422`, terminal código `1`). Opcionales: identificador (si falta se genera `INC-<8 hex en mayúsculas>`), fecha de creación (si falta, el instante actual) y estado (por defecto `OPEN`; solo `OPEN`, `IN_PROGRESS`, `ESCALATION_REQUIRED` o `RESOLVED`).
- Q: ¿Cuándo se considera que un incidente nuevo es duplicado de otro? → A: Cuando comparte la clave de duplicado con otro incidente **abierto** (`OPEN`, `IN_PROGRESS` o `ESCALATION_REQUIRED`). Los `RESOLVED` nunca cuentan y el propio incidente se excluye. El registro igual se guarda (`201`) y la respuesta indica `is_duplicate` y la lista `duplicate_of` (del más antiguo al más reciente).
- Q: ¿Qué pasa si se registra un identificador que ya existe? → A: El registro reemplaza al anterior (operación idempotente) y el incidente no se reporta como duplicado de sí mismo.
- Q: ¿Contra qué instante se audita el SLA y qué errores existen? → A: Parámetro opcional `reference_time` (ISO 8601; por defecto, ahora). Incidente inexistente → web `404`, terminal código `1`. `reference_time` anterior a la creación → web `422`, terminal código `1`.
- Q: ¿Cómo se interpretan las fechas que llegan con zona horaria? → A: Las fechas sin zona son hora local de Operaciones. Las que traen zona se convierten a la hora local de Operaciones (UTC−05:00, sin horario de verano) antes de guardar o comparar, para que mezclar ambos formatos nunca falle ni cambie el resultado.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Registrar un incidente entrante (Priority: P1)

Operaciones registra un reporte nuevo y recibe de inmediato su clasificación (severidad, componente, equipo recomendado y clave de duplicado), ya guardado.

**Why this priority**: sin registro persistente no hay ciclo de vida, duplicados ni auditoría posterior.

**Independent Test**: registrar un reporte en una base vacía y comprobar la respuesta y que el incidente queda consultable.

**Acceptance Scenarios**:

1. **Given** que no hay incidentes registrados, **When** Operaciones registra el reporte "HTTP 502 Bad Gateway en pasarela de pagos" con título "Pasarela caída" e identificador `INC-3001`, **Then** el registro es exitoso (`201`), el incidente queda `OPEN`, clasificado como P0 de `payments-gateway` para `Backend-Core` con clave `payments-gateway:http-502-outage`, y la respuesta indica `is_duplicate=false` y `duplicate_of=[]`.

---

### User Story 2 - Alertar duplicados abiertos (Priority: P1)

Cuando llega un reporte equivalente a otro que sigue abierto, Operaciones lo sabe al registrarlo para no abrir dos frentes sobre el mismo problema.

**Why this priority**: evita trabajo duplicado entre equipos durante una caída.

**Independent Test**: registrar un incidente abierto y uno resuelto con la misma clave y luego un tercero equivalente.

**Acceptance Scenarios**:

1. **Given** un incidente `INC-3001` abierto y un incidente `INC-3000` ya resuelto, ambos de la pasarela de pagos con HTTP 502, **When** Operaciones registra el reporte equivalente `INC-3002`, **Then** el registro es exitoso (`201`) con `is_duplicate=true` y `duplicate_of=["INC-3001"]`; el resuelto no aparece.

---

### User Story 3 - Auditar el SLA en un instante dado (Priority: P1)

Operaciones consulta cuánto SLA ha consumido un incidente en un instante de referencia exacto, contando solo el horario hábil cuando corresponde.

**Why this priority**: es la evidencia para escalar o justificar un incumplimiento.

**Independent Test**: registrar un incidente P2 con fecha de creación fija y consultar su SLA con un instante fijo.

**Acceptance Scenarios**:

1. **Given** un incidente P2 de `reporting-api` registrado el viernes 2026-11-06 a las 17:00, **When** Operaciones audita su SLA el lunes 2026-11-09 a las 09:00, **Then** ve `elapsed_minutes=120`, `allowed_minutes=480`, `remaining_minutes=360`, `is_breached=false` y `requires_escalation=false` (el fin de semana no cuenta).

---

### User Story 4 - Errores de auditoría claros (Priority: P2)

Quien audita un identificador que no existe, o un instante anterior a la creación, recibe un error explícito en lugar de cifras engañosas.

**Why this priority**: un SLA calculado con datos imposibles es peor que un error.

**Independent Test**: consultar un identificador inexistente y un instante anterior a la creación.

**Acceptance Scenarios**:

1. **Given** que no existe el incidente `INC-9999`, **When** se audita su SLA, **Then** la respuesta es `404 Not Found`; **And Given** el incidente P2 del escenario 3, **When** se audita con `reference_time` 2026-11-06T16:00:00 (antes de su creación), **Then** la respuesta es `422 Unprocessable Entity`.

---

### User Story 5 - Operación equivalente desde la terminal (Priority: P2)

Soporte registra y audita incidentes desde la terminal con el mismo resultado que la web.

**Why this priority**: Soporte trabaja en terminal durante las guardias.

**Independent Test**: ejecutar `create` y `sla` sobre una base aislada y comparar con la web.

**Acceptance Scenarios**:

1. **Given** una base vacía, **When** Soporte ejecuta `create` con el reporte del escenario 3 y `--created-at 2026-11-06T17:00:00`, y luego `sla` con `--reference-time 2026-11-09T09:00:00`, **Then** ambos terminan con código `0`, imprimen JSON idéntico al de la web (incluidos `is_duplicate` y `duplicate_of`) y la auditoría muestra 120 minutos consumidos de 480; **And** `sla` con un identificador inexistente o un título vacío en `create` terminan con código `1`.

### Edge Cases

- Título o texto vacíos o solo espacios → web `422`, terminal código `1`.
- Identificador enviado pero vacío → web `422`, terminal código `1` (omitirlo sí está permitido).
- Estado distinto de los cuatro permitidos → web `422`, terminal código `1`.
- Fecha de creación o `reference_time` con zona horaria → se convierten a hora local de Operaciones (no fallan).
- Un incidente `ESCALATION_REQUIRED` sí cuenta como abierto para duplicados (aunque no cuenta como activo en el resumen del Hito 002).
- Registrar dos veces el mismo identificador no lo marca como duplicado de sí mismo.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema DEBE registrar de forma persistente cada incidente con título, clasificación completa del triaje, estado y fecha de creación.
- **FR-002**: El sistema DEBE rechazar título o texto vacíos y estados no permitidos.
- **FR-003**: El sistema DEBE generar `INC-<HEX8>` si no se envía identificador, usar el instante actual si no se envía fecha y `OPEN` si no se envía estado.
- **FR-004**: El sistema DEBE indicar `is_duplicate` y `duplicate_of` según el criterio de duplicado abierto de las clarificaciones.
- **FR-005**: El sistema DEBE auditar el SLA de un incidente en un `reference_time` opcional, devolviendo `elapsed_minutes`, `allowed_minutes`, `remaining_minutes`, `is_breached` y `requires_escalation` según las reglas de SLA de la Constitución.
- **FR-006**: El sistema DEBE responder `404` (terminal código `1`) ante un incidente inexistente y `422` (terminal código `1`) ante un `reference_time` anterior a la creación.
- **FR-007**: La web y la terminal DEBEN devolver el mismo contenido para la misma operación.
- **FR-008**: Las fechas con y sin zona horaria DEBEN normalizarse a la hora local de Operaciones antes de guardar o comparar.

### Key Entities

- **Incidente registrado**: identificador, título, componente, severidad, equipo recomendado, clave de duplicado, estado y fecha de creación.
- **Resultado de registro**: el incidente con su clasificación más `is_duplicate` y `duplicate_of`.
- **Auditoría de SLA**: minutos consumidos, permitidos y restantes, incumplimiento y necesidad de escalamiento en un instante dado.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Los 5 escenarios de aceptación pasan de forma automatizada por web y terminal.
- **SC-002**: La web y la terminal devuelven contenido idéntico en el 100 % de las pruebas de paridad.
- **SC-003**: Con los mismos datos y el mismo `reference_time`, la auditoría de SLA devuelve siempre las mismas cifras.

## Assumptions

- El texto libre del reporte se usa para clasificar y no se guarda (el Hito no pide consultarlo después).
- Cambiar el estado de un incidente ya registrado (transiciones) queda fuera de este hito; se cubre registrando de nuevo con el mismo identificador.
- El resumen del Hito 002 mantiene su contrato publicado (rechaza `reference_time` con zona horaria); unificar ese comportamiento queda para un hito futuro.
- Con la configuración por defecto el almacenamiento está en memoria; para conservar incidentes entre ejecuciones de la terminal se usa un archivo (`DATABASE_URL`).
