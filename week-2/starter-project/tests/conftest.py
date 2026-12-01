"""Fixtures compartidas de las pruebas de aceptación BDD.

Cada prueba usa almacenamiento aislado: una base SQLite propia en `tmp_path`.
"""

from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from src.adapters.inbound.api.app import create_app
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.application.services import IncidentService
from src.domain.models import Incident

# Jueves 2026-11-05 a mediodía: instante de referencia determinista para el SLA.
REFERENCE_TIME = datetime(2026, 11, 5, 12, 0)


def _incident(incident_id, component, severity, status, created, resolved=None) -> Incident:
    return Incident(
        incident_id=incident_id,
        title=f"Incidente {incident_id} en {component}",
        component=component,
        severity=severity,
        status=status,
        created_at=created,
        resolved_at=resolved,
    )


SEED_INCIDENTS = [
    # P0 abierto desde las 08:15: 225 min > 60 → incumplido.
    _incident("INC-2001", "payments-gateway", "P0", "OPEN", datetime(2026, 11, 5, 8, 15)),
    # P2 en curso desde las 09:10: 170 min hábiles de 480 → en plazo.
    _incident("INC-2002", "auth-identity", "P2", "IN_PROGRESS", datetime(2026, 11, 5, 9, 10)),
    # P1 abierto desde las 11:45: 15 min de 240 → en plazo.
    _incident("INC-2003", "database-cluster", "P1", "OPEN", datetime(2026, 11, 5, 11, 45)),
    # P0 resuelto: nunca debe aparecer en el resumen de activos.
    _incident(
        "INC-2004", "payments-gateway", "P0", "RESOLVED",
        datetime(2026, 11, 5, 7, 0), datetime(2026, 11, 5, 7, 40),
    ),
    # P1 en curso desde las 09:30: 150 min de 240 → en plazo, aún sin escalar (75% = 180).
    _incident("INC-2005", "payments-gateway", "P1", "IN_PROGRESS", datetime(2026, 11, 5, 9, 30)),
]


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "incidentops-test.db"


@pytest.fixture
def seeded_repository(db_path: Path) -> SQLiteIncidentRepository:
    repository = SQLiteIncidentRepository(str(db_path))
    for incident in SEED_INCIDENTS:
        repository.save_incident(incident)
    return repository


@pytest.fixture
def empty_repository(tmp_path: Path) -> SQLiteIncidentRepository:
    return SQLiteIncidentRepository(str(tmp_path / "incidentops-empty.db"))


@pytest.fixture
def api_client() -> TestClient:
    """Cliente REST sin estado para el Hito 001 (triaje sin persistencia)."""
    return TestClient(create_app(IncidentService()))


@pytest.fixture
def seeded_api_client(seeded_repository: SQLiteIncidentRepository) -> TestClient:
    return TestClient(create_app(IncidentService(seeded_repository)))


@pytest.fixture
def empty_api_client(empty_repository: SQLiteIncidentRepository) -> TestClient:
    return TestClient(create_app(IncidentService(empty_repository)))


@pytest.fixture
def cli_runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def seeded_database_url(
    seeded_repository: SQLiteIncidentRepository, db_path: Path, monkeypatch: pytest.MonkeyPatch
) -> str:
    """Apunta `DATABASE_URL` a la base sembrada para que la CLI la use."""
    url = f"sqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    return url
