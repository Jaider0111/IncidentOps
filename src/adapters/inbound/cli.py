"""Adaptador primario CLI (Typer) de IncidentOps.

Ejemplos:
    uv run python -m src.adapters.inbound.cli triage --incident-id INC-1001 --raw-text "HTTP 502 Bad Gateway en pasarela de pagos"
    uv run python -m src.adapters.inbound.cli summary --component payments-gateway --reference-time 2026-11-05T12:00:00
"""

from dataclasses import asdict
from datetime import datetime
import json
from typing import Any, Optional

import typer

from src.adapters.outbound.factory import create_incident_repository
from src.application.services import IncidentService, ValidationError

app = typer.Typer(help="IncidentOps: triaje y consulta de incidentes desde la terminal.")


def _build_service() -> IncidentService:
    return IncidentService(create_incident_repository())


def _print_json(data: Any) -> None:
    typer.echo(json.dumps(data, ensure_ascii=False, indent=2))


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
    parsed_time: Optional[datetime] = None
    if reference_time is not None:
        try:
            parsed_time = datetime.fromisoformat(reference_time)
        except ValueError:
            _fail(f"--reference-time no es una fecha ISO 8601 válida: '{reference_time}'.")
    try:
        result = _build_service().get_active_incidents_summary(component, parsed_time)
    except ValidationError as exc:
        _fail(str(exc))
    _print_json(asdict(result))


if __name__ == "__main__":
    app()
