# Implementation Plan: 005-langgraph-triage-agent

**Spec**: [spec.md](spec.md) · **ADR**: ADR-005 · **Constitución**: v1.2.0

## Constitution Check
| Principio | Cumple | Nota |
|---|---|---|
| I. Núcleo determinista | ✅ | `classify_incident_report` intacto; es el fallback. |
| II. Hexagonal | ✅ | Agente en `adapters/outbound`; puerto en `application/ports.py`. |
| III. Paridad | ✅ | REST, CLI y MCP usan `create_incident_service()`. |
| IV. Persistencia por ADR | ✅ | pgvector sobre PostgreSQL ya aprobado (ADR-004/005). |
| V. BDD | ✅ | `tests/test_spec_005_triage_agent.py`. |

## Diseño
- **Dominio** `models.py`: `TriageResult.strategy="heuristic"`, `similar_incident_ids=()`.
- **Aplicación**: `TriageClassifierPort`; `IncidentService(triage_classifier=None)`; sin clasificador marca `heuristic_fallback`.
- **Outbound** `langgraph_triage_agent.py`: `RuleBasedTriageClassifier`; `LangGraphTriageAgent` (`StateGraph`: `retrieve_similar_incidents` → `reason_triage` → condicional `fallback_rule_based`), `ChatGoogleGenerativeAI.with_structured_output(TriageDecision)`.
- **factory.py**: `create_incident_service()` inyecta el agente con `GEMINI_API_KEY`, si no `RuleBasedTriageClassifier`.
- **Inbound**: `schemas.py` (`strategy`, `triage_strategy`, `similar_incident_ids`), `app.py`, `cli.py`, `mcp_server.py` (docstrings ampliados).
