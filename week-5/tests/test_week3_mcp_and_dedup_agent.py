"""Práctica guiada Semana 3: MCP + agente LangGraph de duplicados (offline)."""

from datetime import datetime

from src.adapters.inbound import mcp_server
from src.adapters.outbound.langgraph_duplicate_detector import (
    HeuristicDuplicateDetector,
    LangGraphDuplicateDetector,
)
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.application.services import IncidentService
from tests.fakes_week3 import FakeLLM, InMemorySemanticStore

CLOCK = lambda: datetime(2026, 11, 5, 10, 0)  # noqa: E731


def _service(llm: FakeLLM):
    repo = SQLiteIncidentRepository(":memory:")
    store = InMemorySemanticStore()
    detector = LangGraphDuplicateDetector(store, llm, HeuristicDuplicateDetector(repo))
    return IncidentService(repo, clock=CLOCK, semantic_store=store, duplicate_detector=detector), store


def test_agent_confirms_paraphrased_duplicate():
    svc, _ = _service(FakeLLM({"duplicate_of": ["INC-3101"], "rationale": "mismo checkout"}))
    svc.create_incident("Pagos caídos", "Checkout de pagos con tarjeta caído en la tienda", "INC-3101")
    reg = svc.create_incident("Checkout", "Los pagos con tarjeta del checkout de la tienda fallan", "INC-3102")
    assert reg.is_duplicate and reg.duplicate_of == ["INC-3101"]


def test_agent_rejects_unrelated_candidate():
    svc, _ = _service(FakeLLM({"duplicate_of": [], "rationale": "distinto"}))
    svc.create_incident("Pagos caídos", "Checkout de pagos con tarjeta caído", "INC-1")
    reg = svc.create_incident("Pagos lentos", "Checkout de pagos con tarjeta lento", "INC-2")
    assert not reg.is_duplicate


def test_llm_failure_falls_back_to_heuristic():
    svc, _ = _service(FakeLLM(error=TimeoutError("429")))
    svc.create_incident("A", "HTTP 502 Bad Gateway en pasarela de pagos", "INC-1")
    reg = svc.create_incident("B", "HTTP 502 Bad Gateway en pasarela de pagos", "INC-2")
    assert reg.duplicate_of == ["INC-1"]


def test_mcp_tools_create_and_search():
    svc, _ = _service(FakeLLM({"duplicate_of": [], "rationale": ""}))
    mcp_server.set_service(svc)
    try:
        created = mcp_server.create_incident("Pagos", "Checkout de pagos caído", "INC-9")
        assert created["incident_id"] == "INC-9" and isinstance(created["created_at"], str)
        found = mcp_server.search_similar_incidents("pagos checkout", limit=3)
        assert found["results"][0]["incident_id"] == "INC-9"
        assert "error" in mcp_server.search_similar_incidents("   ")
        assert "error" in mcp_server.create_incident(" ", "x")
    finally:
        mcp_server.set_service(None)
