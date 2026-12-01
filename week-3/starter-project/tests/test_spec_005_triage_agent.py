"""Spec 005 — Agente de triaje LangGraph con fallback determinista (offline)."""

from fastapi.testclient import TestClient
import pytest

from src.adapters.inbound import mcp_server
from src.adapters.inbound.api.app import create_app
from src.adapters.outbound.langgraph_triage_agent import LangGraphTriageAgent
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.application.services import IncidentService, ValidationError
from src.domain.models import Incident
from datetime import datetime
from tests.fakes_week3 import FakeLLM, InMemorySemanticStore

P0_PAYMENTS = {"severity": "P0", "component": "payments-gateway", "recommended_team": "Backend-Core",
               "duplicate_group_key": "payments-gateway:checkout-outage", "rationale": "Cobros caídos"}
PARAPHRASED = ("Los usuarios no logran finalizar compras con tarjeta en el checkout de la tienda web; "
               "toda la facturación está caída desde hace 15 minutos.")


def _store_with_history():
    store = InMemorySemanticStore()
    store.index_incident(Incident("INC-3101", "Checkout caído", "payments-gateway", "P0", "RESOLVED",
                                  datetime(2026, 11, 1)), "Checkout con tarjeta: " + PARAPHRASED)
    return store


def test_scenario1_paraphrased_report_classified_by_agent():
    svc = IncidentService(triage_classifier=LangGraphTriageAgent(FakeLLM(P0_PAYMENTS)))
    r = svc.triage_incident("INC-3102", PARAPHRASED)
    assert (r.severity, r.component, r.recommended_team, r.strategy) == (
        "P0", "payments-gateway", "Backend-Core", "langgraph_agent")


def test_scenario2_similar_history_enriches_result():
    store = _store_with_history()
    llm = FakeLLM(P0_PAYMENTS)
    r = LangGraphTriageAgent(llm, store).classify("INC-3105", "Sigue fallando el checkout con tarjeta")
    assert r.similar_incident_ids == ("INC-3101",)
    assert store.calls[0] == {"limit": 3, "only_open": False, "min_similarity": 0.45}
    assert "INC-3101" in llm.prompts[0]


@pytest.mark.parametrize("llm", [None, FakeLLM(error=TimeoutError("quota")),
                                 FakeLLM({**P0_PAYMENTS, "severity": "CRITICO"})])
def test_scenario3_fallback_on_missing_key_error_or_invalid_output(llm):
    r = LangGraphTriageAgent(llm, InMemorySemanticStore(fail=True)).classify(
        "INC-1", "HTTP 502 Bad Gateway en pasarela de pagos")
    assert r.strategy == "heuristic_fallback" and r.severity in {"P0", "P1", "P2", "P3"}


def test_scenario3_factory_without_key_uses_rule_based(monkeypatch):
    from src.adapters.outbound.factory import create_incident_service

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert create_incident_service().triage_incident("INC-6", "Login caído").strategy == "heuristic_fallback"


def test_scenario4_blank_inputs_rejected_before_agent():
    llm = FakeLLM(P0_PAYMENTS)
    svc = IncidentService(triage_classifier=LangGraphTriageAgent(llm))
    with pytest.raises(ValidationError):
        svc.triage_incident("  ", "texto")
    with pytest.raises(ValidationError):
        svc.triage_incident("INC-1", "   ")
    assert llm.prompts == []


def test_scenario5_parity_rest_and_mcp():
    svc = IncidentService(SQLiteIncidentRepository(":memory:"),
                          triage_classifier=LangGraphTriageAgent(FakeLLM(P0_PAYMENTS), _store_with_history()))
    body = TestClient(create_app(svc)).post(
        "/api/v1/incidents/triage", json={"incident_id": "INC-7", "raw_text": PARAPHRASED}).json()
    mcp_server.set_service(svc)
    try:
        via_mcp = mcp_server.triage_incident("INC-7", PARAPHRASED)
        created = mcp_server.create_incident("Checkout", PARAPHRASED, "INC-8")
        assert "error" in mcp_server.triage_incident("INC-7", " ")
    finally:
        mcp_server.set_service(None)
    assert body["strategy"] == via_mcp["strategy"] == created["triage_strategy"] == "langgraph_agent"
    assert body["similar_incident_ids"] == via_mcp["similar_incident_ids"] == ["INC-3101"]
    assert r_status(422, svc)


def r_status(code, svc):
    return TestClient(create_app(svc)).post(
        "/api/v1/incidents/triage", json={"incident_id": "", "raw_text": "x"}).status_code == code
