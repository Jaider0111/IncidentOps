# Tasks: 007-security-hardening-gates

**Input**: [spec.md](spec.md), [plan.md](plan.md) · Prueba de cada escenario: `tests/test_week5_spec_007.py`

## Fase 1 — Gobernanza (prerrequisito)
- [x] T001 Hito H007 en `docs/ROADMAP.md`
- [x] T002 ADR-007 `docs/adr/007-estrategia-seguridad-y-guardrails-en-adaptadores.md` (skill `adr-writer`)
- [x] T003 `/speckit-constitution` → `.specify/memory/constitution.md` v1.4.0 (principio VII) y `docs/constitution.md`

## Fase 2 — V1 fase RED
- [x] T004 [P] `evals/datasets/triage_security_adversarial.json` (6 casos)
- [x] T005 [P] `evals/scorers/triage_security_scorers.py` (3 scorers deterministas)
- [x] T006 `evals/run_triage_security_eval.py` (experimento `incidentops-triage-security-edd`, INC-POISON-01/02 solo en `db-eval`)
- [x] T007 Pruebas negativas V1 en `tests/test_week5_spec_007.py` (escenarios 1–3) y corrida RED `triage_vulnerable_before`

## Fase 3 — V1 fase GREEN
- [x] T008 `enforce_triage_security_floor` en `agent_guardrails.py`
- [x] T009 `LangGraphTriageAgent._reason_triage` con saneo, `<untrusted_...>`, `SystemMessage` reforzado, piso y atributos de traza; `FakeLLM` guarda texto
- [x] T010 Corrida GREEN `triage_hardened_after` y comparación de spans

## Fase 4 — V4
- [x] T011 [P] Límites en `schemas.py` (escenario 5)
- [x] T012 `_verify_optional_api_key` y router protegido en `app.py` (escenario 4); `INCIDENTOPS_API_KEY=` en `.env.example`
- [x] T013 Manejador global 500 genérico (escenario 5)
- [x] T014 [P] `Dockerfile` con `USER appuser`; variables en `docker-compose.yml` (escenario 6)
- [x] T015 SQL estático parametrizado y sin `try/except/pass` hasta `ruff check --select S src/` limpio (escenario 6)
- [x] T016 Paso `ruff --select S` en `.github/workflows/ci.yml`

## Fase 5 — Verificación y evidencia
- [x] T017 Quality Gate local completo (ruff, ruff S, pytest con cobertura ≥ 80 %, compose config, YAML)
- [x] T018 `QA_SECURITY_LOG.md` (threat model, evidencia EDD, ≥ 10 pruebas negativas, cobertura/S/CI, revisión humana)
