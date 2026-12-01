"""Adaptador primario REST (FastAPI) de IncidentOps.

Ejecutar en local:
    uv run uvicorn src.adapters.inbound.api.app:create_app --factory --reload
"""

from dataclasses import asdict
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException, Query

from src.adapters.inbound.api.schemas import (
    ActiveIncidentsSummaryResponse,
    TriageRequest,
    TriageResponse,
)
from src.adapters.outbound.factory import create_incident_repository
from src.application.services import IncidentService, ValidationError


def create_app(service: Optional[IncidentService] = None) -> FastAPI:
    """Construye la aplicación; las pruebas inyectan un `IncidentService` aislado."""
    incident_service = service or IncidentService(create_incident_repository())
    app = FastAPI(title="IncidentOps API", version="0.2.0")

    @app.post("/api/v1/incidents/triage", response_model=TriageResponse)
    def triage_incident(payload: TriageRequest) -> TriageResponse:
        try:
            result = incident_service.triage_incident(payload.incident_id, payload.raw_text)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return TriageResponse(**asdict(result))

    @app.get("/api/v1/incidents/summary", response_model=ActiveIncidentsSummaryResponse)
    def active_incidents_summary(
        component: Optional[str] = Query(default=None),
        reference_time: Optional[datetime] = Query(default=None),
    ) -> ActiveIncidentsSummaryResponse:
        try:
            summary = incident_service.get_active_incidents_summary(component, reference_time)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return ActiveIncidentsSummaryResponse(**asdict(summary))

    return app
