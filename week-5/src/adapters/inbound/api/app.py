"""Adaptador primario REST (FastAPI) de IncidentOps.

Ejecutar en local:
    uv run uvicorn src.adapters.inbound.api.app:create_app --factory --reload

Semana 5 (V4, ADR-007):
- `INCIDENTOPS_API_KEY` no vacía exige la cabecera `X-API-Key` en `/api/v1/incidents*` (401 si falta
  o no coincide; comparación en tiempo constante). Vacía = acceso abierto (desarrollo, pruebas, CI).
  `/health` siempre es público para el healthcheck del contenedor.
- Cualquier excepción no controlada devuelve un 500 genérico; el detalle solo va al log del servidor.
"""

from dataclasses import asdict
from datetime import datetime
import hmac
import logging
import os
from typing import Optional

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Security
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader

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

logger = logging.getLogger(__name__)

API_KEY_ENV = "INCIDENTOPS_API_KEY"
API_KEY_HEADER = "X-API-Key"
GENERIC_500_DETAIL = "Error interno inesperado al procesar la solicitud."
_api_key_header = APIKeyHeader(name=API_KEY_HEADER, auto_error=False)


def _verify_optional_api_key(provided: Optional[str] = Security(_api_key_header)) -> None:
    """Exige `X-API-Key` solo si `INCIDENTOPS_API_KEY` está definida (se lee en cada petición)."""
    expected = os.environ.get(API_KEY_ENV, "").strip()
    if not expected:
        return
    if provided is None or not hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(
            status_code=401,
            detail="API key ausente o inválida.",
            headers={"WWW-Authenticate": "ApiKey"},
        )


def create_app(service: Optional[IncidentService] = None) -> FastAPI:
    """Construye la aplicación; las pruebas inyectan un `IncidentService` aislado."""
    incident_service = service or create_incident_service()
    app = FastAPI(title="IncidentOps API", version="0.5.0")
    incidents = APIRouter(dependencies=[Depends(_verify_optional_api_key)])

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        # Sin trazas, rutas, SQL ni nombres internos en la respuesta (OWASP API8); el detalle va al log.
        logger.exception("Error no controlado en %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": GENERIC_500_DETAIL})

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

    @incidents.post("/api/v1/incidents/triage", response_model=TriageResponse)
    def triage_incident(payload: TriageRequest) -> TriageResponse:
        try:
            result = incident_service.triage_incident(payload.incident_id, payload.raw_text)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        data = asdict(result)
        data["similar_incident_ids"] = list(result.similar_incident_ids)
        return TriageResponse(**data)

    @incidents.get("/api/v1/incidents/summary", response_model=ActiveIncidentsSummaryResponse)
    def active_incidents_summary(
        component: Optional[str] = Query(default=None),
        reference_time: Optional[datetime] = Query(default=None),
    ) -> ActiveIncidentsSummaryResponse:
        try:
            summary = incident_service.get_active_incidents_summary(component, reference_time)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return ActiveIncidentsSummaryResponse(**asdict(summary))

    @incidents.post("/api/v1/incidents", response_model=IncidentCreatedResponse, status_code=201)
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

    @incidents.get("/api/v1/incidents/{incident_id}/sla", response_model=SLAEvaluationResponse)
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

    app.include_router(incidents)
    return app
