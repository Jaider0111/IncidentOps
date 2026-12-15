"""Semana 5: casos borde reales del núcleo (skill qa-test-auditor). Sin red, sin Docker, sin Gemini.

Cada valor esperado se calcula a mano a partir de ADR-002 (SLA) y de las reglas de triaje; los pares
de valores a ambos lados de cada umbral hacen que una condición invertida rompa la prueba.
"""

from datetime import datetime, timedelta, timezone

import pytest

from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.application.services import (
    IncidentNotFoundError,
    IncidentService,
    RepositoryNotConfiguredError,
    ValidationError,
)
from src.domain.models import Incident
from src.domain.sla_calculator import (
    _run_demo,
    evaluate_sla_status,
    get_sla_rule_for_severity,
    normalize_timestamp,
)
from src.domain.triage_rules import classify_incident_report
from tests.fakes_week3 import InMemorySemanticStore

# 2026-11-05 jueves · 2026-11-06 viernes · 2026-11-07 sábado · 2026-11-09 lunes.
FRI_17 = datetime(2026, 11, 6, 17, 0)
MON_09 = datetime(2026, 11, 9, 9, 0)
CLOCK = lambda: datetime(2026, 11, 5, 10, 0)  # noqa: E731


def _inc(severity, created, status="OPEN", resolved=None, incident_id="INC-Q1") -> Incident:
    return Incident(incident_id, "Caso", "reporting-api", severity, status, created, resolved_at=resolved)


# --- sla_calculator: horario hábil vs. 24/7 ------------------------------------------------------


@pytest.mark.parametrize("severity, minutes, breached", [
    ("P0", 3840, True),    # 24/7: vie 17:00 → lun 09:00 = 64 h
    ("P1", 3840, True),
    ("P2", 120, False),    # hábil: vie 17-18 (60) + lun 08-09 (60)
    ("P3", 120, False),
])
def test_weekend_counts_only_for_24x7_severities(severity, minutes, breached):
    result = evaluate_sla_status(_inc(severity, FRI_17), reference_time=MON_09)
    assert (result.elapsed_minutes, result.is_breached) == (minutes, breached)
    assert result.remaining_minutes == get_sla_rule_for_severity(severity).max_resolution_minutes - minutes


def test_business_hours_ignore_whole_weekend_and_out_of_hours():
    saturday = evaluate_sla_status(_inc("P3", datetime(2026, 11, 7, 9, 0)), datetime(2026, 11, 8, 20, 0))
    night = evaluate_sla_status(_inc("P2", datetime(2026, 11, 5, 18, 0)), datetime(2026, 11, 6, 7, 59))
    assert saturday.elapsed_minutes == 0 and saturday.requires_escalation is False
    assert night.elapsed_minutes == 0


@pytest.mark.parametrize("minutes, breached, escalate", [
    (44, False, False),   # 44 < 45 (75% de 60)
    (45, False, True),    # umbral exacto de escalamiento
    (60, False, True),    # justo en el SLA: aún no incumple (> estricto)
    (61, True, True),
])
def test_p0_thresholds_on_both_sides(minutes, breached, escalate):
    created = datetime(2026, 11, 5, 8, 0)
    result = evaluate_sla_status(_inc("P0", created), created + timedelta(minutes=minutes))
    assert (result.elapsed_minutes, result.is_breached, result.requires_escalation) == (minutes, breached, escalate)


def test_resolved_incident_uses_resolved_at_and_never_escalates():
    created = datetime(2026, 11, 5, 8, 0)
    resolved = evaluate_sla_status(
        _inc("P0", created, status="RESOLVED", resolved=created + timedelta(minutes=90)),
        reference_time=created + timedelta(days=3),
    )
    assert resolved.elapsed_minutes == 90 and resolved.is_breached is True
    assert resolved.requires_escalation is False


def test_aware_timestamps_are_converted_to_operations_time():
    created_utc = datetime(2026, 11, 5, 13, 0, tzinfo=timezone.utc)  # = 08:00 en UTC−05:00
    assert normalize_timestamp(created_utc) == datetime(2026, 11, 5, 8, 0)
    result = evaluate_sla_status(_inc("P0", created_utc), reference_time=datetime(2026, 11, 5, 8, 30))
    assert result.elapsed_minutes == 30


