# Especificación 001 — Triaje multi-interfaz (Hito 001)

- **Estado**: Aceptada
- **Fecha**: 2026-12-01
- **Roadmap**: H001 — Triaje multi-interfaz
- **Requerimiento crudo**: "Necesitamos exponer el motor de triaje como servicio HTTP para que el frontend lo consuma y también como comando CLI para que soporte pueda probar reportes rápido desde terminal."

## Qué y por qué

El frontend y el equipo de soporte necesitan obtener, en el momento, la clasificación y el enrutamiento de un reporte de incidente sin registrarlo. Ambos deben recibir **exactamente** el mismo resultado para el mismo reporte.

## Decisiones acordadas (elicitación)

- La operación no guarda nada: es una consulta de clasificación sin estado.
- **Web**: `POST /api/v1/incidents/triage` con `{"incident_id": str, "raw_text": str}`. Responde `200 OK` con todos los campos del resultado de triaje: `incident_id`, `severity`, `component`, `rationale`, `recommended_team`, `duplicate_group_key`, `consistency_ratio`.
- **Terminal**: subcomando `triage --incident-id ... --raw-text ...`, que imprime el mismo resultado en JSON por salida estándar y termina con código `0`.
- **Entradas vacías**: si el identificador o el texto están vacíos o solo tienen espacios, la web responde `422 Unprocessable Entity` y la terminal muestra el error y termina con código `1`.

## Escenarios BDD

### Escenario 1 — Caída crítica HTTP 502 en la pasarela de pagos

- **Given** un reporte que indica que la pasarela de pagos devuelve HTTP 502 Bad Gateway en todas las transacciones
- **When** el frontend solicita su triaje
- **Then** recibe `200` con severidad `P0`, componente `payments-gateway`, equipo `Backend-Core`
- **And** la clave de duplicado es `payments-gateway:http-502-outage`

### Escenario 2 — Cuenta individual bloqueada que menciona "hoy"

- **Given** un usuario cuya cuenta personal quedó bloqueada y que dice necesitar acceso "hoy mismo"
- **When** el frontend solicita su triaje
- **Then** recibe `200` con severidad `P2` y equipo `Security-IAM`
- **And** la urgencia subjetiva no produce un falso positivo `P0`

### Escenario 3 — Entradas vacías

- **Given** un reporte cuyo texto es `"   "` o cuyo identificador es `""`
- **When** el frontend solicita su triaje
- **Then** recibe `422 Unprocessable Entity` y no se produce ninguna clasificación

### Escenario 4 — Paridad en la terminal

- **Given** soporte tiene el reporte `INC-1001` "HTTP 502 Bad Gateway en pasarela de pagos"
- **When** ejecuta `triage --incident-id INC-1001 --raw-text "HTTP 502 Bad Gateway en pasarela de pagos"`
- **Then** obtiene JSON válido con severidad `P0` y equipo `Backend-Core`, con código de salida `0`
- **And** el resultado es idéntico al que devuelve la web para el mismo reporte

## Fuera de alcance

Persistir el reporte, detectar duplicados ya abiertos o evaluar SLA (Hitos 002 y 003).
