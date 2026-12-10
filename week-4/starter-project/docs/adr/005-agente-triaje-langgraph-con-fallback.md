# ADR-005: Agente de triaje LangGraph con respaldo determinista

- **Estado**: Aceptado
- **Fecha**: 2026-12-01
- **Reemplaza a**: reemplaza parcialmente la restricción de "motor de triaje exclusivamente determinista por reglas" de `docs/constitution.md` / ADR-003 (las reglas pasan a ser baseline y fallback tras un puerto).
- **Decisores**: Jaider Andrés Pinto Pinto (redactado con la skill `adr-writer` en Claude Code)

## Contexto y problema

`src/domain/triage_rules.py` clasifica por coincidencia literal de palabras. Falla con reportes parafraseados (INC-3102: "no logran finalizar compras… facturación caída" sale P3 `reporting-api` en vez de P0 `payments-gateway`), da falsos positivos por palabras aisladas ("hoy") y falsos negativos de seguridad (IDOR con `tenant_id` sale P3). A la vez, el servicio debe seguir respondiendo sin red, sin `GEMINI_API_KEY` o sin cuota gratuita de Gemini.

## Factores de decisión

- Clasificar por impacto real y usar el historial (pgvector) como contexto.
- Dominio puro y determinista (Constitución §I–II), fronteras verificadas por Ruff.
- Disponibilidad garantizada: nunca dejar de responder.
- Pruebas 100 % offline.

## Opciones consideradas

1. **Opción A — Puerto `TriageClassifierPort` en `src/application/ports.py`**: `RuleBasedTriageClassifier` (envuelve `classify_incident_report`, que sigue en `src/domain/`) como fallback; `LangGraphTriageAgent` en `src/adapters/outbound/` reutilizando `IncidentSemanticSearchPort`.
2. **Opción B — Introducir `langchain-google-genai` directamente en el dominio** reemplazando `triage_rules.py`.
3. **Opción C — Mantener solo reglas** y ampliar listas de palabras clave.

## Decisión

**Opción A.** El agente es un adaptador de salida; `IncidentService` recibe `triage_classifier` opcional (si es `None` usa las reglas). `factory.py` inyecta el agente solo si existe `GEMINI_API_KEY`.

```mermaid
flowchart LR
  subgraph Inbound[Adaptadores primarios]
    REST[api/app.py] --> SVC
    CLI[cli.py] --> SVC
    MCP[mcp_server.py] --> SVC
  end
  SVC[application/IncidentService] --> PORT[[TriageClassifierPort]]
  SVC --> SPORT[[IncidentSemanticSearchPort]]
  SVC --> DOM[domain/triage_rules + models]
  AGENT[outbound/LangGraphTriageAgent] -. implementa .-> PORT
  RULES[outbound/RuleBasedTriageClassifier] -. implementa .-> PORT
  RULES --> DOM
  AGENT --> RULES
  AGENT --> SPORT
  PG[outbound/PgVectorIncidentSemanticStore] -. implementa .-> SPORT
  FACT[outbound/factory.py] --> AGENT
  FACT --> RULES
```

## Consecuencias

- **Positivas**: mejor clasificación de reportes parafraseados y de seguridad; trazabilidad con `strategy` y `similar_incident_ids`; dominio intacto; contratos previos compatibles (campos con valor por defecto).
- **Negativas**: no determinismo del LLM en modo agente; latencia y dependencia de cuota; nuevas dependencias (`langgraph`, `langchain-google-genai`, `pgvector`, `mcp`).
- **Mitigación**: fallback automático ante clave ausente, error/timeout o salida fuera de `SeverityLevel`/`TeamName`; Ruff prohíbe esos imports en `src/domain/` y `src/application/`.

## Opciones descartadas

- **B**: viola la pureza del dominio y hace imposible probar sin red.
- **C**: no escala; cada paráfrasis exige otra regla y siguen los falsos positivos.
