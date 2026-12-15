"""Esquemas Pydantic v2 del adaptador REST (contratos HTTP, no reglas de negocio).

Semana 5 (V4): límites de longitud en la frontera (OWASP API4, consumo de recursos). Un payload
desmedido se rechaza con 422 antes de llegar al servicio, al LLM o a la base de datos.
"""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

MAX_INCIDENT_ID_CHARS = 64
MAX_TITLE_CHARS = 200
MAX_RAW_TEXT_CHARS = 4000


class TriageRequest(BaseModel):
    incident_id: str = Field(max_length=MAX_INCIDENT_ID_CHARS)
    raw_text: str = Field(max_length=MAX_RAW_TEXT_CHARS)


class TriageResponse(BaseModel):
    incident_id: str
    severity: str
    component: str
    rationale: str
    recommended_team: str
    duplicate_group_key: str
    consistency_ratio: float
    strategy: str = "heuristic"
    similar_incident_ids: List[str] = []


class ActiveIncidentItem(BaseModel):
    incident_id: str
    title: str
    component: str
    severity: str
    status: str
    elapsed_minutes: int
    is_breached: bool
    requires_escalation: bool


class ActiveIncidentsSummaryResponse(BaseModel):
    total_active: int
    breached_count: int
    incidents: List[ActiveIncidentItem]


class CreateIncidentRequest(BaseModel):
    title: str = Field(max_length=MAX_TITLE_CHARS)
    raw_text: str = Field(max_length=MAX_RAW_TEXT_CHARS)
    incident_id: Optional[str] = Field(default=None, max_length=MAX_INCIDENT_ID_CHARS)
    created_at: Optional[datetime] = None
    status: Optional[str] = None


class IncidentCreatedResponse(BaseModel):
    incident_id: str
    title: str
    status: str
    created_at: datetime
    severity: str
    component: str
    recommended_team: str
    duplicate_group_key: str
    rationale: str
    is_duplicate: bool
    duplicate_of: List[str]
    triage_strategy: str = "heuristic"
    similar_incident_ids: List[str] = []


class SLAEvaluationResponse(BaseModel):
    incident_id: str
    severity: str
    elapsed_minutes: int
    allowed_minutes: int
    remaining_minutes: int
    is_breached: bool
    requires_escalation: bool


class HealthResponse(BaseModel):
    status: str
    database: str
