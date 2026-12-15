# Tasks: 005-langgraph-triage-agent

- [x] T001 Extender `TriageResult` en `src/domain/models.py`
- [x] T002 `TriageClassifierPort` en `src/application/ports.py`
- [x] T003 Inyectar `triage_classifier` en `IncidentService` (`triage_incident` y `create_incident`)
- [x] T004 `RuleBasedTriageClassifier` y `LangGraphTriageAgent` en `src/adapters/outbound/langgraph_triage_agent.py`
- [x] T005 `create_incident_service()` en `factory.py`
- [x] T006 Exponer `strategy`/`triage_strategy` y `similar_incident_ids` en `schemas.py`, `app.py`, `cli.py`, `mcp_server.py`
- [x] T007 Reglas Ruff que bloquean `langgraph`, `langchain_*`, `mcp`, `pgvector` en dominio/aplicación
- [x] T008 `tests/test_spec_005_triage_agent.py` (5 escenarios, offline)
- [x] T009 `uv run ruff check src/` y `uv run pytest -v` en verde
