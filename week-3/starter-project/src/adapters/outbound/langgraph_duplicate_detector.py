"""Detectores de duplicados: heurístico (clave de grupo) y agente LangGraph Retrieve + Verify."""

from typing import Any, List, Optional, TypedDict

from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field

from src.application.ports import IncidentRepositoryPort, IncidentSemanticSearchPort
from src.domain.models import DuplicateDetectionResult, Incident, SimilarIncidentMatch


class HeuristicDuplicateDetector:
    """Fallback determinista: misma `duplicate_group_key` entre incidentes abiertos."""

    def __init__(self, repository: IncidentRepositoryPort) -> None:
        self._repository = repository

    def detect(self, incident: Incident, raw_text: str) -> DuplicateDetectionResult:
        matches = self._repository.find_open_duplicates(
            incident.duplicate_group_key or "", exclude_incident_id=incident.incident_id
        )
        ids = tuple(item.incident_id for item in matches)
        return DuplicateDetectionResult(bool(ids), ids, "heuristic", "Misma clave de duplicado.")


class DuplicateVerdict(BaseModel):
    duplicate_of: List[str] = Field(default_factory=list, description="IDs candidatos que describen el mismo problema")
    rationale: str = ""


class _State(TypedDict, total=False):
    incident: Incident
    raw_text: str
    candidates: List[SimilarIncidentMatch]
    result: Optional[DuplicateDetectionResult]


class LangGraphDuplicateDetector:
    """retrieve_candidates → verify_candidates (LLM) con fallback heurístico ante cualquier error."""

    def __init__(self, search: IncidentSemanticSearchPort, llm: Any, fallback: HeuristicDuplicateDetector) -> None:
        self._search = search
        self._llm = llm.with_structured_output(DuplicateVerdict)
        self._fallback = fallback
        graph = StateGraph(_State)
        graph.add_node("retrieve_candidates", self._retrieve)
        graph.add_node("verify_candidates", self._verify)
        graph.set_entry_point("retrieve_candidates")
        graph.add_conditional_edges(
            "retrieve_candidates", lambda s: "verify_candidates" if s.get("candidates") else END
        )
        graph.add_edge("verify_candidates", END)
        self._graph = graph.compile()

    def _retrieve(self, state: _State) -> _State:
        inc = state["incident"]
        candidates = self._search.search_similar(
            f"{inc.title}\n{state['raw_text']}", limit=5, only_open=True,
            exclude_incident_id=inc.incident_id, min_similarity=0.50,
        )
        return {"candidates": candidates,
                "result": DuplicateDetectionResult(False, (), "langgraph_agent", "Sin candidatos.")}

    def _verify(self, state: _State) -> _State:
        cands = state["candidates"]
        listing = "\n".join(f"- {c.incident_id} [{c.component}] {c.title}: {c.snippet}" for c in cands)
        verdict = self._llm.invoke(
            "¿Cuáles candidatos describen exactamente el mismo problema operativo que el reporte?\n"
            f"Reporte: {state['raw_text']}\nCandidatos:\n{listing}"
        )
        valid = {c.incident_id for c in cands}
        ids = tuple(i for i in verdict.duplicate_of if i in valid)
        return {"result": DuplicateDetectionResult(bool(ids), ids, "langgraph_agent", verdict.rationale)}

    def detect(self, incident: Incident, raw_text: str) -> DuplicateDetectionResult:
        try:
            result = self._graph.invoke({"incident": incident, "raw_text": raw_text})["result"]
            if result is None:
                raise ValueError("grafo sin resultado")
            return result
        except Exception:
            return self._fallback.detect(incident, raw_text)
