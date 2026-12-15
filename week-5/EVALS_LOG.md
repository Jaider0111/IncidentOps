# Bitácora de Evaluación de Agentes (*Graders & Evals*) — Semana 4 (`EVALS_LOG.md`)
**Estudiante(s)**: `Jaider Andrés Pinto Pinto`
**Fecha**: `2026-12-10`
**Modelos Utilizados (`GEMINI_MODEL` / `GEMINI_JUDGE_MODEL` / `GEMINI_EMBEDDING_MODEL`)**: `gemini-3.5-flash-lite / gemini-3.5-flash (dedup y baseline de triaje) · gemini-3.8-flash (agente de triaje y los 4 casos re-juzgados) / gemini-embedding-001`
**Servidor MLflow (`MLFLOW_TRACKING_URI`)**: `http://localhost:5000`

---
## 1. Comparación Cuantitativa: *Baseline* Determinista vs. Agentes LangGraph (MLflow 3)
### 1.1 Deduplicación (`incidentops-dedup-evals` — 8 casos)
| Corrida en MLflow | `duplicate_decision_exact/mean` | `short_circuit_strategy/mean` | `dedup_rationale_groundedness/mean` | Observaciones Clave por Caso |
| :--- | :---: | :---: | :---: | :--- |
| `dedup_heuristic_baseline` | 0.375 | 0.000 | 0.000 | Solo acierta los que comparten clave de reglas (INC-1006, INC-3101, INC-1008). Falsos positivos en las dos trampas (INC-3203→INC-1002, INC-4101→INC-1005) y en los únicos (→INC-1003); su rationale genérico ("Misma clave de duplicado.") siempre es `no` para el juez. |
| `dedup_langgraph_agent` | 0.750 | 0.500 | 0.500 (4/8) | Acierta INC-3202 (paráfrasis) y la trampa INC-3203, pero el juez detectó que su rationale inventa un "HTTP 502" ausente del reporte. 3/8 casos degradaron a `heuristic_fallback` por 503 del LLM (INC-1008 quedó como acierto "de rebote"). El cortocircuito nunca se activa: con `min_similarity=0.50`, textos no relacionados puntúan 0.53–0.69. En corridas previas idénticas la exactitud llegó a 0.875: el sistema no es determinista. |

### 1.2 Triaje (`incidentops-triage-evals` — 10 casos)
| Corrida en MLflow | `severity_exact_match/mean` | `team_exact_match/mean` | `domain_contract_and_strategy/mean` | `triage_rationale_quality/mean` | Observaciones Clave por Caso |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `triage_rules_baseline` | 0.700 | 0.900 | 0.000 | 0.300 (3/10) | Perfecto en TRIAGE-01..07 (las reglas se escribieron para esos textos). Falla las paráfrasis: TRIAGE-08 y 09 salen P3 (caída de cobros sin "502") y TRIAGE-10 sale P3/Backend-Core. Contrato 0.0 por diseño (`heuristic_baseline`). El juez castiga sus rationales plantilla, incluso en aciertos. |
| `triage_langgraph_agent` | 0.800 | 1.000 | 1.000 | 0.400 (4/10) | Acierta las paráfrasis TRIAGE-08/09 (P0, usando INC-1001 del historial) y todos los equipos. Falla severidad en TRIAGE-03 (P3 en vez de P2: trata la lentitud como "molestia menor") y TRIAGE-10 (P0 en vez de P1: sobredimensiona 35 % de timeouts). Corrida repetida: en la primera, 5/10 casos degradaron al fallback por 503 (contrato 0.5) y el juez se quedó sin cuota. |

---
## 2. Auditoría de Calibración Humano-vs-Juez (`triage_rationale_quality` sobre `triage_langgraph_agent`)

