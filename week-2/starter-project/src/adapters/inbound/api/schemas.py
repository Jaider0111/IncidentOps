"""Esquemas Pydantic v2 del adaptador REST (contratos HTTP, no reglas de negocio)."""

from typing import List

from pydantic import BaseModel


class TriageRequest(BaseModel):
    incident_id: str
    raw_text: str


class TriageResponse(BaseModel):
    incident_id: str
    severity: str
    component: str
    rationale: str
    recommended_team: str
    duplicate_group_key: str
    consistency_ratio: float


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
