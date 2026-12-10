# Feature Specification: Persistencia relacional dedicada y runtime en contenedores

**Feature Branch**: `004-postgres-container-runtime`

**Created**: 2026-12-01

**Status**: Clarified

**Input**: User description: "Necesitamos preparar el servicio para ejecutarse en contenedores junto con una base de datos relacional dedicada en producción y exponer un chequeo real de salud de conectividad."

**Decisión previa**: [ADR-004](../../docs/adr/004-persistencia-postgresql-y-runtime-contenedores.md) y Constitución v1.1.0 (principio IV).

## Clarifications

### Session 2026-12-01

- Q: ¿Qué responde el chequeo de salud y con qué códigos? → A: Web `GET /health`: `200` con `{"status": "ok", "database": "connected"}` si una consulta trivial real a la base responde; `503` con `{"status": "error", "database": "unavailable"}` si no. Terminal `health`: el mismo JSON, código `0` u `1`.
- Q: ¿Cómo se elige la base de datos? → A: Solo con la variable `DATABASE_URL`: `postgresql://…` (o `postgres://…`) usa la base relacional dedicada; `sqlite:///…` o la ausencia de la variable usan la base local (por defecto en memoria). Cualquier otro esquema es un error de configuración al arrancar, con un mensaje claro.
- Q: ¿Qué pasa si la base dedicada no está disponible cuando arranca el servicio? → A: El servicio arranca igual y el chequeo de salud responde `503` hasta que la base esté disponible; no se cae ni queda en un bucle de reinicios. Se reconecta solo.
- Q: ¿Cuánto puede tardar el chequeo de salud cuando la base no responde? → A: Como máximo unos 3 segundos de espera de conexión, para que los orquestadores no acumulen chequeos colgados.
- Q: ¿Dónde viven las credenciales y los datos? → A: Credenciales solo en variables de entorno del despliegue (valores de desarrollo en el archivo de orquestación, nunca en el código). Los datos de la base dedicada viven en un volumen persistente que sobrevive a recrear los contenedores.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Chequeo de salud operativo (Priority: P1)

Plataforma consulta si el servicio puede hablar con su base de datos.

**Why this priority**: es la señal que usan el orquestador y la guardia para saber si el servicio sirve tráfico.

**Independent Test**: consultar el chequeo de salud con una base disponible, por web y por terminal.

**Acceptance Scenarios**:

1. **Given** el servicio configurado con una base de datos disponible, **When** Plataforma consulta `GET /health` o ejecuta `health` en la terminal, **Then** se ejecuta una consulta real sobre la base y la respuesta es `200` (terminal código `0`) con `{"status": "ok", "database": "connected"}`.

---

### User Story 2 - Chequeo de salud ante fallo de conectividad (Priority: P1)

Cuando la base no responde, el chequeo lo dice claramente en lugar de reportar "todo bien".

**Why this priority**: un chequeo que siempre responde `200` oculta caídas.

**Independent Test**: simular una base que no responde y consultar el chequeo.

**Acceptance Scenarios**:

1. **Given** el servicio con una base de datos que no responde, **When** Plataforma consulta `GET /health`, **Then** la respuesta es `503 Service Unavailable` con `{"status": "error", "database": "unavailable"}`; **And** `health` en la terminal termina con código `1` y el mismo JSON.

---

### User Story 3 - Selección transparente de la base de datos (Priority: P2)

Desarrollo usa una base local sin contenedores y producción la base dedicada, sin cambiar el código.

**Why this priority**: mantiene las pruebas rápidas y el despliegue reproducible con el mismo artefacto.

**Independent Test**: arrancar el servicio con distintos valores de `DATABASE_URL` y comprobar qué almacenamiento se usa.

**Acceptance Scenarios**:

1. **Given** `DATABASE_URL=postgresql://…`, **When** arranca el servicio, **Then** usa la base relacional dedicada; **And Given** `DATABASE_URL=sqlite:///…` o sin la variable, **Then** usa la base local (en memoria por defecto); **And** ambos almacenamientos ofrecen exactamente las mismas operaciones.

---

### User Story 4 - Orquestación reproducible en dos contenedores (Priority: P2)

Plataforma levanta el servicio y su base con un solo comando, en cualquier máquina con Docker.

**Why this priority**: es el objetivo del hito: un runtime reproducible.

**Independent Test**: validar la definición de orquestación y levantarla.

**Acceptance Scenarios**:

1. **Given** el repositorio con su definición de contenedores, **When** Plataforma la valida y la levanta, **Then** existen dos servicios: `db` (PostgreSQL 16 Alpine, volumen persistente y chequeo de disponibilidad propio) y `api` (Python 3.12 slim con `uv`, `DATABASE_URL` apuntando a `db`, que solo arranca cuando `db` está sana y que tiene su propio chequeo sobre `/health`); **And** `http://localhost:8000/health` responde `200`.

### Edge Cases

- `DATABASE_URL` con un esquema no soportado (por ejemplo `mysql://…`) → error de configuración al arrancar.
- Base dedicada caída a mitad de la operación → `/health` pasa a `503` y vuelve a `200` cuando la base regresa, sin reiniciar el servicio.
- Recrear los contenedores no borra los incidentes registrados (volumen persistente).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema DEBE exponer el chequeo de salud por web (`GET /health`) y por terminal (`health`) con el mismo contenido.
- **FR-002**: El chequeo DEBE ejecutar una consulta trivial real sobre la base configurada.
- **FR-003**: El chequeo DEBE responder `200`/código `0` con `{"status": "ok", "database": "connected"}` o `503`/código `1` con `{"status": "error", "database": "unavailable"}`.
- **FR-004**: El sistema DEBE elegir el almacenamiento solo a partir de `DATABASE_URL` según las clarificaciones.
- **FR-005**: Ambos almacenamientos DEBEN ofrecer las mismas operaciones de incidentes (registro, consulta, duplicados, resumen y salud).
- **FR-006**: El repositorio DEBE incluir la definición para construir la imagen del servicio y para orquestar `api` + `db`.

### Non-Functional Requirements

- **RNF-001 Reproducibilidad**: imágenes base fijadas (`python:3.12-slim`, `postgres:16-alpine`) y dependencias instaladas desde el archivo de bloqueo, sin resolver versiones al construir.
- **RNF-002 Pruebas sin infraestructura**: la suite completa DEBE correr sin daemon Docker ni red, sobre la base local.
- **RNF-003 Tiempo acotado**: el chequeo de salud espera como máximo ~3 s la conexión.
- **RNF-004 Durabilidad**: los datos de la base dedicada sobreviven a recrear los contenedores.
- **RNF-005 Configuración externa**: credenciales y destino de la base solo por variables de entorno; ninguna en el código.
- **RNF-006 Imagen limpia**: la imagen no incluye entornos virtuales locales, cachés, bases de prueba ni historial de git.

### Key Entities

- **Estado de salud**: estado general (`ok`/`error`) y estado de la base (`connected`/`unavailable`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Los 4 escenarios de aceptación pasan de forma automatizada (los de contenedores, validando su definición).
- **SC-002**: La suite completa corre sin Docker en menos de 15 segundos.
- **SC-003**: Con Docker disponible, `api` y `db` quedan sanos y `/health` responde `200` tras un solo comando de arranque.

## Assumptions

- No se migran datos existentes de SQLite a PostgreSQL: la base dedicada empieza vacía.
- Las credenciales del archivo de orquestación son de desarrollo; producción las inyecta por su propio medio.
