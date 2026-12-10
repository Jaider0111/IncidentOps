"""Módulo determinista para el cálculo y evaluación de acuerdos de nivel de servicio (SLA).

Reglas (ver `docs/adr/002-calculo-sla-horario-habil.md`):
- P0 y P1 (`operates_24x7=True`) cuentan minutos de calendario continuo.
- P2 y P3 (`operates_24x7=False`) solo cuentan minutos dentro del horario hábil:
  lunes a viernes de 08:00 a 18:00 (máximo 600 minutos por día). Sábados, domingos y
  minutos fuera de la ventana no descuentan SLA.
- Un incidente no resuelto requiere escalamiento cuando alcanza el 75% de su SLA
  (`escalation_threshold_ratio`) o cuando ya lo incumplió.
- Todas las marcas de tiempo se comparan en hora local de Operaciones (`normalize_timestamp`):
  las naive ya están en esa hora y las aware se convierten a `OPERATIONS_TZ` (UTC−05:00).
"""

from datetime import datetime, time, timedelta, timezone
from typing import Dict, List, Tuple

from src.domain.models import Incident, SLAEvaluation, SLARule, SeverityLevel

SLA_POLICY_TABLE: Dict[SeverityLevel, SLARule] = {
    "P0": SLARule(severity="P0", max_resolution_minutes=60, operates_24x7=True),
    "P1": SLARule(severity="P1", max_resolution_minutes=240, operates_24x7=True),
    "P2": SLARule(severity="P2", max_resolution_minutes=480, operates_24x7=False),
    "P3": SLARule(severity="P3", max_resolution_minutes=1440, operates_24x7=False),
}


def get_sla_rule_for_severity(severity: SeverityLevel) -> SLARule:
    """Obtiene la regla de SLA aplicable a una severidad validada contra la tabla."""
    if severity not in SLA_POLICY_TABLE:
        raise ValueError(f"Severidad no válida: {severity}")
    return SLA_POLICY_TABLE[severity]


# Hora local de Operaciones (Colombia, sin horario de verano). Offset fijo para no depender de tzdata.
OPERATIONS_TZ = timezone(timedelta(hours=-5))


def normalize_timestamp(value: datetime) -> datetime:
    """Devuelve `value` como fecha naive en hora local de Operaciones.

    - naive: se asume que ya está en hora local y se devuelve igual.
    - aware: se convierte a `OPERATIONS_TZ` y se descarta la zona.
    Así se pueden comparar y restar fechas de ambos tipos sin `TypeError`.
    """
    if value.tzinfo is None or value.utcoffset() is None:
        return value
    return value.astimezone(OPERATIONS_TZ).replace(tzinfo=None)


BUSINESS_DAY_START = time(8, 0)
BUSINESS_DAY_END = time(18, 0)
BUSINESS_WEEKDAYS = range(0, 5)  # lunes (0) a viernes (4)


