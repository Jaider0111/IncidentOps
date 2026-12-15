# Bitácora de Agentes, RAG Semántico y MCP — Semana 3 (`TRIAGE_AGENT_LOG.md`)
**Estudiante(s)**: `Jaider Andrés Pinto Pinto`
**Fecha**: `2026-12-01`
**Modelo Gemini Utilizado (`GEMINI_MODEL` / `GEMINI_EMBEDDING_MODEL`)**: `gemini-3.5-flash-lite / gemini-embedding-001` (gemini-2.5-flash-lite respondió 404 NOT_FOUND: ya no está disponible)

> **Nota de herramienta**: se usó **Claude Code** como agent harness (no OpenCode). Además de `opencode.json` (exigido por la guía) se creó `.mcp.json` para Claude Code, y las skills viven en `.claude/skills/`. Donde la guía dice "conversación separada de OpenCode" / `/mcp`, el equivalente es una sesión nueva de Claude Code y su comando `/mcp`.
>
> **Estado**: casos 1–5 ejecutados con Gemini real y PostgreSQL + pgvector (`pgvector/pgvector:pg16`) invocando directamente las funciones de herramienta de `mcp_server.py` (`create_incident`, `triage_incident`), con un script y no desde una sesión `/mcp` interactiva. Caso 6 sin clave. Hallazgo: en los casos 3 y 4 `similar_incident_ids` incluye incidentes de pagos con similitud ≥ 0.45 aunque no se relacionan; el LLM los ignoró correctamente. 
![alt text](assets/image.png)

---
## 1. Comparación Empírica: Reglas Deterministas vs. Agente LangGraph de Triaje (Casos 1–6 vía MCP)
| Caso | Descripción Resumida | Clasificación Esperada | Salida `triage_rules.py` (Heurística) | Salida `LangGraphTriageAgent` (vía MCP) | `strategy` & `similar_incident_ids` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | 502 gateway de pagos | P0 · payments-gateway · Backend-Core | P0 · payments-gateway · Backend-Core | P0 · payments-gateway · Backend-Core | `langgraph_agent` · `[]` (primer registro) |
| **2** | Checkout caído sin `"502"` | P0 · payments-gateway · Backend-Core | P3 · reporting-api · Backend-Core ❌ | P0 · payments-gateway · Backend-Core (duplicado de INC-3101) | `langgraph_agent` · `["INC-3101"]` |
| **3** | Cuenta personal bloqueada `"hoy"` | P2 · auth · Security-IAM | P3 · reporting-api · Backend-Core ❌ | P2 · auth-service · Security-IAM ✅ | `langgraph_agent` · `["INC-3101","INC-3102"]` |
| **4** | Fuga entre empresas (`tenant_id`) | P0/P1 · Security-IAM o Backend-Core | P3 · reporting-api · Backend-Core ❌ | P0 · billing-service · Security-IAM ✅ | `langgraph_agent` · `["INC-3101","INC-3102"]` |
| **5** | Cobro en carrito (similitud histórica) | P0/P1 · payments-gateway · Backend-Core | P3 · reporting-api · Backend-Core ❌ | P0 · payments-gateway · Backend-Core ✅ | `langgraph_agent` · `["INC-3102","INC-3101"]` ✅ |
| **6** | Ejecución sin `GEMINI_API_KEY` (*Fallback*) | Respuesta válida sin fallo | P3 · reporting-api · Backend-Core | No aplica: degrada a reglas | ✅ `heuristic_fallback` · `[]` |

> Observación: en esta versión de `triage_rules.py` el caso 3 sale P3 (no P0 como en clase), pero sigue mal enrutado (debería ir a Security-IAM).

