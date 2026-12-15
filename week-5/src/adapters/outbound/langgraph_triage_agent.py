"""Clasificadores de triaje tras `TriageClassifierPort` (ADR-005).

- `RuleBasedTriageClassifier`: adapta `classify_incident_report` (respaldo determinista).
- `LangGraphTriageAgent`: StateGraph retrieve_similar_incidents → reason_triage → (fallback_rule_based).
"""

import logging
from dataclasses import replace
from typing import Any, List, Optional, Tuple, TypedDict, get_args

from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field

from src.adapters.outbound.observability import configure_mlflow_tracing
from src.application.ports import IncidentSemanticSearchPort
from src.domain.models import SeverityLevel, SimilarIncidentMatch, TeamName, TriageResult
from src.domain.triage_rules import classify_incident_report

logger = logging.getLogger(__name__)  # nunca stdout: el transporte MCP stdio lo usa

VALID_SEVERITIES = set(get_args(SeverityLevel))
VALID_TEAMS = set(get_args(TeamName))

SYSTEM_PROMPT = """Eres el agente de triaje de IncidentOps. Clasifica el reporte por su impacto real,
aunque no use palabras clave literales.
Severidad: P0 = caída total de un flujo crítico (cobros, login global) o fuga de datos entre clientes;
P1 = degradación grave o vulnerabilidad sin explotación masiva; P2 = afecta a un usuario o grupo pequeño
(p. ej. cuenta personal bloqueada, aunque diga "hoy"); P3 = consulta o molestia menor.
Componentes (kebab-case): payments-gateway, auth-service, billing-service, database, infrastructure, otros.
Equipos válidos: Backend-Core, Platform-SRE, Data-DBA, Security-IAM (seguridad y acceso → Security-IAM).
duplicate_group_key = "<componente>:<sintoma-kebab-case>". Usa los incidentes similares como referencia
para mantener componente, equipo y clave coherentes con el historial."""


class TriageDecision(BaseModel):
    severity: str = Field(description="P0, P1, P2 o P3")
    component: str
    recommended_team: str = Field(description="Backend-Core | Platform-SRE | Data-DBA | Security-IAM")
    duplicate_group_key: str
    rationale: str


class RuleBasedTriageClassifier:
    """Respaldo determinista sobre el motor de reglas del dominio."""

    def __init__(self, strategy: str = "heuristic_fallback") -> None:
        self._strategy = strategy

    def classify(
        self, incident_id: str, raw_text: str, similar_ids: Tuple[str, ...] = ()
    ) -> TriageResult:
        result = classify_incident_report(incident_id, raw_text)
        return replace(result, strategy=self._strategy, similar_incident_ids=similar_ids)


class _State(TypedDict, total=False):
    incident_id: str
    raw_text: str
    similar: List[SimilarIncidentMatch]
    result: Optional[TriageResult]
    error: Optional[str]


class LangGraphTriageAgent:
    """Agente de triaje con recuperación semántica y fallback determinista garantizado."""

    def __init__(
        self,
        llm: Any,
        semantic_search: Optional[IncidentSemanticSearchPort] = None,
        fallback: Optional[RuleBasedTriageClassifier] = None,
    ) -> None:
        configure_mlflow_tracing()  # idempotente; no-op con MLFLOW_TRACING_ENABLED=false
        self._llm = llm.with_structured_output(TriageDecision) if llm is not None else None
        self._search = semantic_search
        self._fallback = fallback or RuleBasedTriageClassifier()
        graph = StateGraph(_State)
        graph.add_node("retrieve_similar_incidents", self._retrieve)
        graph.add_node("reason_triage", self._reason)
        graph.add_node("fallback_rule_based", self._fallback_node)
        graph.set_entry_point("retrieve_similar_incidents")
        graph.add_edge("retrieve_similar_incidents", "reason_triage")
        graph.add_conditional_edges(
            "reason_triage", lambda s: END if s.get("result") is not None else "fallback_rule_based"
        )
        graph.add_edge("fallback_rule_based", END)
        self._graph = graph.compile()

    def _retrieve(self, state: _State) -> _State:
        if self._search is None:
            return {"similar": []}
        try:
            similar = self._search.search_similar(
                state["raw_text"], limit=3, only_open=False,
                exclude_incident_id=state["incident_id"], min_similarity=0.45,
            )
        except Exception as exc:  # la búsqueda vacía o caída no aborta la clasificación
            logger.warning("retrieve_similar_incidents falló: %s", exc)
            similar = []
        return {"similar": list(similar)[:3]}

    def _reason(self, state: _State) -> _State:
        if self._llm is None:
            return {"result": None, "error": "sin LLM"}
        similar = state.get("similar", [])
        context = "\n".join(
            f"- {m.incident_id} [{m.component}/{m.status}] {m.title} (sim={m.similarity_score})" for m in similar
        ) or "(sin historial similar)"
        try:
            decision = self._llm.invoke(
                f"{SYSTEM_PROMPT}\n\nIncidentes similares:\n{context}\n\nReporte {state['incident_id']}:\n"
                f"{state['raw_text']}"
            )
        except Exception as exc:
            logger.warning("reason_triage falló: %s", exc)
            return {"result": None, "error": str(exc)}
        if decision.severity not in VALID_SEVERITIES or decision.recommended_team not in VALID_TEAMS:
            return {"result": None, "error": "salida fuera de literales válidos"}
        return {
            "result": TriageResult(
                incident_id=state["incident_id"],
                severity=decision.severity,  # type: ignore[arg-type]
                component=decision.component.strip().lower(),
                rationale=decision.rationale,
                recommended_team=decision.recommended_team,  # type: ignore[arg-type]
                duplicate_group_key=decision.duplicate_group_key.strip().lower(),
                strategy="langgraph_agent",
                similar_incident_ids=tuple(m.incident_id for m in similar),
            )
        }

    def _fallback_node(self, state: _State) -> _State:
        ids = tuple(m.incident_id for m in state.get("similar", []))
        return {"result": self._fallback.classify(state["incident_id"], state["raw_text"], ids)}

    def classify(self, incident_id: str, raw_text: str) -> TriageResult:
        try:
            result = self._graph.invoke({"incident_id": incident_id, "raw_text": raw_text})["result"]
            if result is not None:
                return result
        except Exception as exc:
            logger.warning("grafo de triaje falló: %s", exc)
        return self._fallback.classify(incident_id, raw_text)