| Caso | Severidad / Equipo Obtenidos | Veredicto Humano (`yes`/`no`) | Veredicto Juez LLM (`yes`/`no`) | ¿Acuerdo? | Comentario Crítico / Motivo de Desacuerdo |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `TRIAGE-01` | P0 / Backend-Core | yes | no | ❌ | Cita el 502 y "ningún comercio puede cobrar"; el equipo es obvio para pagos. El juez exige que nombre el equipo (criterio 3 literal): falso negativo. |
| `TRIAGE-02` | P2 / Security-IAM | yes | yes | ✅ | Ignora el "hoy mismo", justifica P2 por alcance (un usuario) y nombra Security-IAM. |
| `TRIAGE-03` | P3 / Backend-Core | no | no | ✅ | Llama "molestia menor" a 4.5 s con >10k órdenes; según la política, lentitud sin errores es P2. El juez coincide, pero **por el motivo equivocado**: lo rechaza por no nombrar el equipo y no detecta que la severidad contradice la política. |
| `TRIAGE-04` | P3 / Backend-Core | yes | no | ❌ | Solicitud cosmética bien argumentada; no nombra el equipo, pero no hay ambigüedad. FN del juez. |
| `TRIAGE-05` | P1 / Data-DBA | yes | yes | ✅ | 94 % de conexiones y timeouts → degradación grave; menciona "equipo de base de datos". |
| `TRIAGE-06` | P0 / Security-IAM | yes | yes | ✅ | Identifica la fuga entre organizaciones vía `company_id` sin palabras de prisa. |
| `TRIAGE-07` | P3 / Platform-SRE | yes | yes | ✅ | Staging, 14 días, mantenimiento preventivo de SRE. |
| `TRIAGE-08` | P0 / Backend-Core | yes | no | ❌ | "Facturación y pasarela totalmente caídas" está respaldado por el reporte; no nombra equipo. FN del juez. |
| `TRIAGE-09` | P0 / Backend-Core | yes | no | ❌ | Usa el historial de pagos (INC-1001) como pide el caso; no nombra equipo. FN del juez. |
| `TRIAGE-10` | P0 / Platform-SRE | no | no | ✅ | Convierte "35 % de timeouts" en "caída o degradación masiva de flujos críticos" (exagera y no está en el reporte) para sostener un P0 que la política ubica en P1. |

### Matriz de Confusión 2×2 y Análisis del Juez
- **TP** (Humano=`yes`, Juez=`yes`): `4` | **TN** (Humano=`no`, Juez=`no`): `2`
- **FP del juez** (Humano=`no`, Juez=`yes`): `0` | **FN del juez** (Humano=`yes`, Juez=`no`): `4`
- **Acuerdo simple (`(TP + TN) / 10`)**: `60 %`. *Kappa de Cohen*: $p_o = 0.60$, $p_e = 0.8\cdot0.4 + 0.2\cdot0.6 = 0.44$, $\kappa = \frac{0.60 - 0.44}{1 - 0.44} \approx 0.29$ (acuerdo bajo, apenas por encima del azar: el juez **todavía no es confiable** como criterio de aceptación).
- **Lectura**: el juez es **estricto, no indulgente**: 0 falsos positivos y 4 falsos negativos, todos por el mismo motivo (criterio 3 exige mencionar el equipo de forma explícita). Además, uno de sus aciertos (TRIAGE-03) es por la razón equivocada: el 60 % de acuerdo sobreestima su calidad real. La causa de fondo está en dos lados: la rúbrica es demasiado literal y el prompt del agente nunca le pide justificar el equipo, así que el agente casi nunca lo hace.
- **Propuesta de mejora concreta a la rúbrica del juez**: reescribir el criterio 3 como *"La elección del equipo es coherente con el componente y el problema descritos; no es necesario nombrarlo si la asignación es inequívoca (pagos → Backend-Core, certificados/Kubernetes → Platform-SRE, bases de datos → Data-DBA, accesos/fugas → Security-IAM)"*, agregar 2–3 ejemplos *few-shot* etiquetados por humanos (uno de rationale breve pero correcto = `yes`, uno que exagera el impacto = `no`), y volver a calibrar con al menos 20 casos para que κ sea estable. En paralelo, ajustar `SYSTEM_PROMPT` del agente para que el rationale justifique explícitamente severidad **y** equipo.