def _calendar_minutes(start: datetime, end: datetime) -> int:
    """Minutos completos de calendario continuo (24/7) entre dos instantes."""
    return int((end - start).total_seconds() // 60)


def _business_minutes(start: datetime, end: datetime) -> int:
    """Minutos completos dentro del horario hábil entre `start` y `end`.

    Recorre una vez cada día del intervalo (O(D)) y suma la intersección de
    `[start, end]` con la ventana hábil de ese día.
    """
    total_seconds = 0.0
    day = start.date()
    while day <= end.date():
        if day.weekday() in BUSINESS_WEEKDAYS:
            window_start = datetime.combine(day, BUSINESS_DAY_START)
            window_end = datetime.combine(day, BUSINESS_DAY_END)
            overlap_start = max(start, window_start)
            overlap_end = min(end, window_end)
            if overlap_end > overlap_start:
                total_seconds += (overlap_end - overlap_start).total_seconds()
        day += timedelta(days=1)
    return int(total_seconds // 60)


def evaluate_sla_status(incident: Incident, reference_time: datetime) -> SLAEvaluation:
    """Evalúa si un incidente ha incumplido su SLA o requiere escalamiento preventivo.

    Args:
        incident: Entidad del incidente a evaluar.
        reference_time: Marca de tiempo actual o de cierre contra la cual medir.

    Returns:
        SLAEvaluation con los minutos transcurridos, restantes y banderas de estado.
    """
    rule = get_sla_rule_for_severity(incident.severity)
    created_at = normalize_timestamp(incident.created_at)
    end_time = normalize_timestamp(incident.resolved_at or reference_time)

    if end_time < created_at:
        raise ValueError("El tiempo de referencia no puede ser anterior a la creación.")

    if rule.operates_24x7:
        elapsed_minutes = _calendar_minutes(created_at, end_time)
    else:
        elapsed_minutes = _business_minutes(created_at, end_time)

    remaining_minutes = rule.max_resolution_minutes - elapsed_minutes
    is_breached = elapsed_minutes > rule.max_resolution_minutes

    escalation_limit = int(rule.max_resolution_minutes * rule.escalation_threshold_ratio)
    requires_escalation = incident.status != "RESOLVED" and (
        is_breached or elapsed_minutes >= escalation_limit
    )

    return SLAEvaluation(
        incident_id=incident.incident_id,
        severity=incident.severity,
        elapsed_minutes=elapsed_minutes,
        allowed_minutes=rule.max_resolution_minutes,
        remaining_minutes=remaining_minutes,
        is_breached=is_breached,
        requires_escalation=requires_escalation,
    )


def _edge_cases() -> List[Tuple[str, Incident, datetime, int, bool, bool]]:
    """Casos borde: (descripción, incidente, evaluación, minutos, incumplido, escalar)."""

    def make(case_id: str, severity: SeverityLevel, created: datetime) -> Incident:
        return Incident(
            incident_id=case_id,
            title=f"Caso borde {case_id}",
            component="reporting-api",
            severity=severity,
            status="OPEN",
            created_at=created,
        )

    # 2026-11-05 es jueves; 2026-11-06 viernes; 2026-11-09 lunes.
    return [
        ("P2 vie 17:00 -> lun 09:00 (cruza fin de semana)",
         make("EDGE-1", "P2", datetime(2026, 11, 6, 17, 0)), datetime(2026, 11, 9, 9, 0),
         120, False, False),
        ("P2 vie 18:30 -> lun 08:30 (creado fuera de horario)",
         make("EDGE-2", "P2", datetime(2026, 11, 6, 18, 30)), datetime(2026, 11, 9, 8, 30),
         30, False, False),
        ("P2 sáb 10:00 -> lun 10:00 (creado en fin de semana)",
         make("EDGE-3", "P2", datetime(2026, 11, 7, 10, 0)), datetime(2026, 11, 9, 10, 0),
         120, False, False),
        ("P3 jue 16:00 -> mar 09:00 (varios días)",
         make("EDGE-4", "P3", datetime(2026, 11, 5, 16, 0)), datetime(2026, 11, 10, 9, 0),
         1380, False, True),
        ("P2 vie 08:00 -> vie 22:00 sig. semana (semana completa)",
         make("EDGE-5", "P2", datetime(2026, 11, 6, 8, 0)), datetime(2026, 11, 13, 22, 0),
         3600, True, True),
        ("P0 vie 17:00 -> lun 09:00 (24/7, cuenta el fin de semana)",
         make("EDGE-6", "P0", datetime(2026, 11, 6, 17, 0)), datetime(2026, 11, 9, 9, 0),
         3840, True, True),
        ("P2 jue 08:00 -> jue 14:00 (360 min = 75%, escala sin incumplir)",
         make("EDGE-7", "P2", datetime(2026, 11, 5, 8, 0)), datetime(2026, 11, 5, 14, 0),
         360, False, True),
        ("P2 jue 08:00 -> jue 13:59 (359 min, aún no escala)",
         make("EDGE-8", "P2", datetime(2026, 11, 5, 8, 0)), datetime(2026, 11, 5, 13, 59),
         359, False, False),
        ("P1 jue 10:00 -> jue 13:00 (180 min = 75% de 240)",
         make("EDGE-9", "P1", datetime(2026, 11, 5, 10, 0)), datetime(2026, 11, 5, 13, 0),
         180, False, True),
    ]


def _run_demo() -> None:
    """Verifica de forma determinista los casos borde del cálculo de SLA."""
    print("=== Verificación de Cálculo de SLA (24/7 vs. horario hábil L-V 08:00-18:00) ===")
    print(f"{'Caso':<70} | {'Min.':>5} | {'Esp.':>5} | {'Incump.':<7} | {'Escalar':<7} | OK")
    print("-" * 112)
    failures = 0
    for description, incident, reference, minutes, breached, escalate in _edge_cases():
        result = evaluate_sla_status(incident, reference_time=reference)
        ok = (
            result.elapsed_minutes == minutes
            and result.is_breached == breached
            and result.requires_escalation == escalate
        )
        failures += 0 if ok else 1
        print(
            f"{description:<70} | {result.elapsed_minutes:>5} | {minutes:>5} | "
            f"{str(result.is_breached):<7} | {str(result.requires_escalation):<7} | "
            f"{'OK' if ok else 'FALLA'}"
        )
    print("-" * 112)
    total = len(_edge_cases())
    print(f"Resultado: {total - failures}/{total} casos correctos.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    _run_demo()
