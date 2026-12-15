# Bitácora — Práctica Guiada Semana 4 (Evals de `LangGraphDuplicateDetector` con MLflow 3)

**Agent harness:** Claude Code (la guía usa OpenCode; *Plan → Build* = modo Plan con `Shift+Tab` y luego edición).
**Fecha:** 2026-12-10 · **MLflow:** 3.18.1 · **Agente:** `gemini-3.5-flash-lite` · **Embeddings:** `gemini-embedding-001` (768) · **Juez:** `gemini-3.5-flash`

## 1. Qué se construyó

| Bloque | Archivo | Notas |
| --- | --- | --- |
| 1.1 | `docker-compose.yml` | Servicios `db-eval` (:5433, `incidentops_eval`) y `mlflow` (:5000) bajo `profiles: ["eval"]`; volúmenes `postgres_eval_data` y `mlflow_data`. `docker compose up -d` sigue levantando solo `db` + `api`. |
| 1.1 | `.env.example`, `pyproject.toml` | `EVAL_DATABASE_URL`, `GEMINI_JUDGE_MODEL`, `MLFLOW_TRACKING_URI`; `uv add "mlflow>=3.14.0"` (resolvió 3.18.1). |
| 1.1 | `src/{domain,application,adapters/inbound}/ruff.toml` | `"mlflow"` en `banned-api` (verificado: importarlo ahí da `TID251`). Único cambio dentro de `src/`. |
| 1.2 | `evals/seed_corpus.py` | Guarda `resolve_eval_database_url()` (PostgreSQL + base `*_eval` + distinta de `DATABASE_URL`), `TRUNCATE` en db-eval y siembra de los 8 canónicos (sin INC-1006 ni INC-1008). |
| 2.1 | `evals/datasets/dedup_golden.json` | 8 casos, 2 por categoría. |
| 2.2 | `evals/scorers/dedup_scorers.py`, `evals/run_dedup_eval.py` | `duplicate_decision_exact`, `short_circuit_strategy`, juez `dedup_rationale_groundedness` (`make_judge`, `gemini:/…`, `generate_rationale_first=True`) y las dos corridas nombradas. |
| 2.3 | `evals/inspect_eval.py` | Tabla comparativa + detalle caso por caso; `render_experiment_markdown()` es pura. |
| 2.4 | `tests/test_week4_dedup_evals.py` | 22 pruebas offline (sin Gemini, Docker ni MLflow server). |

## 2. Decisiones y adaptaciones (el código de la Semana 3 no es idéntico al de la guía)

1. **Vocabulario de `strategy`.** `LangGraphDuplicateDetector` (Semana 3) devuelve `langgraph_agent` tanto si verificó con el LLM como si no hubo candidatos, y `heuristic` si cayó al fallback. Como no se toca `src/`, el runner envuelve el índice semántico en `RecordingSemanticSearch` (anota los candidatos de la búsqueda, por hilo) y `normalize_strategy()` traduce: sin candidatos → `semantic_short_circuit`; con candidatos → `langgraph_semantic_agent`; `heuristic` en el agente → `heuristic_fallback`; baseline → `heuristic_baseline`.
2. **`PgVectorIncidentSemanticStore(dsn, embed)`**: en este repo recibe el embedder como segundo argumento (no `dsn=`); `seed_corpus.build_semantic_store()` lo arma con `gemini_embedder()`.
3. **`duplicate_group_key` de los casos del golden** = la clave que asigna `triage_rules.classify_incident_report()` al texto entrante. Así el baseline compite con lo que realmente vería en producción (por eso falla en las trampas y en INC-3202).
4. **INC-3202/INC-3203** no existían en el repo: INC-3202 reutiliza el texto del caso INC-3106 de `TRIAGE_AGENT_LOG.md`; INC-3203, INC-4101, INC-4102 e INC-4103 se redactaron según la tabla de la guía.
5. **Autolog de Gemini desactivado** en el runner (`mlflow.gemini.autolog(disable=True)`): los nodos de LangGraph generaban trazas sueltas y MLflow asociaba los scorers a la traza equivocada.
6. **`judge.aggregations = ["mean"]`**: en MLflow 3.18 `make_judge` deja la lista vacía y `dedup_rationale_groundedness/mean` no aparecía en las métricas.
7. **Juez `gemini-3.5-flash`**: `gemini-2.5-flash` respondió *"no longer available to new users"*. El plan gratuito de `gemini-3.5-flash` permite **20 solicitudes/día**; una corrida completa usa 16 (8 por corrida).
8. `MLFLOW_GENAI_EVAL_MAX_WORKERS=2` y telemetría de MLflow desactivada por defecto en el runner.

## 3. Resultados (corridas reales: Gemini + pgvector en db-eval)

Corrida oficial (2026-12-10 11:40, clave nueva, juez `gemini-3.5-flash`), exportada en `evals/dedup_report.md`:

| Métrica | `dedup_heuristic_baseline` | `dedup_langgraph_agent` |
| --- | ---: | ---: |
| `duplicate_decision_exact/mean` | 0.375 | 0.750 |
| `short_circuit_strategy/mean` | 0.000 | 0.500 |
| `dedup_rationale_groundedness/mean` | 0.000 | 0.500 (4 *yes* / 4 *no*)* |

\* INC-1006 quedó sin veredicto por *timeout* y se re-juzgó después con `evals/rejudge_missing.py` y `gemini-3.8-flash`.

Corridas anteriores del mismo día (misma configuración) dieron al agente 0.750–0.875 de exactitud y 0.500–0.750 en estrategia: **el sistema no es determinista** y una sola corrida no basta para concluir.