def test_invalid_inputs_are_rejected():
    with pytest.raises(ValueError, match="anterior"):
        evaluate_sla_status(_inc("P1", MON_09), reference_time=FRI_17)
    with pytest.raises(ValueError, match="Severidad no válida"):
        get_sla_rule_for_severity("P9")  # type: ignore[arg-type]


def test_sla_demo_verifies_all_documented_edge_cases(capsys):
    _run_demo()
    assert "Resultado: 9/9 casos correctos." in capsys.readouterr().out


# --- triage_rules: todas las rutas --------------------------------------------------------------


@pytest.mark.parametrize("text, severity, component, team, key", [
    ("Al cambiar company_id veo facturas pertenecientes a otra organización",
     "P0", "tenant-authorization", "Security-IAM", "tenant-authorization:cross-tenant-data-exposure"),
    ("La pasarela de pagos devuelve HTTP 502 Bad Gateway",
     "P0", "payments-gateway", "Backend-Core", "payments-gateway:http-502-outage"),
    ("Consulta: ¿la pasarela de pagos acepta tarjetas prepago?",
     "P3", "payments-gateway", "Backend-Core", "payments-gateway:http-502-outage"),
    ("Nodo primario de PostgreSQL al 94% de conexiones con timeouts",
     "P1", "database-cluster", "Data-DBA", "database-cluster:connection-pool-saturation"),
    ("PostgreSQL usa el 89% de conexiones con timeouts",
     "P3", "database-cluster", "Data-DBA", "database-cluster:connection-pool-saturation"),
    ("Mi cuenta bloqueada tras tres intentos, necesito entrar HOY URGENTE",
     "P2", "auth-identity", "Security-IAM", "auth-identity:individual-account-locked"),
    ("El certificado TLS de staging vence en 14 días",
     "P3", "infra-certificates", "Platform-SRE", "infra-certificates:staging-certificate-expiration"),
    ("Cambien el color del botón de exportar CSV",
     "P3", "frontend-ui", "Backend-Core", "frontend-ui:cosmetic-button-styling"),
    ("La exportación a Excel tarda 20 segundos",
     "P2", "reporting-api", "Backend-Core", "reporting-api:slow-export-generation"),
    ("El dashboard tarda 4.5 segundos con 10,000 órdenes",
     "P2", "reporting-api", "Backend-Core", "reporting-api:slow-large-dataset-query"),
    ("El dashboard muestra los datos correctamente",
     "P3", "reporting-api", "Backend-Core", "reporting-api:slow-large-dataset-query"),
    ("Algo raro pasa con el sistema",
     "P3", "reporting-api", "Backend-Core", "reporting-api:slow-large-dataset-query"),
])
def test_triage_routes(text, severity, component, team, key):
    result = classify_incident_report("INC-T", text)
    assert (result.severity, result.component, result.recommended_team, result.duplicate_group_key) == (
        severity, component, team, key)


def test_urgency_words_do_not_raise_severity():
    calm = classify_incident_report("A", "He intentado ingresar a mi cuenta y aparece bloqueada")
    urgent = classify_incident_report("B", "URGENTE!!! He intentado ingresar a mi cuenta y aparece bloqueada HOY")
    assert calm.severity == urgent.severity == "P2"


# --- IncidentService: validaciones y errores ------------------------------------------------------


@pytest.fixture
def service() -> IncidentService:
    return IncidentService(SQLiteIncidentRepository(":memory:"), clock=CLOCK, id_factory=lambda: "INC-AUTO0001")


@pytest.mark.parametrize("kwargs, message", [
    ({"title": " ", "raw_text": "x"}, "title"),
    ({"title": "t", "raw_text": ""}, "raw_text"),
    ({"title": "t", "raw_text": "x", "incident_id": "  "}, "incident_id"),
    ({"title": "t", "raw_text": "x", "status": "CLOSED"}, "status"),
])
def test_create_incident_validations(service, kwargs, message):
    with pytest.raises(ValidationError, match=message):
        service.create_incident(**kwargs)


