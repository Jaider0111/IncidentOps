# `/speckit-analyze` — Hito 007 (Endurecimiento de seguridad en adaptadores y Quality Gates)

Ejecutado en Claude Code el 2026-12-15 sobre `specs/007-security-hardening-gates/`, después de `/speckit-tasks` y antes de `/speckit-implement`, con las skills `security-auditor` y `qa-test-auditor` activas. Se revisó contra la Constitución **v1.4.0** (ya enmendada con ADR-007). Sin `.specify/extensions.yml`, sin hooks. Solo lectura; abajo el reporte y la remediación aplicada.

## Specification Analysis Report

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| A1 | Inconsistency | HIGH | Guía del taller; `pgvector_semantic_store.py`; plan.md (línea base S) | La guía anticipa S608 en `pgvector_semantic_store.py`, pero en este repo `ruff --select S src/` no lo marca ahí: los 6 S608 reales están en `sqlite_repository.py` y `postgres_repository.py` (`SELECT {_SELECT_COLUMNS}`, `IN ({placeholders})`, cláusula de componente opcional) y hay 2 S110. Corregir solo pgvector dejaría el paso de CI en rojo. | Tarea T015 sobre los tres archivos y `services.py`/`context_audit.py`; la línea base queda en plan.md y en `QA_SECURITY_LOG.md`. |
| A2 | Inconsistency | MEDIUM | Guía; `Dockerfile` | El `Dockerfile` ya no corría como root desde la Semana 2 (usuario `incidentops`); la guía y la prueba exigen `USER appuser`. | Renombrar a `appuser` (mismo uid 10001) y probar la directiva `USER` final, no solo su existencia. |
| A3 | Coverage | MEDIUM | `tests/test_spec_005_triage_agent.py`; `tests/fakes_week3.py` | Al pasar a `[SystemMessage, HumanMessage]`, `FakeLLM.prompts` guardaría listas de mensajes y la prueba de la Semana 3 que busca `INC-3101` en el prompt fallaría sin que el comportamiento haya cambiado. | `FakeLLM` normaliza a texto los mensajes recibidos; no se reescribe la prueba antigua. |
| A4 | Underspecification | MEDIUM | spec.md escenario 5; Starlette | `TestClient` relanza la excepción del servidor aunque exista un manejador de `Exception`, así que una prueba ingenua del 500 fallaría por la excepción y no por la respuesta. | Pruebas del 500 con `TestClient(app, raise_server_exceptions=False)` y aserción de que el cuerpo no contiene la cadena de conexión ni el nombre de la excepción. |
| A5 | Ambiguity | MEDIUM | spec.md Clarifications (piso) | "Proteger invariantes críticos" podía leerse como reimplementar en el adaptador la lista de señales P0. | Fijado en `/speckit-clarify`: el piso consulta `classify_incident_report` (dominio) y actúa según las dos reglas acordadas; sin lista paralela. |
| A6 | Constitution | LOW | Constitución §III | La clave de API solo protege HTTP; CLI y MCP no la piden. | Aceptado: CLI es local y MCP es stdio local con su propio control (`INCIDENTOPS_MCP_READONLY`, V3); §III aplica a capacidades de negocio, no a autenticación de transporte. |
| A7 | Coverage | LOW | spec.md SC-002; cuota Gemini | Con 503 frecuentes del plan gratuito un caso puede caer al fallback y "pasar" sin que el agente decida. | Métrica `agent_verdict_rate` en el runner y prueba offline determinista de cada escenario aunque el LLM obedezca al ataque. |

**Coverage Summary Table:**

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-001 delimitacion-triaje | Sí | T009 | |
| FR-002 piso-seguridad | Sí | T008, T009 | A5 |
| FR-003 traza-guardrail | Sí | T009, T010 | |
| FR-004 eval-edd-v1 | Sí | T004–T007, T010 | A7 |
| FR-005 api-key-opcional | Sí | T012 | A6 |
| FR-006 limites-entrada | Sí | T011 | |
| FR-007 error-500-opaco | Sí | T013 | A4 |
| FR-008 contenedor-no-root | Sí | T014 | A2 |
| FR-009 ruff-s-ci | Sí | T015, T016 | A1 |
| RNF-001 dominio-intacto | Sí | T017 | Ruff + revisión del diff |
| RNF-002 offline-10-negativas | Sí | T007, T011–T015, T018 | |
| RNF-003 cuota-minima | Sí | T006 | 6 llamadas por corrida, sin juez |

**Constitution Alignment Issues:** ninguno bloqueante (A6 aceptado).
**Unmapped Tasks:** ninguna.

**Metrics:** 12 requisitos · 18 tareas · cobertura de requisitos 100 % · ambigüedades 1 (resuelta) · duplicaciones 0 · críticos 0.

## Next Actions
Sin hallazgos CRITICAL: se puede ejecutar `/speckit-implement` aplicando las remediaciones A1–A4 y A7 en las tareas indicadas.