Detalle por caso de la corrida oficial:

| Caso | Baseline | Agente | Juez (agente) | Observación |
| --- | --- | --- | --- | --- |
| INC-1006 (léxico) | ✅ INC-1001 | ✅ INC-1001 | yes* | Similitud 0.91. |
| INC-3101 (léxico) | ✅ INC-1001 | ✅ INC-1001 | yes | Similitud 0.96. |
| INC-1008 (parafraseado) | ✅ INC-1003 | ✅ pero por `heuristic_fallback` | no | Acierto "de rebote": el LLM falló y la clave de reglas coincidió. |
| INC-3202 (parafraseado) | ❌ INC-1003 | ✅ INC-1001 | **no** | Decisión correcta, pero el rationale (en inglés) afirma "HTTP 502", que el reporte no menciona: el juez detectó una **alucinación** que los scorers deterministas no ven. |
| INC-3203 (trampa) | ❌ INC-1002 | ✅ no duplicado | yes | Distinguió OOM de Redis/JWT del 502 de pagos. |
| INC-4101 (trampa) | ❌ INC-1005 | ❌ INC-1005 por `heuristic_fallback` | no | En otra corrida el LLM sí lo descartó; aquí degradó y heredó el falso positivo del baseline. |
| INC-4102 (único) | ❌ INC-1003 | ✅ no duplicado, sin cortocircuito | yes | Pasó por el LLM (similitudes 0.53–0.63). |
| INC-4103 (único) | ❌ INC-1003 | ❌ INC-1003 por `heuristic_fallback` | no | Falso positivo heredado del fallback. |

Hallazgos:
- **Cortocircuito nunca activo**: con `gemini-embedding-001` a 768 dims, textos no relacionados puntúan 0.53–0.69, así que `min_similarity=0.50` no corta y cada incidente único paga una llamada al LLM.
- **Degradación silenciosa**: 3 de 8 casos cayeron a `heuristic_fallback` (el detector de `src/` traga la excepción; probable 503/429 de `gemini-3.5-flash-lite`). La exactitud lo oculta en INC-1008; `short_circuit_strategy` lo expone.

## 4. Plenaria de cierre

1. **¿Dónde marcó diferencia `LangGraphDuplicateDetector`?** En los casos donde la clave de reglas agrupa mal: el parafraseado INC-3202 (el agente encontró INC-1001; el baseline, INC-1003), la trampa INC-3203 y el único INC-4102. La exactitud pasó de 0.375 a 0.750. El agente falló justo cuando el LLM no respondió: en INC-4101 e INC-4103 degradó a `heuristic_fallback` y heredó los falsos positivos del baseline. pgvector siempre trajo el candidato correcto primero en los duplicados reales (0.81–0.96), pero también candidatos irrelevantes por encima de 0.50.

2. **¿Qué aporta `short_circuit_strategy`?** Mide la ruta, no solo la respuesta. Con la exactitud sola, INC-1008 cuenta como acierto aunque lo resolvió el fallback y no el agente, e INC-4102 cuenta como acierto aunque pagó una llamada al LLM que debía evitarse. Esta métrica revela dos regresiones invisibles para `is_duplicate`: **costo** (el cortocircuito nunca se activa porque `min_similarity=0.50` es demasiado bajo para `gemini-embedding-001`; textos no relacionados puntúan 0.53–0.69, por lo que conviene calibrarlo cerca de 0.70 mediante un ADR) y **degradación silenciosa** (3 de 8 casos cayeron al fallback sin que el servicio lo reportara).

3. **¿Confío ciegamente en `dedup_rationale_groundedness`?** No. Acertó en lo importante: marcó *no* la justificación de INC-3202, que tenía la decisión correcta pero inventaba un "HTTP 502" ausente del reporte, algo que ningún scorer determinista detecta, y rechazó los rationales genéricos del fallback. Pero mide la justificación y no la decisión: penalizó en bloque al baseline por "Misma clave de duplicado." incluso en sus aciertos, y en INC-1006 no emitió veredicto a la primera (*timeout*; se re-juzgó después). Además, juez (`gemini-3.5-flash`) y agente (`gemini-3.5-flash-lite`) son de la misma familia, así que el sesgo de auto-preferencia no está descartado; `gemini-2.5-flash`, el juez sugerido, ya no está disponible para cuentas nuevas. Sus veredictos deben calibrarse contra una revisión humana antes de usarlos como criterio de aceptación.

4. **Puente al trabajo autónomo.** El mismo patrón (golden dataset + scorers deterministas + juez con rúbrica, calibrado contra juicio humano) se aplicará a `LangGraphTriageAgent` frente a `RuleBasedTriageClassifier`, precedido por ADR-006 y la tubería de Spec Kit. Dado que el sistema no es determinista (la exactitud del agente varió entre 0.750 y 0.875 en corridas idénticas), conviene repetir cada evaluación varias veces y comparar rangos, no una sola cifra.

## 5. Verificación

```text
$ uv run ruff check src/ evals/ tests/
All checks passed!
$ uv run pytest -q
72 passed, 1 skipped
$ docker compose --profile eval config -q && echo "Compose OK"
Compose OK
```

El perfil `eval` (`db-eval` + `mlflow` con `ghcr.io/mlflow/mlflow:v3.18.0`) se levantó en el equipo local y la UI respondió en http://localhost:5000. Las corridas de esta bitácora se hicieron en un entorno en la nube con `uv run mlflow server` (misma versión 3.18), porque allí `ghcr.io` está bloqueado.