def test_create_incident_generates_id_and_detects_heuristic_duplicate(service):
    first = service.create_incident("Pagos", "HTTP 502 Bad Gateway en pasarela de pagos")
    second = service.create_incident("Pagos otra vez", "Pasarela de pagos con 502", incident_id="INC-2")
    assert first.incident_id == "INC-AUTO0001" and first.is_duplicate is False
    assert second.is_duplicate is True and second.duplicate_of == ["INC-AUTO0001"]
    assert second.severity == "P0" and second.triage_strategy == "heuristic_fallback"


def test_resolved_incidents_are_not_duplicate_targets(service):
    service.create_incident("Pagos", "HTTP 502 en pasarela de pagos", incident_id="INC-1", status="RESOLVED")
    again = service.create_incident("Pagos", "HTTP 502 en pasarela de pagos", incident_id="INC-2")
    assert again.is_duplicate is False


def test_sla_lookup_errors(service):
    with pytest.raises(IncidentNotFoundError):
        service.evaluate_incident_sla("INC-NOPE")
    service.create_incident("P", "HTTP 502 en pasarela de pagos", incident_id="INC-1",
                            created_at=datetime(2026, 11, 5, 9, 0))
    with pytest.raises(ValidationError, match="anterior"):
        service.evaluate_incident_sla("INC-1", reference_time=datetime(2026, 11, 5, 8, 0))
    assert service.evaluate_incident_sla("INC-1", reference_time=datetime(2026, 11, 5, 9, 45)).requires_escalation


def test_operations_without_repository_raise_specific_error():
    bare = IncidentService()
    for call in (lambda: bare.create_incident("t", "x"), lambda: bare.get_active_incidents_summary(),
                 lambda: bare.evaluate_incident_sla("INC-1")):
        with pytest.raises(RepositoryNotConfiguredError):
            call()
    assert issubclass(RepositoryNotConfiguredError, RuntimeError)  # compatibilidad con los adaptadores
    assert bare.check_health().status == "error"


def test_search_similar_incidents_validations_and_results(service):
    with pytest.raises(ValidationError, match="query"):
        service.search_similar_incidents("  ")
    with pytest.raises(ValidationError, match="limit"):
        service.search_similar_incidents("pagos", limit=0)
    with pytest.raises(RuntimeError, match="índice semántico"):
        service.search_similar_incidents("pagos")

    store = InMemorySemanticStore()
    svc = IncidentService(SQLiteIncidentRepository(":memory:"), clock=CLOCK, semantic_store=store)
    svc.create_incident("Pagos caídos", "Checkout de pagos con tarjeta caído", incident_id="INC-1")
    svc.create_incident("Certificado", "Certificado TLS de staging vence", incident_id="INC-2")
    found = svc.search_similar_incidents("checkout pagos tarjeta", limit=1)
    assert [m.incident_id for m in found] == ["INC-1"]
    assert store.calls[-1] == {"limit": 1, "only_open": False, "min_similarity": 0.0}


def test_semantic_index_failure_never_blocks_registration():
    svc = IncidentService(SQLiteIncidentRepository(":memory:"), clock=CLOCK,
                          semantic_store=InMemorySemanticStore(fail=False))
    svc._semantic_store.index_incident = lambda *a: (_ for _ in ()).throw(ConnectionError("pgvector caído"))
    created = svc.create_incident("Pagos", "HTTP 502 en pasarela de pagos", incident_id="INC-1")
    assert created.incident_id == "INC-1"
    assert svc.evaluate_incident_sla("INC-1", reference_time=datetime(2026, 11, 5, 10, 30)).elapsed_minutes == 30


def test_health_check_reports_error_when_repository_raises():
    class Broken(SQLiteIncidentRepository):
        def check_health(self) -> bool:
            raise ConnectionError("db caída")

    assert IncidentService(Broken(":memory:")).check_health().status == "error"
    assert IncidentService(SQLiteIncidentRepository(":memory:")).check_health().is_healthy is True


def test_summary_rejects_timezone_and_empty_component(service):
    with pytest.raises(ValidationError, match="zona horaria"):
        service.get_active_incidents_summary(reference_time=datetime(2026, 11, 5, 12, 0, tzinfo=timezone.utc))
    with pytest.raises(ValidationError, match="component"):
        service.get_active_incidents_summary(component_filter="   ")
