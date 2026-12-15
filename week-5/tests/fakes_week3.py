"""Dobles de prueba 100% offline para la Semana 3 (sin red, sin Docker)."""

import math
import re
from collections import Counter
from typing import Any, Dict, List, Optional

from src.domain.models import Incident, SimilarIncidentMatch


def _vec(text: str) -> Counter:
    return Counter(re.findall(r"\w{4,}", text.lower()))


def _cos(a: Counter, b: Counter) -> float:
    num = sum(a[k] * b[k] for k in a)
    den = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return num / den if den else 0.0


class InMemorySemanticStore:
    def __init__(self, fail: bool = False) -> None:
        self.items: Dict[str, tuple] = {}
        self.fail = fail
        self.calls: List[dict] = []

    def index_incident(self, incident: Incident, raw_text: str) -> None:
        self.items[incident.incident_id] = (incident, raw_text, _vec(f"{incident.title}\n{raw_text}"))

    def search_similar(self, query: str, limit: int = 5, only_open: bool = True,
                       exclude_incident_id: Optional[str] = None, min_similarity: float = 0.0
                       ) -> List[SimilarIncidentMatch]:
        self.calls.append(dict(limit=limit, only_open=only_open, min_similarity=min_similarity))
        if self.fail:
            raise ConnectionError("pgvector caído")
        q = _vec(query)
        out = []
        for inc, text, v in self.items.values():
            if inc.incident_id == exclude_incident_id or (only_open and inc.status == "RESOLVED"):
                continue
            sim = _cos(q, v)
            if sim >= min_similarity:
                out.append(SimilarIncidentMatch(inc.incident_id, inc.title, inc.component, inc.status,
                                                round(sim, 4), text[:80]))
        return sorted(out, key=lambda m: -m.similarity_score)[:limit]


class FakeLLM:
    """LLM determinista: devuelve `response` (o lanza `error`) para cualquier prompt."""

    def __init__(self, response: Any = None, error: Optional[Exception] = None) -> None:
        self.response = response
        self.error = error
        self.prompts: List[str] = []

    def with_structured_output(self, schema: Any) -> "FakeLLM":
        self.schema = schema
        return self

    def invoke(self, prompt: Any) -> Any:
        # Los agentes endurecidos (Semana 5) envían [SystemMessage, HumanMessage]: se guarda el texto.
        if isinstance(prompt, (list, tuple)):
            prompt = "\n\n".join(str(getattr(m, "content", m)) for m in prompt)
        self.prompts.append(prompt)
        if self.error:
            raise self.error
        if callable(self.response):
            return self.response(prompt)
        return self.schema(**self.response)
