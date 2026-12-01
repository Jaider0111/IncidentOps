"""Casos de uso compartidos de IncidentOps.

`IncidentService` es el único punto de entrada que usan los adaptadores primarios
(REST, CLI y, en el futuro, MCP). Orquesta el dominio puro de `src/domain/` y los
puertos de `src/application/ports.py`, sin conocer frameworks ni motores de BD.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

from src.application.ports import IncidentRepositoryPort
from src.domain.models import IncidentStatus, SeverityLevel, TriageResult
from src.domain.sla_calculator import evaluate_sla_status
from src.domain.triage_rules import classify_incident_report


class ValidationError(ValueError):
    """Entrada inválida para un caso de uso (REST la traduce a 422, CLI a código 1)."""


@dataclass(frozen=True)
class ActiveIncidentDetail:
    """Detalle de un incidente activo con su evaluación de SLA."""

    incident_id: str
    title: str
    component: str
    severity: SeverityLevel
    status: IncidentStatus
    elapsed_minutes: int
    is_breached: bool
    requires_escalation: bool


@dataclass(frozen=True)
class ActiveIncidentsSummary:
    """Resumen de incidentes activos (Hito 002)."""

    total_active: int
    breached_count: int
    incidents: List[ActiveIncidentDetail] = field(default_factory=list)


def _require_text(value: Optional[str], field_name: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValidationError(f"El campo '{field_name}' no puede estar vacío.")
    return cleaned


class IncidentService:
    """Casos de uso de triaje y consulta de incidentes."""

    def __init__(self, repository: Optional[IncidentRepositoryPort] = None) -> None:
        self._repository = repository

    def triage_incident(self, incident_id: str, raw_text: str) -> TriageResult:
        """Clasifica y enruta un reporte sin persistirlo (Hito 001)."""
        clean_id = _require_text(incident_id, "incident_id")
        clean_text = _require_text(raw_text, "raw_text")
        return classify_incident_report(clean_id, clean_text)

    def get_active_incidents_summary(
        self,
        component_filter: Optional[str] = None,
        reference_time: Optional[datetime] = None,
    ) -> ActiveIncidentsSummary:
        """Resume los incidentes OPEN/IN_PROGRESS y su SLA (Hito 002).

        Args:
            component_filter: componente a filtrar (`None` = todos).
            reference_time: instante local sin zona horaria contra el que se mide
                el SLA; por defecto, el instante actual.
        """
        if self._repository is None:
            raise RuntimeError("IncidentService requiere un repositorio para consultar incidentes.")

        component = None
        if component_filter is not None:
            component = _require_text(component_filter, "component")

        if reference_time is None:
            reference_time = datetime.now()
        elif reference_time.tzinfo is not None:
            raise ValidationError(
                "'reference_time' debe ser una fecha local sin zona horaria "
                "(ISO 8601, p. ej. 2026-11-05T12:00:00)."
            )

        details: List[ActiveIncidentDetail] = []
        for incident in self._repository.list_active_incidents(component):
            try:
                evaluation = evaluate_sla_status(incident, reference_time=reference_time)
            except ValueError as exc:
                raise ValidationError(
                    f"'reference_time' es anterior a la creación de {incident.incident_id}."
                ) from exc
            details.append(
                ActiveIncidentDetail(
                    incident_id=incident.incident_id,
                    title=incident.title,
                    component=incident.component,
                    severity=incident.severity,
                    status=incident.status,
                    elapsed_minutes=evaluation.elapsed_minutes,
                    is_breached=evaluation.is_breached,
                    requires_escalation=evaluation.requires_escalation,
                )
            )

        return ActiveIncidentsSummary(
            total_active=len(details),
            breached_count=sum(1 for item in details if item.is_breached),
            incidents=details,
        )