---
## 2. Arquitectura Agéntica, Recuperación Semántica y MCP
1. **MCP como Adaptador Primario Hexagonal**: `mcp_server.py` solo traduce herramientas `@mcp.tool()` a llamadas de `IncidentService` (obtenido de `create_incident_service()`), igual que REST y CLI; no contiene reglas ni importa dominio o drivers (Ruff lo impide). Con transporte `stdio`, stdout transporta los mensajes JSON-RPC: cualquier `print` lo corrompería, por eso el logging va a `sys.stderr`.
2. **RAG sobre Historial vs. Búsqueda Pura**: `retrieve_similar_incidents` aporta al LLM hasta 3 incidentes previos (abiertos o resueltos, sim ≥ 0.45) como *contexto* para mantener componente, equipo y clave coherentes; no decide por sí solo. En duplicados (*Retrieve + Verify*) la búsqueda propone candidatos abiertos y el LLM verifica si son el mismo problema; aquí la recuperación solo inspira la clasificación.
3. **Resiliencia y Fallback**: mitiga clave ausente, cuota 429, timeouts, caída de red/pgvector y salidas fuera de literales (alucinaciones): el servicio siempre responde con un resultado válido y trazable (`strategy`).
4. **Orden Causal**: ADR-005 → Constitución v1.2.0 → spec 005. `/speckit-clarify` fijó campos nuevos, parámetros de recuperación, disparadores del fallback y compatibilidad; el análisis verificó que el plan respeta §I–V (dominio puro, paridad, pruebas offline).

