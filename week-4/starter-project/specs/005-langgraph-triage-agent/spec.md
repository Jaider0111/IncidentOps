# Feature Specification: Triaje agéntico con respaldo determinista

**Feature Branch**: `005-langgraph-triage-agent` · **Created**: 2026-12-01 · **Status**: Clarified
**Input**: "Cuando llegue un reporte de incidente (triaje directo o registro completo), queremos que el sistema entienda el problema real aunque no use palabras clave literales, consulte incidentes pasados parecidos como referencia y nunca deje de responder aunque falle el servicio de IA."

## Clarifications

### Session 2026-12-01 (`/speckit-clarify`)
- Q: ¿Qué campos nuevos expone la salida? → A: `strategy` (`"langgraph_agent"` | `"heuristic_fallback"`; dominio por defecto `"heuristic"`) y `similar_incident_ids` (máx. 3; tupla en dominio, lista en JSON). En registro: `triage_strategy`.
- Q: ¿Cómo se consulta el historial? → A: nodo `retrieve_similar_incidents` con `only_open=False, limit=3, min_similarity=0.45`; si falla o está vacío, se clasifica igual con el texto.
- Q: ¿Cuándo hay fallback? → A: `GEMINI_API_KEY` ausente, error/timeout del proveedor o salida fuera de `SeverityLevel`/`TeamName` ⇒ `RuleBasedTriageClassifier`, `strategy="heuristic_fallback"`.
- Q: ¿Compatibilidad? → A: todos los contratos de Semana 2 y de la práctica guiada siguen válidos (campos nuevos con valor por defecto).

## User Scenarios & Testing

### Escenario 1 — Triaje agéntico de reporte parafraseado (P1)
- **Given** un reporte sin "502" ni "urgente" que describe la caída total de cobros en el checkout
- **When** se solicita su triaje con el agente disponible
- **Then** se clasifica `P0`, `payments-gateway`, `Backend-Core` con `strategy="langgraph_agent"`.

### Escenario 2 — Enriquecimiento con incidentes históricos similares (P1)
- **Given** incidentes previos similares (abiertos o resueltos) en el índice semántico
- **When** el agente clasifica un nuevo reporte
- **Then** consulta el historial y devuelve sus IDs en `similar_incident_ids` (máx. 3), coherentes con la clasificación.

### Escenario 3 — Fallback automático ante fallo o ausencia de credenciales (P1)
- **Given** que falta `GEMINI_API_KEY`, el modelo falla o devuelve literales inválidos
- **When** se solicita el triaje
- **Then** la respuesta es válida, la produce el motor de reglas y lleva `strategy="heuristic_fallback"`.

### Escenario 4 — Rechazo de entradas vacías (P2)
- **Given** un `incident_id` o `raw_text` vacío o solo espacios
- **When** se solicita el triaje
- **Then** se rechaza antes de invocar al agente o al almacenamiento (422 en API, exit 1 en CLI, `{"error": …}` en MCP).

### Escenario 5 — Paridad multi-adaptador (P2)
- **Given** el mismo `IncidentService`
- **When** se usa `POST /api/v1/incidents/triage`, la CLI `triage` o las herramientas MCP `triage_incident` y `create_incident`
- **Then** todas exponen el mismo resultado con `strategy` (o `triage_strategy`) y `similar_incident_ids`.

## Requirements

- **FR-001**: `TriageResult` agrega `strategy` y `similar_incident_ids` con valores por defecto.
- **FR-002**: `TriageClassifierPort.classify(incident_id, raw_text) -> TriageResult`; `IncidentService` acepta `triage_classifier` opcional usado por `triage_incident` y `create_incident`.
- **FR-003**: el agente nunca lanza: cualquier fallo degrada a reglas.
- **FR-004**: el dominio y la aplicación no importan `langgraph`, `langchain_*`, `mcp` ni `pgvector` (Ruff).
- **FR-005**: pruebas 100 % offline con dobles (índice en memoria y LLM falso).

## Success Criteria
- **SC-001**: los 5 escenarios pasan en `uv run pytest -v` sin red ni Docker.
- **SC-002**: `uv run ruff check src/` → `All checks passed!`.