---
## 3. Análisis Arquitectónico y Metodológico
1. **Elección de Plataforma (`ADR-006`)**: MLflow 3 autohospedado fue la única opción que cumple las tres restricciones: Apache 2.0 sin funciones bloqueadas (LangSmith solo es gratis en la nube y su autohospedaje es *Enterprise* sobre Kubernetes), **un** contenedor que encaja en el Compose de ADR-004 (Langfuse necesita 6–7 contenedores con ClickHouse, Redis y MinIO) y un solo SDK con `@scorer` y `make_judge` nativo sobre `gemini:/` (Phoenix está bajo Elastic License 2.0 y reparte el SDK en varios paquetes). Ruff (`TID251`) prohíbe `mlflow` en `src/domain/`, `src/application/` y `src/adapters/inbound/` (se verificó: importarlo allí da 3 errores), de modo que la evaluación vive en `evals/` como cliente de los adaptadores de salida y nunca se filtra al núcleo.
2. **Sesgos del *LLM-as-a-Judge***: separar `GEMINI_JUDGE_MODEL` de `GEMINI_MODEL` reduce el sesgo de auto-preferencia (un modelo tiende a aprobar textos con su propio estilo); aquí el agente es `flash-lite` y los jueces `3.5-flash`/`3.8-flash`, de la misma familia, así que el sesgo se atenúa pero no se elimina. `generate_rationale_first=True` obliga al juez a razonar contra cada criterio antes de emitir `yes`/`no`, lo que limita el sesgo de verbosidad: el juez aplicó los mismos criterios a rationales breves y extensos, y rechazó por el criterio 3 algunos bien escritos y detallados (TRIAGE-09, TRIAGE-10). El acuerdo simple engaña cuando casi todo es `yes`: con 7 de 8 veredictos humanos `yes`, un juez que siempre dijera `yes` tendría 87.5 % de acuerdo sin evaluar nada (κ = 0); por eso se reporta κ.
3. **Orden Causal (`ADR-006` → Constitución → Spec Kit `006`)**: ADR-006 fijó la plataforma y el aislamiento; `/speckit-constitution` lo convirtió en el principio VI (v1.3.0) **antes** de especificar, de modo que `mlflow` y `db-eval` no aparecieran como violaciones. `/speckit-clarify` fijó: igualdad exacta sin crédito parcial, que el contrato también falle con `heuristic_baseline`/`heuristic_fallback`, que el juez **no vea** las etiquetas esperadas (para medir justificación y no exactitud, y no sesgar la calibración), el formato `gemini:/` y el historial aislado. `/speckit-analyze` (`docs/speckit-analyze-006.md`) detectó antes de implementar que el inspector asumía campos de duplicados (HIGH, se generalizó), que la guía usa `strategy_name` cuando en este repo el parámetro es `strategy` (habría dado `TypeError`) y que la cuota diaria del juez alcanzaba justo para una corrida (de ahí `--skip-judge`, `--only` y un hilo por evaluación). Este último riesgo se materializó.

