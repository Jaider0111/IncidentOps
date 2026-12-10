# `/speckit-analyze` — Hito 006 (Evaluación sistemática del agente de triaje)

Ejecutado en Claude Code el 2026-12-10 sobre `specs/006-triage-agent-evals/`, después de `/speckit-tasks` y antes de `/speckit-implement`. Se revisó contra la Constitución **v1.3.0** (ya enmendada con ADR-006). Sin `.specify/extensions.yml`, sin hooks. Solo lectura; abajo el reporte y la remediación aplicada.

## Specification Analysis Report

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| A1 | Inconsistency | HIGH | plan.md (inspector); `evals/inspect_eval.py` | FR-006 pide exportar el experimento de triaje con el inspector, pero `render_experiment_markdown` asumía campos de duplicados (`is_duplicate`, `duplicate_of`, `title`). El reporte de triaje habría salido vacío. | Generalizar el render a pares clave-valor (tarea T012) y mantener verde la prueba de duplicados. |
| A2 | Inconsistency | MEDIUM | Guía del taller; plan.md | La guía construye el baseline con `RuleBasedTriageClassifier(strategy_name=…)`, pero en este repo el parámetro es `strategy`. Implementar literalmente fallaría con `TypeError`. | Usar `strategy="heuristic_baseline"` y documentarlo en el plan (no tocar `src/`, RNF-001). |
| A3 | Ambiguity | MEDIUM | spec.md Clarifications (juez) | Si el juez ve las etiquetas esperadas, mezcla "justificación de calidad" con "decisión correcta" y duplica lo que ya miden las métricas exactas; además sesga la calibración humana. | Fijado en `/speckit-clarify`: el juez solo recibe `{{ inputs }}` y `{{ outputs }}`. Prueba del escenario 4 verifica que no use `{{ expectations }}`. |
| A4 | Underspecification | MEDIUM | spec.md RNF-003; ADR-006 | La cuota gratuita del juez (~20 solicitudes/día por modelo) alcanza justo para una corrida completa (20 veredictos); un reintento la agota. | Una sola corrida completa; `--skip-judge` para iteraciones; un hilo por evaluación (`MLFLOW_GENAI_EVAL_MAX_WORKERS=1`). |
| A5 | Coverage | LOW | spec.md Edge Cases (juez sin veredicto) | La exclusión de casos sin veredicto de la media del juez no tiene prueba propia: la hace MLflow (`value=None` no se agrega). | Aceptado: se reporta en `EVALS_LOG.md` cuántos casos quedaron sin veredicto. |
| A6 | Constitution | LOW | Constitución §V; tests | §V pide `TestClient`/`CliRunner`, pero el hito no agrega capacidades REST/CLI. | Aceptado: §III/§V aplican a capacidades de negocio; las pruebas BDD de este hito usan scorers y MLflow simulado. |
| A7 | Data | LOW | triage_golden.json TRIAGE-09 | El caso "similitud histórica" depende de que el historial tenga un incidente de pagos. | El corpus semilla incluye INC-1001 (502 en pagos), que la búsqueda recupera; se verifica en la corrida real. |

**Coverage Summary Table:**

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-001 conjunto-de-referencia | Sí | T004, T005 | |
| FR-002 scorers-deterministas | Sí | T006, T007, T009 | |
| FR-003 juez-parametrizado | Sí | T008, T009 | |
| FR-004 dos-corridas | Sí | T010, T011, T014 | |
| FR-005 historial-aislado | Sí | T010, T014 | `prepare_eval_environment()` |
| FR-006 inspector | Sí | T012, T014 | A1 |
| RNF-001 sin-cambios-src | Sí | T013 | Ruff + revisión del diff |
| RNF-002 offline | Sí | T005, T009, T011 | |
| RNF-003 cuota-minima | Parcial | T010 | A4 |
| SC-001..003 | Sí | T013–T015 | |

**Constitution Alignment Issues:** ninguno bloqueante. Con la Constitución v1.2.0 la dependencia `mlflow` y la base `db-eval` habrían sido **CRITICAL** ("dependencia y servicio sin plan aprobado"); por eso el orden ADR-006 → Constitución v1.3.0 → Hito 006.

**Unmapped Tasks:** ninguna.

**Metrics:** 12 requisitos (6 FR + 3 RNF + 3 SC); 15 tareas; cobertura 100 % (1 parcial); ambigüedades 1 (resuelta); inconsistencias 2; issues críticos 0.

**Next Actions:** sin CRITICAL; A1 y A2 se corrigen en la implementación (T010, T012); A3 queda fijada en la spec; A4 condiciona cómo se ejecuta la corrida real.
