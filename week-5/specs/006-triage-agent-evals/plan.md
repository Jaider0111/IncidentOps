# Implementation Plan: 006-triage-agent-evals

**Spec**: [spec.md](spec.md) · **ADR**: ADR-006 · **Constitución**: v1.3.0 · **Fecha**: 2026-12-10

## Summary

Suite de evaluación de triaje en `evals/`, paralela a la de duplicados de la práctica guiada: conjunto de referencia JSON, tres scorers `@scorer` y un juez `make_judge`, y un runner que ejecuta dos corridas nombradas en MLflow 3 contra el corpus aislado de `db-eval`. Se reutilizan `evals/seed_corpus.py` y `evals/inspect_eval.py`; no se toca `src/`.

## Technical Context

- **Lenguaje/entorno**: Python ≥ 3.10 con `uv`; `mlflow` 3.18 (ya en `pyproject.toml`), sin dependencias nuevas.
- **Clasificadores evaluados**: `RuleBasedTriageClassifier(strategy="heuristic_baseline")` (en este repo el parámetro se llama `strategy`, no `strategy_name`) y `LangGraphTriageAgent(llm, semantic_search)` con `PgVectorIncidentSemanticStore` sobre `db-eval`.
- **LLM**: agente `GEMINI_MODEL` (temperatura 0, como `factory.py`); juez `gemini:/{GEMINI_JUDGE_MODEL}`.
- **Almacenamiento**: `db-eval` (`EVAL_DATABASE_URL`), resembrado con `prepare_eval_environment()`.
- **Pruebas**: `pytest` offline con `tests/fakes_week3.py` (`FakeLLM`, `InMemorySemanticStore`).

## Constitution Check

| Principio | Cumple | Nota |
|---|---|---|
| I. Núcleo determinista | ✅ | Las reglas no cambian; son el baseline. |
| II. Hexagonal | ✅ | Todo en `evals/`; `mlflow` sigue prohibido en dominio, aplicación e inbound. |
| III. Paridad | N/A | No hay capacidad nueva de negocio ni adaptadores primarios. |
| IV. Persistencia por ADR | ✅ | Solo `db-eval` (pgvector ya aprobado en ADR-004/005). |
| V. BDD | ✅ | 5 escenarios → `tests/test_week4_triage_evals.py` (`test_bdd_escenario_*`). |
| VI. Evaluación aislada y auditada | ✅ | Scorers deterministas + juez parametrizado, pruebas offline, calibración humano-vs-juez en `EVALS_LOG.md`. |

## Diseño

### `evals/datasets/triage_golden.json`
`[{"case_id", "category", "inputs": {"incident_id", "raw_text"}, "expectations": {"severity", "recommended_team", "expected_agent_strategy", "notes"}}]`. Los textos de INC-10xx se copian literalmente de `data/sample_incidents.json`; TRIAGE-08 reutiliza el texto del caso INC-3106 de `TRIAGE_AGENT_LOG.md`.

### `evals/scorers/triage_scorers.py`
- `severity_exact_match`, `team_exact_match`: igualdad exacta con motivo `obtenido vs. esperado`.
- `domain_contract_and_strategy`: literales tomados de `src.domain.models` (`SeverityLevel`, `TeamName` vía `typing.get_args`) + estrategia exacta; mensajes específicos para `heuristic_fallback` y `heuristic_baseline`.
- `build_triage_rationale_judge(judge_model=None)`: `make_judge(name="triage_rationale_quality", instructions con {{ inputs }} y {{ outputs }}, model="gemini:/…", feedback_value_type=Literal["yes","no"], generate_rationale_first=True)` y `aggregations=["mean"]` (en MLflow 3.18 `make_judge` las deja vacías).

### `evals/run_triage_eval.py`
- `load_triage_dataset()`, `build_predict_fn(classifier) → predict_fn(incident_id, raw_text)` que serializa `TriageResult`.
- `run(skip_judge, only)`: `--only <corrida>` repite una sola corrida sin gastar cuota del juez en la otra (hallazgo A4); `set_tracking_uri`, `set_experiment("incidentops-triage-evals")`, `mlflow.gemini.autolog(disable=True)`, `prepare_eval_environment()`, dos `start_run` con `log_params` + `mlflow.genai.evaluate`; un hilo por evaluación (`MLFLOW_GENAI_EVAL_MAX_WORKERS=1`) para no exceder el límite por minuto del plan gratuito.
- Resumen comparativo en consola.

### `evals/inspect_eval.py` (ajuste)
`render_experiment_markdown` deja de asumir campos de duplicados: muestra la salida y las expectativas como pares clave-valor, de modo que sirve para ambos experimentos.

## Project Structure

```text
evals/
├── datasets/triage_golden.json      # nuevo
├── scorers/triage_scorers.py        # nuevo
├── run_triage_eval.py               # nuevo
└── inspect_eval.py                  # render genérico
tests/test_week4_triage_evals.py     # nuevo
EVALS_LOG.md                         # bitácora (Reto 3)
```