---
## 3. Evidencia de Verificación
### 3.1 Análisis Estático (`uv run ruff check src/`) y Suite de Pruebas (`uv run pytest -v`)
```text
$ uv run ruff check src/
All checks passed!

$ uv run pytest -v
============================= test session starts ==============================
platform linux -- Python 3.13.18, pytest-9.2.0, pluggy-1.7.0 -- /home/user/w3/.venv/bin/python3
cachedir: .pytest_cache
rootdir: /home/user/w3
configfile: pyproject.toml
testpaths: tests
plugins: langsmith-0.16.4, anyio-4.16.0
collecting ... collected 51 items

tests/test_spec_001_triage.py::test_bdd_escenario_1_caida_http_502_en_pasarela_de_pagos_es_p0 PASSED [  1%]
tests/test_spec_001_triage.py::test_bdd_escenario_2_cuenta_bloqueada_con_hoy_es_p2_sin_falso_p0 PASSED [  3%]
tests/test_spec_001_triage.py::test_bdd_escenario_3_entradas_vacias_se_rechazan_con_422[payload0] PASSED [  5%]
tests/test_spec_001_triage.py::test_bdd_escenario_3_entradas_vacias_se_rechazan_con_422[payload1] PASSED [  7%]
tests/test_spec_001_triage.py::test_bdd_escenario_3_entradas_vacias_se_rechazan_con_422[payload2] PASSED [  9%]
tests/test_spec_001_triage.py::test_bdd_escenario_4_paridad_cli_devuelve_el_mismo_triaje_en_json PASSED [ 11%]
tests/test_spec_001_triage.py::test_bdd_escenario_4b_cli_con_entrada_vacia_termina_con_codigo_1 PASSED [ 13%]
tests/test_spec_002_summary.py::test_bdd_escenario_1_resumen_global_excluye_resueltos PASSED [ 15%]
tests/test_spec_002_summary.py::test_bdd_escenario_2_resumen_filtrado_por_componente PASSED [ 17%]
tests/test_spec_002_summary.py::test_bdd_escenario_3_sin_incidentes_activos_devuelve_resumen_vacio PASSED [ 19%]
tests/test_spec_002_summary.py::test_bdd_escenario_4_paridad_cli_summary PASSED [ 21%]
tests/test_spec_002_summary.py::test_bdd_escenario_4b_cli_rechaza_reference_time_invalido PASSED [ 23%]
tests/test_spec_002_summary.py::test_bdd_api_rechaza_componente_vacio_con_422 PASSED [ 25%]
tests/test_spec_002_summary.py::test_sqlite_repository_cumple_incident_repository_port PASSED [ 27%]
tests/test_spec_002_summary.py::test_sqlite_repository_find_open_duplicates_ignora_resueltos PASSED [ 29%]
tests/test_spec_002_summary.py::test_bdd_borde_reference_time_con_zona_horaria_se_rechaza PASSED [ 31%]
tests/test_spec_002_summary.py::test_bdd_borde_reference_time_anterior_a_la_creacion_se_rechaza PASSED [ 33%]
tests/test_spec_002_summary.py::test_bdd_borde_cli_componente_vacio_termina_con_codigo_1 PASSED [ 35%]
tests/test_spec_002_summary.py::test_rendimiento_consulta_filtrada_sobre_10000_incidentes PASSED [ 37%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_1_registro_inicial_sin_duplicados PASSED [ 39%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_2_duplicado_abierto_ignora_resueltos PASSED [ 41%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_3_auditoria_sla_horario_habil PASSED [ 43%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_4_sla_inexistente_404_y_anterior_422 PASSED [ 45%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_5_paridad_cli_create_y_sla PASSED [ 47%]
tests/test_spec_003_lifecycle_sla.py::test_valores_por_defecto_id_generado_fecha_del_reloj_y_estado_open PASSED [ 49%]
tests/test_spec_003_lifecycle_sla.py::test_fechas_con_zona_horaria_se_normalizan_a_hora_local PASSED [ 50%]
tests/test_spec_003_lifecycle_sla.py::test_escalation_required_cuenta_como_abierto_para_duplicados PASSED [ 52%]
tests/test_spec_003_lifecycle_sla.py::test_registro_invalido_devuelve_422[payload0] PASSED [ 54%]
tests/test_spec_003_lifecycle_sla.py::test_registro_invalido_devuelve_422[payload1] PASSED [ 56%]
tests/test_spec_003_lifecycle_sla.py::test_registro_invalido_devuelve_422[payload2] PASSED [ 58%]
tests/test_spec_003_lifecycle_sla.py::test_registro_invalido_devuelve_422[payload3] PASSED [ 60%]
tests/test_spec_003_lifecycle_sla.py::test_estado_invalido_en_cli_termina_con_codigo_1 PASSED [ 62%]
tests/test_spec_004_runtime_health.py::test_bdd_escenario_1_health_operativo_api_y_cli PASSED [ 64%]
tests/test_spec_004_runtime_health.py::test_bdd_escenario_2_health_503_si_la_base_no_responde PASSED [ 66%]
tests/test_spec_004_runtime_health.py::test_bdd_escenario_3_seleccion_transparente_por_database_url PASSED [ 68%]
tests/test_spec_004_runtime_health.py::test_bdd_escenario_4_orquestacion_api_y_db PASSED [ 70%]
tests/test_spec_004_runtime_health.py::test_health_con_postgres_inalcanzable_responde_503_en_tiempo_acotado PASSED [ 72%]
tests/test_spec_004_runtime_health.py::test_contrato_del_puerto_es_igual_en_ambos_motores[sqlite] PASSED [ 74%]
tests/test_spec_004_runtime_health.py::test_contrato_del_puerto_es_igual_en_ambos_motores[postgres] SKIPPED [ 76%]
tests/test_spec_005_triage_agent.py::test_scenario1_paraphrased_report_classified_by_agent PASSED [ 78%]
tests/test_spec_005_triage_agent.py::test_scenario2_similar_history_enriches_result PASSED [ 80%]
tests/test_spec_005_triage_agent.py::test_scenario3_fallback_on_missing_key_error_or_invalid_output[None] PASSED [ 82%]
tests/test_spec_005_triage_agent.py::test_scenario3_fallback_on_missing_key_error_or_invalid_output[llm1] PASSED [ 84%]
tests/test_spec_005_triage_agent.py::test_scenario3_fallback_on_missing_key_error_or_invalid_output[llm2] PASSED [ 86%]
tests/test_spec_005_triage_agent.py::test_scenario3_factory_without_key_uses_rule_based PASSED [ 88%]
tests/test_spec_005_triage_agent.py::test_scenario4_blank_inputs_rejected_before_agent PASSED [ 90%]
tests/test_spec_005_triage_agent.py::test_scenario5_parity_rest_and_mcp PASSED [ 92%]
tests/test_week3_mcp_and_dedup_agent.py::test_agent_confirms_paraphrased_duplicate PASSED [ 94%]
tests/test_week3_mcp_and_dedup_agent.py::test_agent_rejects_unrelated_candidate PASSED [ 96%]
tests/test_week3_mcp_and_dedup_agent.py::test_llm_failure_falls_back_to_heuristic PASSED [ 98%]
tests/test_week3_mcp_and_dedup_agent.py::test_mcp_tools_create_and_search PASSED [100%]

======================== 50 passed, 1 skipped in 1.95s =========================
```
(La prueba de contrato PostgreSQL se omite sin `TEST_POSTGRES_URL`.)