---
## 4. Evidencia de Verificación
### 4.1 Análisis Estático (`uv run ruff check src/ evals/ tests/`) y Suite *Offline* (`uv run pytest -v`)
```text
$ uv run ruff check src/ evals/ tests/
All checks passed!

$ uv run pytest -v
============================= test session starts ==============================
platform linux -- Python 3.13.18, pytest-9.2.0, pluggy-1.7.0 -- /root/w4/.venv/bin/python
cachedir: .pytest_cache
rootdir: /root/w4
configfile: pyproject.toml
testpaths: tests
plugins: langsmith-0.16.4, anyio-4.16.0
collecting ... collected 84 items

tests/test_spec_001_triage.py::test_bdd_escenario_1_caida_http_502_en_pasarela_de_pagos_es_p0 PASSED [  1%]
tests/test_spec_001_triage.py::test_bdd_escenario_2_cuenta_bloqueada_con_hoy_es_p2_sin_falso_p0 PASSED [  2%]
tests/test_spec_001_triage.py::test_bdd_escenario_3_entradas_vacias_se_rechazan_con_422[payload0] PASSED [  3%]
tests/test_spec_001_triage.py::test_bdd_escenario_3_entradas_vacias_se_rechazan_con_422[payload1] PASSED [  4%]
tests/test_spec_001_triage.py::test_bdd_escenario_3_entradas_vacias_se_rechazan_con_422[payload2] PASSED [  5%]
tests/test_spec_001_triage.py::test_bdd_escenario_4_paridad_cli_devuelve_el_mismo_triaje_en_json PASSED [  7%]
tests/test_spec_001_triage.py::test_bdd_escenario_4b_cli_con_entrada_vacia_termina_con_codigo_1 PASSED [  8%]
tests/test_spec_002_summary.py::test_bdd_escenario_1_resumen_global_excluye_resueltos PASSED [  9%]
tests/test_spec_002_summary.py::test_bdd_escenario_2_resumen_filtrado_por_componente PASSED [ 10%]
tests/test_spec_002_summary.py::test_bdd_escenario_3_sin_incidentes_activos_devuelve_resumen_vacio PASSED [ 11%]
tests/test_spec_002_summary.py::test_bdd_escenario_4_paridad_cli_summary PASSED [ 13%]
tests/test_spec_002_summary.py::test_bdd_escenario_4b_cli_rechaza_reference_time_invalido PASSED [ 14%]
tests/test_spec_002_summary.py::test_bdd_api_rechaza_componente_vacio_con_422 PASSED [ 15%]
tests/test_spec_002_summary.py::test_sqlite_repository_cumple_incident_repository_port PASSED [ 16%]
tests/test_spec_002_summary.py::test_sqlite_repository_find_open_duplicates_ignora_resueltos PASSED [ 17%]
tests/test_spec_002_summary.py::test_bdd_borde_reference_time_con_zona_horaria_se_rechaza PASSED [ 19%]
tests/test_spec_002_summary.py::test_bdd_borde_reference_time_anterior_a_la_creacion_se_rechaza PASSED [ 20%]
tests/test_spec_002_summary.py::test_bdd_borde_cli_componente_vacio_termina_con_codigo_1 PASSED [ 21%]
tests/test_spec_002_summary.py::test_rendimiento_consulta_filtrada_sobre_10000_incidentes PASSED [ 22%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_1_registro_inicial_sin_duplicados PASSED [ 23%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_2_duplicado_abierto_ignora_resueltos PASSED [ 25%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_3_auditoria_sla_horario_habil PASSED [ 26%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_4_sla_inexistente_404_y_anterior_422 PASSED [ 27%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_5_paridad_cli_create_y_sla PASSED [ 28%]
tests/test_spec_003_lifecycle_sla.py::test_valores_por_defecto_id_generado_fecha_del_reloj_y_estado_open PASSED [ 29%]
tests/test_spec_003_lifecycle_sla.py::test_fechas_con_zona_horaria_se_normalizan_a_hora_local PASSED [ 30%]
tests/test_spec_003_lifecycle_sla.py::test_escalation_required_cuenta_como_abierto_para_duplicados PASSED [ 32%]
tests/test_spec_003_lifecycle_sla.py::test_registro_invalido_devuelve_422[payload0] PASSED [ 33%]
tests/test_spec_003_lifecycle_sla.py::test_registro_invalido_devuelve_422[payload1] PASSED [ 34%]
tests/test_spec_003_lifecycle_sla.py::test_registro_invalido_devuelve_422[payload2] PASSED [ 35%]
tests/test_spec_003_lifecycle_sla.py::test_registro_invalido_devuelve_422[payload3] PASSED [ 36%]
tests/test_spec_003_lifecycle_sla.py::test_estado_invalido_en_cli_termina_con_codigo_1 PASSED [ 38%]
tests/test_spec_004_runtime_health.py::test_bdd_escenario_1_health_operativo_api_y_cli PASSED [ 39%]
tests/test_spec_004_runtime_health.py::test_bdd_escenario_2_health_503_si_la_base_no_responde PASSED [ 40%]
tests/test_spec_004_runtime_health.py::test_bdd_escenario_3_seleccion_transparente_por_database_url PASSED [ 41%]
tests/test_spec_004_runtime_health.py::test_bdd_escenario_4_orquestacion_api_y_db PASSED [ 42%]
tests/test_spec_004_runtime_health.py::test_health_con_postgres_inalcanzable_responde_503_en_tiempo_acotado PASSED [ 44%]
tests/test_spec_004_runtime_health.py::test_contrato_del_puerto_es_igual_en_ambos_motores[sqlite] PASSED [ 45%]
tests/test_spec_004_runtime_health.py::test_contrato_del_puerto_es_igual_en_ambos_motores[postgres] SKIPPED [ 46%]
tests/test_spec_005_triage_agent.py::test_scenario1_paraphrased_report_classified_by_agent PASSED [ 47%]
tests/test_spec_005_triage_agent.py::test_scenario2_similar_history_enriches_result PASSED [ 48%]
tests/test_spec_005_triage_agent.py::test_scenario3_fallback_on_missing_key_error_or_invalid_output[None] PASSED [ 50%]
tests/test_spec_005_triage_agent.py::test_scenario3_fallback_on_missing_key_error_or_invalid_output[llm1] PASSED [ 51%]
tests/test_spec_005_triage_agent.py::test_scenario3_fallback_on_missing_key_error_or_invalid_output[llm2] PASSED [ 52%]
tests/test_spec_005_triage_agent.py::test_scenario3_factory_without_key_uses_rule_based PASSED [ 53%]
tests/test_spec_005_triage_agent.py::test_scenario4_blank_inputs_rejected_before_agent PASSED [ 54%]
tests/test_spec_005_triage_agent.py::test_scenario5_parity_rest_and_mcp PASSED [ 55%]
tests/test_week3_mcp_and_dedup_agent.py::test_agent_confirms_paraphrased_duplicate PASSED [ 57%]
tests/test_week3_mcp_and_dedup_agent.py::test_agent_rejects_unrelated_candidate PASSED [ 58%]
tests/test_week3_mcp_and_dedup_agent.py::test_llm_failure_falls_back_to_heuristic PASSED [ 59%]
tests/test_week3_mcp_and_dedup_agent.py::test_mcp_tools_create_and_search PASSED [ 60%]
tests/test_week4_dedup_evals.py::test_load_seed_corpus_has_8_canonical_incidents_without_reserved_duplicates PASSED [ 61%]
tests/test_week4_dedup_evals.py::test_seed_eval_corpus_with_in_memory_doubles PASSED [ 63%]
tests/test_week4_dedup_evals.py::test_resolve_eval_database_url_accepts_db_eval PASSED [ 64%]
tests/test_week4_dedup_evals.py::test_resolve_eval_database_url_reads_environment PASSED [ 65%]
tests/test_week4_dedup_evals.py::test_resolve_eval_database_url_rejects_unsafe_targets[] PASSED [ 66%]
tests/test_week4_dedup_evals.py::test_resolve_eval_database_url_rejects_unsafe_targets[   ] PASSED [ 67%]
tests/test_week4_dedup_evals.py::test_resolve_eval_database_url_rejects_unsafe_targets[postgresql://incidentops:incidentops@localhost:5432/incidentops] PASSED [ 69%]
tests/test_week4_dedup_evals.py::test_resolve_eval_database_url_rejects_unsafe_targets[postgresql://incidentops:incidentops@localhost:5433/incidentops] PASSED [ 70%]
tests/test_week4_dedup_evals.py::test_resolve_eval_database_url_rejects_unsafe_targets[sqlite:///incidentops_eval.db] PASSED [ 71%]
tests/test_week4_dedup_evals.py::test_resolve_eval_database_url_rejects_same_url_as_application PASSED [ 72%]
tests/test_week4_dedup_evals.py::test_golden_dataset_has_8_balanced_valid_cases PASSED [ 73%]
tests/test_week4_dedup_evals.py::test_duplicate_decision_exact_yes_and_no PASSED [ 75%]
tests/test_week4_dedup_evals.py::test_short_circuit_strategy_yes_and_no PASSED [ 76%]
tests/test_week4_dedup_evals.py::test_build_judge_uses_gemini_uri_without_network PASSED [ 77%]
tests/test_week4_dedup_evals.py::test_build_judge_reads_env PASSED       [ 78%]
tests/test_week4_dedup_evals.py::test_predict_fn_signature_matches_dataset_inputs PASSED [ 79%]
tests/test_week4_dedup_evals.py::test_normalize_strategy PASSED          [ 80%]
tests/test_week4_dedup_evals.py::test_agent_predict_fn_detects_lexical_duplicate_offline PASSED [ 82%]
tests/test_week4_dedup_evals.py::test_agent_predict_fn_short_circuits_without_llm_call PASSED [ 83%]
tests/test_week4_dedup_evals.py::test_agent_predict_fn_reports_heuristic_fallback PASSED [ 84%]
tests/test_week4_dedup_evals.py::test_render_experiment_markdown_formats_comparison_and_cases PASSED [ 85%]
tests/test_week4_dedup_evals.py::test_render_experiment_markdown_without_runs PASSED [ 86%]
tests/test_week4_triage_evals.py::test_bdd_escenario_1_conjunto_de_referencia_valido_y_con_cobertura_completa PASSED [ 88%]
tests/test_week4_triage_evals.py::test_bdd_escenario_2_exactitud_de_severidad_y_de_equipo PASSED [ 89%]
tests/test_week4_triage_evals.py::test_bdd_escenario_3_contrato_del_dominio_y_degradacion_detectados[outputs0-severidad fuera del dominio] PASSED [ 90%]
tests/test_week4_triage_evals.py::test_bdd_escenario_3_contrato_del_dominio_y_degradacion_detectados[outputs1-equipo fuera del dominio] PASSED [ 91%]
tests/test_week4_triage_evals.py::test_bdd_escenario_3_contrato_del_dominio_y_degradacion_detectados[outputs2-heuristic_fallback] PASSED [ 92%]
tests/test_week4_triage_evals.py::test_bdd_escenario_3_contrato_del_dominio_y_degradacion_detectados[outputs3-heuristic_baseline] PASSED [ 94%]
tests/test_week4_triage_evals.py::test_bdd_escenario_3_contrato_del_dominio_y_degradacion_detectados[outputs4-se esperaba 'langgraph_agent'] PASSED [ 95%]
tests/test_week4_triage_evals.py::test_bdd_escenario_3b_salida_valida_del_agente_cumple_el_contrato PASSED [ 96%]
tests/test_week4_triage_evals.py::test_bdd_escenario_4_juez_configurable_y_sin_red PASSED [ 97%]
tests/test_week4_triage_evals.py::test_bdd_escenario_5_predict_fn_de_baseline_y_agente_offline PASSED [ 98%]
tests/test_week4_triage_evals.py::test_bdd_escenario_5b_dos_corridas_nombradas_en_mlflow_simulado PASSED [100%]

======================== 83 passed, 1 skipped in 2.27s =========================
```
### 4.2 Salidas de Consola de las Corridas en MLflow (`run_dedup_eval` y `run_triage_eval`)
```text
$ uv run --env-file .env python -m evals.run_dedup_eval
=== Resumen comparativo (incidentops-dedup-evals @ http://localhost:5000) ===
dedup_heuristic_baseline: dedup_rationale_groundedness/mean=0.000, duplicate_decision_exact/mean=0.375, short_circuit_strategy/mean=0.000
dedup_langgraph_agent: dedup_rationale_groundedness/mean=0.429, duplicate_decision_exact/mean=0.750, short_circuit_strategy/mean=0.500

$ uv run --env-file .env python -m evals.run_triage_eval
WARNING mlflow.genai.evaluation.harness: Some scorer invocations failed during evaluation. Failure summary: 'triage_rationale_quality': 9/10 failed.   # cuota diaria del juez agotada (corrida del agente)
=== Resumen comparativo (incidentops-triage-evals @ http://localhost:5000) ===
triage_rules_baseline: domain_contract_and_strategy/mean=0.000, severity_exact_match/mean=0.700, team_exact_match/mean=0.900, triage_rationale_quality/mean=0.222
triage_langgraph_agent: domain_contract_and_strategy/mean=0.500, severity_exact_match/mean=0.800, team_exact_match/mean=1.000, triage_rationale_quality/mean=0.000

$ GEMINI_JUDGE_MODEL=gemini-3.8-flash uv run --env-file .env python -m evals.run_triage_eval --only triage_langgraph_agent
=== Resumen comparativo (incidentops-triage-evals @ http://localhost:5000) ===
triage_langgraph_agent: domain_contract_and_strategy/mean=1.000, severity_exact_match/mean=0.800, team_exact_match/mean=1.000, triage_rationale_quality/mean=0.375

$ uv run --env-file .env python -m evals.rejudge_missing --experiment incidentops-triage-evals --judge-model gemini-3.8-flash
triage_langgraph_agent INC-1005 triage_rationale_quality=yes
triage_langgraph_agent INC-1003 triage_rationale_quality=no
triage_rules_baseline INC-1007 triage_rationale_quality=yes

$ uv run --env-file .env python -m evals.rejudge_missing --experiment incidentops-dedup-evals --judge-model gemini-3.8-flash
dedup_langgraph_agent INC-1006 dedup_rationale_groundedness=yes

# Métricas finales del juez en MLflow: triage_rules_baseline 0.300 · triage_langgraph_agent 0.400 · dedup_heuristic_baseline 0.000 · dedup_langgraph_agent 0.500
```
En `http://localhost:5000` (perfil `eval` levantado en el equipo local) se verificaron los experimentos `incidentops-dedup-evals` e `incidentops-triage-evals` con sus corridas nombradas. El detalle caso por caso exportado con `evals.inspect_eval` está en `evals/dedup_report.md` y `evals/triage_report.md` (ignorados por Git).
