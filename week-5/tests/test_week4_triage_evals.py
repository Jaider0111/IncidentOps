"""Hito 006 — Evaluación sistemática del agente de triaje (BDD, 100 % offline).

Un `test_bdd_escenario_<n>_*` por escenario de `specs/006-triage-agent-evals/spec.md`.
Sin Gemini, Docker ni servidor MLflow: dobles en memoria y MLflow simulado.
"""

import contextlib
import inspect
import json
from types import SimpleNamespace

import pytest

import evals.run_triage_eval as runner
from evals.run_triage_eval import (
    AGENT_RUN,
    BASELINE_RUN,
    build_predict_fn,
    build_scorers,
    load_triage_dataset,
    run_named_evaluations,
)
from evals.scorers.triage_scorers import (
    build_triage_rationale_judge,
    domain_contract_and_strategy,
    severity_exact_match,
    team_exact_match,
)
from evals.seed_corpus import seed_eval_corpus
from src.adapters.outbound.langgraph_triage_agent import LangGraphTriageAgent, RuleBasedTriageClassifier
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from tests.fakes_week3 import FakeLLM, InMemorySemanticStore

GOLDEN_PATH = "evals/datasets/triage_golden.json"
EXPECTED_P0 = {"severity": "P0", "recommended_team": "Backend-Core", "expected_agent_strategy": "langgraph_agent"}


def _out(severity="P0", team="Backend-Core", strategy="langgraph_agent"):
    return {"severity": severity, "recommended_team": team, "strategy": strategy, "rationale": "r"}


# Escenario 1 ---------------------------------------------------------------------------------


def test_bdd_escenario_1_conjunto_de_referencia_valido_y_con_cobertura_completa():
    # Given el conjunto de referencia de triaje
    with open(GOLDEN_PATH, encoding="utf-8") as fh:
        cases = json.load(fh)
    # When se valida su estructura
    ids = [c["case_id"] for c in cases]
    # Then contiene exactamente 10 casos únicos TRIAGE-01..TRIAGE-10 con la estructura acordada
    assert ids == [f"TRIAGE-{n:02d}" for n in range(1, 11)]
    assert len({c["inputs"]["incident_id"] for c in cases}) == 10
    for case in cases:
        assert set(case["inputs"]) == {"incident_id", "raw_text"} and case["inputs"]["raw_text"].strip()
        assert set(case["expectations"]) == {"severity", "recommended_team", "expected_agent_strategy", "notes"}
        assert case["expectations"]["expected_agent_strategy"] == "langgraph_agent"
    # And aparecen las 4 severidades y los 4 equipos
    assert {c["expectations"]["severity"] for c in cases} == {"P0", "P1", "P2", "P3"}
    assert {c["expectations"]["recommended_team"] for c in cases} == {
        "Backend-Core", "Platform-SRE", "Data-DBA", "Security-IAM"}
    assert load_triage_dataset()[0] == {"inputs": cases[0]["inputs"], "expectations": cases[0]["expectations"]}


# Escenario 2 ---------------------------------------------------------------------------------


def test_bdd_escenario_2_exactitud_de_severidad_y_de_equipo():
    # Given un caso etiquetado P0 para Backend-Core
    # When se evalúa una clasificación P0 para Backend-Core
    # Then ambas métricas dan yes
    assert severity_exact_match(outputs=_out(), expectations=EXPECTED_P0).value == "yes"
    assert team_exact_match(outputs=_out(), expectations=EXPECTED_P0).value == "yes"
    # And con P1 / Platform-SRE ambas dan no y nombran obtenido y esperado
    sev = severity_exact_match(outputs=_out("P1", "Platform-SRE"), expectations=EXPECTED_P0)
    team = team_exact_match(outputs=_out("P1", "Platform-SRE"), expectations=EXPECTED_P0)
    assert sev.value == "no" and "'P1'" in sev.rationale and "'P0'" in sev.rationale
    assert team.value == "no" and "Platform-SRE" in team.rationale and "Backend-Core" in team.rationale


# Escenario 3 ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "outputs, motivo",
    [
        (_out(severity="P5"), "severidad fuera del dominio"),
        (_out(team="DevOps"), "equipo fuera del dominio"),
        (_out(strategy="heuristic_fallback"), "heuristic_fallback"),
        (_out(strategy="heuristic_baseline"), "heuristic_baseline"),
        (_out(strategy="otro"), "se esperaba 'langgraph_agent'"),
    ],
)
def test_bdd_escenario_3_contrato_del_dominio_y_degradacion_detectados(outputs, motivo):
    # Given un caso cuya estrategia esperada es langgraph_agent
    # When se evalúa una salida inválida o degradada
    feedback = domain_contract_and_strategy(outputs=outputs, expectations=EXPECTED_P0)
    # Then la métrica da no y explica la causa
    assert feedback.value == "no" and motivo in feedback.rationale


