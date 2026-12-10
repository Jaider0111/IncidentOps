"""Práctica guiada Semana 4: suite de evals de duplicados, 100% offline.

Sin Gemini, sin Docker y sin servidor MLflow: solo dobles en memoria y funciones puras.
"""

import inspect
import json
from collections import Counter

import pytest

from evals.inspect_eval import render_experiment_markdown
from evals.run_dedup_eval import (
    RecordingSemanticSearch,
    build_predict_fn,
    load_dedup_dataset,
    normalize_strategy,
)
from evals.scorers.dedup_scorers import (
    build_dedup_rationale_judge,
    duplicate_decision_exact,
    short_circuit_strategy,
)
from evals.seed_corpus import (
    EXCLUDED_INCIDENT_IDS,
    SEED_INCIDENT_IDS,
    load_seed_corpus,
    resolve_eval_database_url,
    seed_eval_corpus,
)
from src.adapters.outbound.langgraph_duplicate_detector import (
    HeuristicDuplicateDetector,
    LangGraphDuplicateDetector,
)
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from tests.fakes_week3 import FakeLLM, InMemorySemanticStore

EVAL_URL = "postgresql://incidentops:incidentops@localhost:5433/incidentops_eval"
APP_URL = "postgresql://incidentops:incidentops@localhost:5432/incidentops"
GOLDEN_PATH = "evals/datasets/dedup_golden.json"


# --- Corpus semilla -------------------------------------------------------------------------


def test_load_seed_corpus_has_8_canonical_incidents_without_reserved_duplicates():
    corpus = load_seed_corpus()
    ids = [incident.incident_id for incident, _ in corpus]
    assert ids == list(SEED_INCIDENT_IDS) and len(ids) == 8
    assert not set(EXCLUDED_INCIDENT_IDS) & set(ids)
    inc_1001 = next(incident for incident, _ in corpus if incident.incident_id == "INC-1001")
    assert inc_1001.duplicate_group_key == "payments-gateway:http-502-outage"
    assert all(incident.status == "OPEN" and incident.title and raw for incident, raw in corpus)


def test_seed_eval_corpus_with_in_memory_doubles():
    repository, store = SQLiteIncidentRepository(":memory:"), InMemorySemanticStore()
    seeded = seed_eval_corpus(repository, store)
    assert seeded == list(SEED_INCIDENT_IDS)
    assert set(store.items) == set(SEED_INCIDENT_IDS)
    assert repository.get_incident("INC-1005").recommended_team == "Data-DBA"
    assert repository.get_incident("INC-1006") is None


# --- Guarda de seguridad de EVAL_DATABASE_URL -------------------------------------------------


def test_resolve_eval_database_url_accepts_db_eval():
    assert resolve_eval_database_url(EVAL_URL, APP_URL) == EVAL_URL


def test_resolve_eval_database_url_reads_environment(monkeypatch):
    monkeypatch.setenv("EVAL_DATABASE_URL", EVAL_URL)
    monkeypatch.setenv("DATABASE_URL", APP_URL)
    assert resolve_eval_database_url() == EVAL_URL


@pytest.mark.parametrize(
    "eval_url",
    [
        "",
        "   ",
        APP_URL,  # la base operativa `incidentops`
        "postgresql://incidentops:incidentops@localhost:5433/incidentops",
        "sqlite:///incidentops_eval.db",
    ],
)
def test_resolve_eval_database_url_rejects_unsafe_targets(eval_url):
    with pytest.raises(ValueError):
        resolve_eval_database_url(eval_url, APP_URL)


def test_resolve_eval_database_url_rejects_same_url_as_application():
    with pytest.raises(ValueError):
        resolve_eval_database_url(EVAL_URL, EVAL_URL)


# --- Golden dataset -------------------------------------------------------------------------


