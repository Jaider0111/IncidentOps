"""Adaptador primario CLI (Typer) de IncidentOps.

Ejemplos:
    uv run python -m src.adapters.inbound.cli triage --incident-id INC-1001 --raw-text "HTTP 502 Bad Gateway en pasarela de pagos"
    uv run python -m src.adapters.inbound.cli summary --component payments-gateway --reference-time 2026-11-05T12:00:00
    uv run python -m src.adapters.inbound.cli create --title "Pasarela caída" --raw-text "HTTP 502 Bad Gateway en pasarela de pagos"
    uv run python -m src.adapters.inbound.cli sla --incident-id INC-3001 --reference-time 2026-11-09T09:00:00
    uv run python -m src.adapters.inbound.cli health

Para encadenar `create` y `sla` en procesos distintos usa una base en archivo:
`DATABASE_URL=sqlite:///incidentops.db`.
"""

from dataclasses import asdict
from datetime import datetime
import json
from typing import Any, Optional

import typer

from src.adapters.outbound.factory import create_incident_repository
from src.application.services import IncidentNotFoundError, IncidentService, ValidationError

app = typer.Typer(help="IncidentOps: triaje y consulta de incidentes desde la terminal.")


def _build_service() -> IncidentService:
    return IncidentService(create_incident_repository())


def _json_default(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Tipo no serializable: {type(value).__name__}")


def _print_json(data: Any) -> None:
    typer.echo(json.dumps(data, ensure_ascii=False, indent=2, default=_json_default))


def _parse_datetime(value: Optional[str], option: str) -> Optional[datetime]:
    if value is None:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        _fail(f"{option} no es una fecha ISO 8601 válida: '{value}'.")


def _fail(message: str) -> None:
    typer.echo(f"Error: {message}", err=True)
    raise typer.Exit(code=1)


@app.command()
def triage(
    incident_id: str = typer.Option(..., "--incident-id", help="Identificador del incidente."),
    raw_text: str = typer.Option(..., "--raw-text", help="Reporte en texto libre."),
) -> None:
    """Clasifica y enruta un reporte sin persistirlo (Hito 001)."""
    try:
        result = IncidentService().triage_incident(incident_id, raw_text)
    except ValidationError as exc:
        _fail(str(exc))
    _print_json(asdict(result))


@app.command()
def summary(
    component: Optional[str] = typer.Option(None, "--component", help="Filtra por componente."),
    reference_time: Optional[str] = typer.Option(
        None,
        "--reference-time",
        help="Instante local ISO 8601 para evaluar el SLA (por defecto, ahora).",
    ),
) -> None:
    """Resume los incidentes activos y sus incumplimientos de SLA (Hito 002)."""
    parsed_time = _parse_datetime(reference_time, "--reference-time")
    try:
        result = _build_service().get_active_incidents_summary(component, parsed_time)
    except ValidationError as exc:
        _fail(str(exc))
    _print_json(asdict(result))


@app.command()
def create(
    title: str = typer.Option(..., "--title", help="Título corto del incidente."),
    raw_text: str = typer.Option(..., "--raw-text", help="Reporte en texto libre."),
    incident_id: Optional[str] = typer.Option(
        None, "--incident-id", help="Identificador; si se omite se genera INC-<HEX8>."
    ),
    created_at: Optional[str] = typer.Option(
        None, "--created-at", help="Fecha de creación ISO 8601 (por defecto, ahora)."
    ),
    status: Optional[str] = typer.Option(None, "--status", help="Estado inicial (por defecto OPEN)."),
) -> None:
    """Registra un incidente y avisa si duplica a otro abierto (Hito 003)."""
    parsed_created = _parse_datetime(created_at, "--created-at")
    try:
        result = _build_service().create_incident(
            title=title,
            raw_text=raw_text,
            incident_id=incident_id,
            created_at=parsed_created,
            status=status,
        )
    except ValidationError as exc:
        _fail(str(exc))
    _print_json(asdict(result))


@app.command()
def sla(
    incident_id: str = typer.Option(..., "--incident-id", help="Identificador del incidente."),
    reference_time: Optional[str] = typer.Option(
        None, "--reference-time", help="Instante ISO 8601 de la auditoría (por defecto, ahora)."
    ),
) -> None:
    """Audita el SLA de un incidente registrado (Hito 003)."""
    parsed_time = _parse_datetime(reference_time, "--reference-time")
    try:
        result = _build_service().evaluate_incident_sla(incident_id, parsed_time)
    except (IncidentNotFoundError, ValidationError) as exc:
        _fail(str(exc))
    _print_json(asdict(result))


@app.command()
def health() -> None:
    """Comprueba la conectividad real con la base configurada (Hito 004)."""
    report = _build_service().check_health()
    _print_json(asdict(report))
    if not report.is_healthy:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
