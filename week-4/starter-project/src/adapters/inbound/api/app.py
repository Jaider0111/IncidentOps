"""Adaptador primario REST (FastAPI) de IncidentOps.

Ejecutar en local:
    uv run uvicorn src.adapters.inbound.api.app:create_app --factory --reload
"""

from dataclasses import asdict
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse

from src.adapters.inbound.api.schemas import (
    ActiveIncidentsSummaryResponse,
    CreateIncidentRequest,
    HealthResponse,
    IncidentCreatedResponse,
    SLAEvaluationResponse,
    TriageRequest,
    TriageResponse,
)
from src.adapters.outbound.factory import create_incident_service
from src.application.services import IncidentNotFoundError, IncidentService, ValidationError


def create_app(service: Optional[IncidentService] = None) -> FastAPI:
    """Construye la aplicación; las pruebas inyectan un `IncidentService` aislado."""
    incident_service = service or create_incident_service()
    app = FastAPI(title="IncidentOps API", version="0.4.0")

    @app.get(
        "/health",
        response_model=HealthResponse,
        responses={503: {"model": HealthResponse, "description": "Base de datos no disponible"}},
    )
    def health() -> JSONResponse:
        report = incident_service.check_health()
        return JSONResponse(
            status_code=200 if report.is_healthy else 503,
            content=HealthResponse(status=report.status, database=report.database).model_dump(),
        )

    @app.post("/api/v1/incidents/triage", response_model=TriageResponse)
    def triage_incident(payload: TriageRequest) -> TriageResponse:
        try:
            result = incident_service.triage_incident(payload.incident_id, payload.raw_text)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        data = asdict(result)
        data["similar_incident_ids"] = list(result.similar_incident_ids)
        return TriageResponse(**data)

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

    @app.post("/api/v1/incidents", response_model=IncidentCreatedResponse, status_code=201)
    def create_incident(payload: CreateIncidentRequest) -> IncidentCreatedResponse:
        try:
            registration = incident_service.create_incident(
                title=payload.title,
                raw_text=payload.raw_text,
                incident_id=payload.incident_id,
                created_at=payload.created_at,
                status=payload.status,
            )
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return IncidentCreatedResponse(**asdict(registration))

    @app.get("/api/v1/incidents/{incident_id}/sla", response_model=SLAEvaluationResponse)
    def incident_sla(
        incident_id: str,
        reference_time: Optional[datetime] = Query(default=None),
    ) -> SLAEvaluationResponse:
        try:
            evaluation = incident_service.evaluate_incident_sla(incident_id, reference_time)
        except IncidentNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return SLAEvaluationResponse(**asdict(evaluation))

    return app