def test_golden_dataset_has_8_balanced_valid_cases():
    with open(GOLDEN_PATH, encoding="utf-8") as fh:
        cases = json.load(fh)
    assert len(cases) == 8
    assert Counter(c["category"] for c in cases) == {
        "duplicado_lexico": 2, "duplicado_parafraseado": 2,
        "trampa_falso_positivo": 2, "incidente_unico": 2,
    }
    for case in cases:
        assert set(case) == {"case_id", "category", "inputs", "expectations"}
        assert set(case["inputs"]) == {"incident_id", "title", "raw_text", "duplicate_group_key"}
        assert set(case["expectations"]) == {"is_duplicate", "duplicate_of", "expected_agent_strategy", "notes"}
        exp = case["expectations"]
        assert exp["is_duplicate"] == bool(exp["duplicate_of"])
        assert set(exp["duplicate_of"]) <= set(SEED_INCIDENT_IDS)
    dataset = load_dedup_dataset()
    assert len(dataset) == 8 and set(dataset[0]) == {"inputs", "expectations"}


# --- Scorers deterministas ----------------------------------------------------------------


def _out(is_dup, dup_of, strategy="langgraph_semantic_agent"):
    return {"is_duplicate": is_dup, "duplicate_of": dup_of, "strategy": strategy, "rationale": "r"}


def _exp(is_dup, dup_of, strategy="langgraph_semantic_agent"):
    return {"is_duplicate": is_dup, "duplicate_of": dup_of, "expected_agent_strategy": strategy}


def test_duplicate_decision_exact_yes_and_no():
    ok = duplicate_decision_exact(outputs=_out(True, ["INC-1001"]), expectations=_exp(True, ["INC-1001"]))
    assert ok.value == "yes" and ok.rationale
    wrong_id = duplicate_decision_exact(outputs=_out(True, ["INC-1003"]), expectations=_exp(True, ["INC-1001"]))
    assert wrong_id.value == "no" and "INC-1003" in wrong_id.rationale
    false_pos = duplicate_decision_exact(outputs=_out(True, ["INC-1005"]), expectations=_exp(False, []))
    assert false_pos.value == "no"


def test_short_circuit_strategy_yes_and_no():
    short = _exp(False, [], "semantic_short_circuit")
    assert short_circuit_strategy(outputs=_out(False, [], "semantic_short_circuit"), expectations=short).value == "yes"
    assert short_circuit_strategy(outputs=_out(False, []), expectations=short).value == "no"
    agent = _exp(True, ["INC-1001"])
    assert short_circuit_strategy(outputs=_out(True, ["INC-1001"]), expectations=agent).value == "yes"
    fallback = short_circuit_strategy(outputs=_out(True, ["INC-1001"], "heuristic_fallback"), expectations=agent)
    assert fallback.value == "no" and "fallback" in fallback.rationale


def test_build_judge_uses_gemini_uri_without_network():
    judge = build_dedup_rationale_judge(judge_model="gemini-2.5-flash")
    assert judge.name == "dedup_rationale_groundedness"
    assert judge.model == "gemini:/gemini-2.5-flash"
    assert "mean" in judge.aggregations


def test_build_judge_reads_env(monkeypatch):
    monkeypatch.setenv("GEMINI_JUDGE_MODEL", "gemini-3.5-flash")
    assert build_dedup_rationale_judge().model == "gemini:/gemini-3.5-flash"


# --- predict_fn y estrategias -------------------------------------------------------------


def test_predict_fn_signature_matches_dataset_inputs():
    predict_fn = build_predict_fn(HeuristicDuplicateDetector(SQLiteIncidentRepository(":memory:")), "baseline")
    params = list(inspect.signature(predict_fn).parameters)
    assert params == ["incident_id", "title", "raw_text", "duplicate_group_key"]
    assert set(params) == set(load_dedup_dataset()[0]["inputs"])