def test_bdd_escenario_3b_salida_valida_del_agente_cumple_el_contrato():
    assert domain_contract_and_strategy(outputs=_out(), expectations=EXPECTED_P0).value == "yes"


# Escenario 4 ---------------------------------------------------------------------------------


def test_bdd_escenario_4_juez_configurable_y_sin_red(monkeypatch):
    # Given GEMINI_JUDGE_MODEL=gemini-2.5-flash
    monkeypatch.setenv("GEMINI_JUDGE_MODEL", "gemini-2.5-flash")
    # When se construye el juez
    judge = build_triage_rationale_judge()
    # Then queda configurado con gemini:/…, binario, razonamiento previo y media
    assert judge.name == "triage_rationale_quality"
    assert judge.model == "gemini:/gemini-2.5-flash"
    assert judge.aggregations == ["mean"]
    assert "{{ inputs }}" in judge.instructions and "{{ outputs }}" in judge.instructions
    assert "{{ expectations }}" not in judge.instructions
    # And un modelo explícito tiene prioridad sobre la variable
    assert build_triage_rationale_judge(judge_model="gemini-3.5-flash").model == "gemini:/gemini-3.5-flash"
    names = [getattr(s, "name", "") for s in build_scorers(skip_judge=True, judge_model="x")]
    assert names == ["severity_exact_match", "team_exact_match", "domain_contract_and_strategy"]


# Escenario 5 ---------------------------------------------------------------------------------


def _agent(llm):
    store = InMemorySemanticStore()
    seed_eval_corpus(SQLiteIncidentRepository(":memory:"), store)
    return LangGraphTriageAgent(llm, store)


def test_bdd_escenario_5_predict_fn_de_baseline_y_agente_offline():
    case = load_triage_dataset()[0]["inputs"]  # TRIAGE-01 / INC-1001
    baseline_fn = build_predict_fn(RuleBasedTriageClassifier(strategy="heuristic_baseline"))
    assert list(inspect.signature(baseline_fn).parameters) == ["incident_id", "raw_text"]
    baseline = baseline_fn(**case)
    assert baseline["severity"] == "P0" and baseline["strategy"] == "heuristic_baseline"

    llm = FakeLLM({"severity": "P0", "component": "payments-gateway", "recommended_team": "Backend-Core",
                   "duplicate_group_key": "payments-gateway:http-502-outage", "rationale": "HTTP 502 en pagos."})
    agent = build_predict_fn(_agent(llm))(**case)
    assert agent["strategy"] == "langgraph_agent" and agent["recommended_team"] == "Backend-Core"
    assert "INC-1001" not in agent["similar_incident_ids"]  # nunca se recupera a sí mismo

    degraded = build_predict_fn(_agent(FakeLLM(error=TimeoutError("429"))))(**case)
    assert degraded["strategy"] == "heuristic_fallback"
    assert domain_contract_and_strategy(outputs=degraded, expectations=EXPECTED_P0).value == "no"


def test_bdd_escenario_5b_dos_corridas_nombradas_en_mlflow_simulado(monkeypatch):
    # Given un MLflow simulado (sin servidor)
    started, logged, evaluated = [], [], []

    @contextlib.contextmanager
    def fake_start_run(run_name):
        started.append(run_name)
        yield

    def fake_evaluate(data, predict_fn, scorers):
        evaluated.append((len(data), [predict_fn(**row["inputs"]) for row in data[:1]], len(scorers)))
        return SimpleNamespace(metrics={"severity_exact_match/mean": 1.0})

    monkeypatch.setattr(runner.mlflow, "start_run", fake_start_run)
    monkeypatch.setattr(runner.mlflow, "log_params", logged.append)
    monkeypatch.setattr(runner.mlflow.genai, "evaluate", fake_evaluate)
    dataset = load_triage_dataset()
    rules = build_predict_fn(RuleBasedTriageClassifier(strategy="heuristic_baseline"))
    # When se ejecutan las dos corridas
    summary = run_named_evaluations(
        [(BASELINE_RUN, "RuleBasedTriageClassifier", rules), (AGENT_RUN, "LangGraphTriageAgent", rules)],
        dataset, build_scorers(skip_judge=True, judge_model="x"), {"dataset_cases": 10},
    )
    # Then quedan registradas triage_rules_baseline y triage_langgraph_agent sobre los mismos 10 casos
    assert started == ["triage_rules_baseline", "triage_langgraph_agent"]
    assert [p["classifier"] for p in logged] == ["RuleBasedTriageClassifier", "LangGraphTriageAgent"]
    assert all(n == 10 and k == 3 for n, _, k in evaluated)
    assert set(summary) == {"triage_rules_baseline", "triage_langgraph_agent"}
