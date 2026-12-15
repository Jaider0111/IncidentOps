"""Casos de uso compartidos de IncidentOps.

`IncidentService` es el único punto de entrada que usan los adaptadores primarios
(REST, CLI y, en el futuro, MCP). Orquesta el dominio puro de `src/domain/` y los
puertos de `src/application/ports.py`, sin conocer frameworks ni motores de BD.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Callable, List, Optional
import logging
import uuid

from src.application.ports import (
    DuplicateDetectorPort,
    IncidentRepositoryPort,
    IncidentSemanticSearchPort,
    TriageClassifierPort,
)
from src.domain.models import (
    VALID_STATUSES,
    Incident,
    IncidentStatus,
    SeverityLevel,
    SLAEvaluation,
    SimilarIncidentMatch,
    TriageResult,
)
from src.domain.sla_calculator import evaluate_sla_status, normalize_timestamp
from src.domain.triage_rules import classify_incident_report

logger = logging.getLogger(__name__)


class ValidationError(ValueError):
    """Entrada inválida para un caso de uso (REST la traduce a 422, CLI a código 1)."""


class IncidentNotFoundError(LookupError):
    """El incidente solicitado no existe (REST lo traduce a 404, CLI a código 1)."""


class RepositoryNotConfiguredError(RuntimeError):
    """El caso de uso necesita persistencia y el servicio se compuso sin repositorio."""


def _new_incident_id() -> str:
    """Genera `INC-<HEX8>` (8 dígitos hexadecimales en mayúsculas)."""
    return f"INC-{uuid.uuid4().hex[:8].upper()}"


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


@dataclass(frozen=True)
class HealthReport:
    """Estado operativo del servicio y su almacenamiento (Hito 004)."""

    status: str  # "ok" | "error"
    database: str  # "connected" | "unavailable"

    @property
    def is_healthy(self) -> bool:
        return self.status == "ok"


@dataclass(frozen=True)
class IncidentRegistration:
    """Incidente recién registrado con su clasificación y alerta de duplicados (Hito 003)."""

    incident_id: str
    title: str
    status: IncidentStatus
    created_at: datetime
    severity: SeverityLevel
    component: str
    recommended_team: str
    duplicate_group_key: str
    rationale: str
    is_duplicate: bool
    duplicate_of: List[str] = field(default_factory=list)
    triage_strategy: str = "heuristic"
    similar_incident_ids: List[str] = field(default_factory=list)


def _require_text(value: Optional[str], field_name: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValidationError(f"El campo '{field_name}' no puede estar vacío.")
    return cleaned


class IncidentService:
    """Casos de uso de triaje, registro y consulta de incidentes.

    `clock` e `id_factory` se inyectan para que las pruebas sean deterministas; el
    dominio nunca lee el reloj por su cuenta (Constitución §I).
    """

    def __init__(
        self,
        repository: Optional[IncidentRepositoryPort] = None,
        clock: Callable[[], datetime] = datetime.now,
        id_factory: Callable[[], str] = _new_incident_id,
        semantic_store: Optional[IncidentSemanticSearchPort] = None,
        duplicate_detector: Optional[DuplicateDetectorPort] = None,
        triage_classifier: Optional[TriageClassifierPort] = None,
    ) -> None:
        self._semantic_store = semantic_store
        self._duplicate_detector = duplicate_detector
        self._triage_classifier = triage_classifier
        self._repository = repository
        self._clock = clock
        self._id_factory = id_factory

    def _require_repository(self) -> IncidentRepositoryPort:
        if self._repository is None:
            raise RepositoryNotConfiguredError("IncidentService requiere un repositorio para esta operación.")
        return self._repository

    def triage_incident(self, incident_id: str, raw_text: str) -> TriageResult:
        """Clasifica y enruta un reporte sin persistirlo (Hito 001)."""
        clean_id = _require_text(incident_id, "incident_id")
        clean_text = _require_text(raw_text, "raw_text")
        return self._classify(clean_id, clean_text)

    def _classify(self, incident_id: str, raw_text: str) -> TriageResult:
        if self._triage_classifier is None:
            # Sin clasificador inyectado se usa el motor de reglas: es el respaldo determinista (ADR-005).
            return replace(classify_incident_report(incident_id, raw_text), strategy="heuristic_fallback")
        return self._triage_classifier.classify(incident_id, raw_text)

    def search_similar_incidents(
        self, query: str, limit: int = 5, only_open: bool = False
    ) -> List[SimilarIncidentMatch]:
        """Busca incidentes parecidos por similitud coseno (Semana 3)."""
        clean_query = _require_text(query, "query")
        if limit <= 0:
            raise ValidationError("'limit' debe ser mayor que 0.")
        if self._semantic_store is None:
            raise RuntimeError("No hay índice semántico configurado (requiere PostgreSQL + GEMINI_API_KEY).")
        return self._semantic_store.search_similar(clean_query, limit=limit, only_open=only_open)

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
        repository = self._require_repository()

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
        for incident in repository.list_active_incidents(component):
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

    def create_incident(
        self,
        title: str,
        raw_text: str,
        incident_id: Optional[str] = None,
        created_at: Optional[datetime] = None,
        status: Optional[str] = None,
    ) -> IncidentRegistration:
        """Clasifica, detecta duplicados abiertos y guarda un incidente (Hito 003)."""
        repository = self._require_repository()
        clean_title = _require_text(title, "title")
        clean_text = _require_text(raw_text, "raw_text")
        clean_id = self._id_factory() if incident_id is None else _require_text(incident_id, "incident_id")
        clean_status = (status or "OPEN").strip().upper()
        if clean_status not in VALID_STATUSES:
            raise ValidationError(
                f"'status' debe ser uno de {', '.join(VALID_STATUSES)}; se recibió '{status}'."
            )
        created = normalize_timestamp(created_at if created_at is not None else self._clock())

        triage = self._classify(clean_id, clean_text)
        incident = Incident(
                incident_id=clean_id,
                title=clean_title,
                component=triage.component,
                severity=triage.severity,
                status=clean_status,  # type: ignore[arg-type]
                created_at=created,
                duplicate_group_key=triage.duplicate_group_key,
                recommended_team=triage.recommended_team,
            )
        if self._duplicate_detector is not None:
            detection = self._duplicate_detector.detect(incident, clean_text)
            duplicate_ids = list(detection.duplicate_of)
        else:
            duplicates = repository.find_open_duplicates(
                triage.duplicate_group_key, exclude_incident_id=clean_id
            )
            duplicate_ids = [item.incident_id for item in duplicates]
        repository.save_incident(incident)
        if self._semantic_store is not None:
            try:
                self._semantic_store.index_incident(incident, clean_text)
            except Exception:  # el índice semántico nunca bloquea el registro, pero queda en el log
                logger.warning("No se pudo indexar %s en el índice semántico.", clean_id, exc_info=True)
        return IncidentRegistration(
            incident_id=clean_id,
            title=clean_title,
            status=clean_status,  # type: ignore[arg-type]
            created_at=created,
            severity=triage.severity,
            component=triage.component,
            recommended_team=triage.recommended_team,
            duplicate_group_key=triage.duplicate_group_key,
            rationale=triage.rationale,
            is_duplicate=bool(duplicate_ids),
            duplicate_of=duplicate_ids,
            triage_strategy=triage.strategy,
            similar_incident_ids=list(triage.similar_incident_ids),
        )

    def evaluate_incident_sla(
        self, incident_id: str, reference_time: Optional[datetime] = None
    ) -> SLAEvaluation:
        """Audita el SLA de un incidente registrado en `reference_time` (Hito 003)."""
        repository = self._require_repository()
        clean_id = _require_text(incident_id, "incident_id")
        incident = repository.get_incident(clean_id)
        if incident is None:
            raise IncidentNotFoundError(f"No existe el incidente '{clean_id}'.")
        reference = normalize_timestamp(reference_time if reference_time is not None else self._clock())
        try:
            return evaluate_sla_status(incident, reference_time=reference)
        except ValueError as exc:
            raise ValidationError(
                f"'reference_time' es anterior a la creación de {clean_id}."
            ) from exc

    def check_health(self) -> HealthReport:
        """Ejecuta una consulta trivial real sobre el almacenamiento (Hito 004)."""
        healthy = False
        if self._repository is not None:
            try:
                healthy = bool(self._repository.check_health())
            except Exception:  # un adaptador defectuoso nunca debe tumbar el chequeo
                healthy = False
        if healthy:
            return HealthReport(status="ok", database="connected")
        return HealthReport(status="error", database="unavailable")
