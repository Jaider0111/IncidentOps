# Tasks: 006-triage-agent-evals

**Input**: [spec.md](spec.md), [plan.md](plan.md) · Prueba de cada escenario: `tests/test_week4_triage_evals.py`

## Fase 1 — Gobernanza (prerrequisito)
- [x] T001 Hito H006 en `docs/ROADMAP.md`
- [x] T002 ADR-006 `docs/adr/006-plataforma-evaluacion-agentes-mlflow.md` (skill `adr-writer`)
- [x] T003 `/speckit-constitution` → `.specify/memory/constitution.md` v1.3.0 (principio VI) y `docs/constitution.md`

## Fase 2 — Conjunto de referencia (Escenario 1)
- [x] T004 [P] `evals/datasets/triage_golden.json` con TRIAGE-01..10
- [x] T005 `test_bdd_escenario_1_*`: 10 casos, estructura y cobertura de severidades/equipos

## Fase 3 — Scorers y juez (Escenarios 2–4)
- [x] T006 `severity_exact_match` y `team_exact_match` en `evals/scorers/triage_scorers.py`
- [x] T007 `domain_contract_and_strategy` (literales del dominio + estrategia)
- [x] T008 `build_triage_rationale_judge` con `GEMINI_JUDGE_MODEL` y `aggregations=["mean"]`
- [x] T009 `test_bdd_escenario_2_*`, `_3_*`, `_4_*` (positivos y negativos, sin red)

## Fase 4 — Runner (Escenario 5)
- [x] T010 `evals/run_triage_eval.py`: dataset, `predict_fn`, dos corridas nombradas, `--skip-judge`, resumen
- [x] T011 `test_bdd_escenario_5_*`: firma de `predict_fn`, baseline y agente offline (incluida degradación), `run()` con MLflow simulado registra las dos corridas
- [x] T012 Generalizar `render_experiment_markdown` en `evals/inspect_eval.py` (hallazgo A1 de `/speckit-analyze`)

## Fase 5 — Verificación y evidencia
- [x] T013 `uv run ruff check src/ evals/ tests/` y `uv run pytest -v` en verde
- [x] T014 Corrida real `uv run --env-file .env python -m evals.run_triage_eval` y `evals/triage_report.md`
- [x] T015 Calibración humano-vs-juez y `EVALS_LOG.md`