def test_normalize_strategy():
    assert normalize_strategy("heuristic", "baseline", None) == "heuristic_baseline"
    assert normalize_strategy("heuristic", "agent", None) == "heuristic_fallback"
    assert normalize_strategy("langgraph_agent", "agent", []) == "semantic_short_circuit"
    assert normalize_strategy("langgraph_agent", "agent", ["c"]) == "langgraph_semantic_agent"


def _agent_predict_fn(llm):
    repository, store = SQLiteIncidentRepository(":memory:"), InMemorySemanticStore()
    seed_eval_corpus(repository, store)
    recorder = RecordingSemanticSearch(store)
    detector = LangGraphDuplicateDetector(recorder, llm, HeuristicDuplicateDetector(repository))
    return build_predict_fn(detector, "agent", recorder)


def test_agent_predict_fn_detects_lexical_duplicate_offline():
    llm = FakeLLM({"duplicate_of": ["INC-1001"], "rationale": "Mismo HTTP 502 en la pasarela de pagos."})
    out = _agent_predict_fn(llm)(
        "INC-3101", "HTTP 502 Bad Gateway en pasarela de pagos",
        "HTTP 502 Bad Gateway en la pasarela de pagos: todas las transacciones con tarjeta fallan",
        "payments-gateway:http-502-outage",
    )
    assert out["is_duplicate"] and out["duplicate_of"] == ["INC-1001"]
    assert out["strategy"] == "langgraph_semantic_agent" and out["candidates"]


def test_agent_predict_fn_short_circuits_without_llm_call():
    llm = FakeLLM({"duplicate_of": [], "rationale": ""})
    out = _agent_predict_fn(llm)("INC-4103", "Cronjobs desfasados", "zzzz yyyy wwww", "x:y")
    assert out["strategy"] == "semantic_short_circuit" and not out["is_duplicate"]
    assert llm.prompts == []


def test_agent_predict_fn_reports_heuristic_fallback():
    out = _agent_predict_fn(FakeLLM(error=TimeoutError("429")))(
        "INC-1006", "Pasarela de pagos responde HTTP 502",
        "El gateway de pagos devuelve HTTP 502 Bad Gateway en todas las transacciones con tarjeta",
        "payments-gateway:http-502-outage",
    )
    assert out["strategy"] == "heuristic_fallback" and out["duplicate_of"] == ["INC-1001"]


# --- Inspector Markdown -------------------------------------------------------------------


def test_render_experiment_markdown_formats_comparison_and_cases():
    case = {
        "inputs": {"incident_id": "INC-1006", "title": "Pasarela", "raw_text": "502 | pagos"},
        "outputs": {"is_duplicate": True, "duplicate_of": ["INC-1001"], "strategy": "langgraph_semantic_agent",
                    "rationale": "Mismo 502."},
        "expectations": {"is_duplicate": True, "duplicate_of": ["INC-1001"],
                         "expected_agent_strategy": "langgraph_semantic_agent"},
        "feedbacks": [{"name": "duplicate_decision_exact", "value": "yes", "rationale": "Coinciden."}],
    }
    runs = [
        {"run_name": "dedup_heuristic_baseline", "run_id": "r1",
         "metrics": {"duplicate_decision_exact/mean": 0.375}, "params": {}, "cases": []},
        {"run_name": "dedup_langgraph_agent", "run_id": "r2",
         "metrics": {"duplicate_decision_exact/mean": 0.875, "short_circuit_strategy/mean": 0.75},
         "params": {"detector": "LangGraphDuplicateDetector"}, "cases": [case]},
    ]
    md = render_experiment_markdown("incidentops-dedup-evals", runs)
    assert "| `duplicate_decision_exact/mean` | 0.375 | 0.875 |" in md
    assert "| `short_circuit_strategy/mean` | — | 0.750 |" in md
    assert "### INC-1006 — Pasarela" in md and "502 \\| pagos" in md
    assert "| `duplicate_decision_exact` | `yes` | Coinciden. |" in md


def test_render_experiment_markdown_without_runs():
    assert "No hay corridas" in render_experiment_markdown("x", [])