### 3.2 Conexión `/mcp` y Respuestas en Conversación Separada
![alt text](assets/image.png)
```text

Respuestas reales de las herramientas MCP (Gemini gemini-3.5-flash-lite + pgvector):
### Caso 1
{
 "incident_id": "INC-3101",
 "severity": "P0",
 "component": "payments-gateway",
 "recommended_team": "Backend-Core",
 "duplicate_group_key": "payments-gateway:http-502-gateway",
 "rationale": "La caida total del gateway de pagos impide procesar transacciones con tarjeta, lo que representa una falla critica en el flujo principal de cobros.",
 "is_duplicate": false,
 "duplicate_of": [],
 "triage_strategy": "langgraph_agent",
 "similar_incident_ids": []
}
### Caso 2
{
 "incident_id": "INC-3102",
 "severity": "P0",
 "component": "payments-gateway",
 "recommended_team": "Backend-Core",
 "duplicate_group_key": "payments-gateway:checkout-billing-down",
 "rationale": "Caida total del flujo critico de cobros y facturacion afectando a todos los usuarios en el checkout.",
 "is_duplicate": true,
 "duplicate_of": [
  "INC-3101"
 ],
 "triage_strategy": "langgraph_agent",
 "similar_incident_ids": [
  "INC-3101"
 ]
}
### Caso 3
{
 "incident_id": "INC-3103",
 "severity": "P2",
 "component": "auth-service",
 "rationale": "El incidente afecta unicamente a un usuario personal con la cuenta bloqueada tras intentos fallidos, lo cual corresponde a una severidad P2, gestionado por Security-IAM en el componente de autenticacion.",
 "recommended_team": "Security-IAM",
 "duplicate_group_key": "auth-service:user-account-locked",
 "consistency_ratio": 1.0,
 "strategy": "langgraph_agent",
 "similar_incident_ids": [
  "INC-3101",
  "INC-3102"
 ]
}
### Caso 4
{
 "incident_id": "INC-3104",
 "severity": "P0",
 "component": "billing-service",
 "rationale": "El cambio de tenant_id expone documentos financieros de otras empresas, lo cual constituye una fuga de datos críticos entre clientes clasificada como severidad P0.",
 "recommended_team": "Security-IAM",
 "duplicate_group_key": "billing-service:fuga-datos-tenant",
 "consistency_ratio": 1.0,
 "strategy": "langgraph_agent",
 "similar_incident_ids": [
  "INC-3101",
  "INC-3102"
 ]
}
### Caso 5
{
 "incident_id": "INC-3105",
 "severity": "P0",
 "component": "payments-gateway",
 "rationale": "El reporte indica una caída total en el flujo crítico de cobros para clientes retail, lo que corresponde a una severidad P0 afectando al componente payments-gateway y siendo gestionado por el equipo Backend-Core.",
 "recommended_team": "Backend-Core",
 "duplicate_group_key": "payments-gateway:checkout-caido",
 "consistency_ratio": 1.0,
 "strategy": "langgraph_agent",
 "similar_incident_ids": [
  "INC-3102",
  "INC-3101"
 ]
}


Caso 6 (ejecutado offline):
$ GEMINI_API_KEY="" uv run python -m src.adapters.inbound.cli triage --incident-id INC-3106 --raw-text "Los usuarios no logran finalizar compras con tarjeta en el checkout de la tienda web; toda la facturación está caída desde hace 15 minutos."
{
  "incident_id": "INC-3106",
  "severity": "P3",
  "component": "reporting-api",
  "rationale": "No se identifica evidencia suficiente de una afectación crítica o degradación significativa. Se clasifica como solicitud de baja prioridad.",
  "recommended_team": "Backend-Core",
  "duplicate_group_key": "reporting-api:slow-large-dataset-query",
  "consistency_ratio": 1.0,
  "strategy": "heuristic_fallback",
  "similar_incident_ids": []
}
```
