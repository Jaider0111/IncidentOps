"""Pruebas de aceptación BDD de `specs/004-postgres-container-runtime/spec.md` (Hito 004).

Corren sin Docker ni red (RNF-002). La prueba de contrato contra PostgreSQL real solo se
ejecuta si existe `TEST_POSTGRES_URL` (por ejemplo, con `docker compose` levantado).
"""

from datetime import datetime
import json
import os
from pathlib import Path
import time
import uuid

from fastapi.testclient import TestClient
import pytest

from src.adapters.inbound.api.app import create_app
from src.adapters.inbound.cli import app as cli_app
from src.adapters.outbound.factory import create_repository
from src.adapters.outbound.postgres_repository import PostgresIncidentRepository
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.application.ports import IncidentRepositoryPort
from src.application.services import IncidentService
from src.domain.models import Incident

PROJECT_ROOT = Path(__file__).resolve().parents[1]
HEALTHY = {"status": "ok", "database": "connected"}
UNHEALTHY = {"status": "error", "database": "unavailable"}
# Puerto 1 en localhost: conexión rechazada al instante, sin depender de la red.
UNREACHABLE_POSTGRES_URL = "postgresql://incidentops:incidentops@127.0.0.1:1/incidentops"


class UnavailableRepository(SQLiteIncidentRepository):
    """Doble de prueba: un almacenamiento cuya consulta de salud falla."""

    def check_health(self) -> bool:
        return False


def test_bdd_escenario_1_health_operativo_api_y_cli(cli_runner, tmp_path, monkeypatch):
    # Given el servicio con una base disponible (SQLite real en archivo)
    url = f"sqlite:///{(tmp_path / 'health.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    client = TestClient(create_app(IncidentService(create_repository(url))))
    # When Plataforma consulta GET /health y ejecuta `health`
    response = client.get("/health")
    result = cli_runner.invoke(cli_app, ["health"])
    # Then 200 / código 0 con el mismo JSON
    assert response.status_code == 200
    assert response.json() == HEALTHY
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == HEALTHY


def test_bdd_escenario_2_health_503_si_la_base_no_responde(cli_runner, tmp_path, monkeypatch):
    # Given un almacenamiento cuya consulta de salud falla
    client = TestClient(create_app(IncidentService(UnavailableRepository(str(tmp_path / "x.db")))))
    # When Plataforma consulta GET /health
    response = client.get("/health")
    # Then 503 con status error / database unavailable
    assert response.status_code == 503
    assert response.json() == UNHEALTHY
    # And la terminal termina con código 1 y el mismo JSON (PostgreSQL inalcanzable real)
    monkeypatch.setenv("DATABASE_URL", UNREACHABLE_POSTGRES_URL)
    result = cli_runner.invoke(cli_app, ["health"])
    assert result.exit_code == 1
    assert json.loads(result.stdout) == UNHEALTHY


def test_bdd_escenario_3_seleccion_transparente_por_database_url(tmp_path, monkeypatch):
    # Given DATABASE_URL=postgresql://… → adaptador PostgreSQL (sin conectarse aún)
    pg = create_repository("postgresql://u:p@db:5432/incidentops")
    assert isinstance(pg, PostgresIncidentRepository)
    assert isinstance(create_repository("postgres://u:p@db/incidentops"), PostgresIncidentRepository)
    # And sqlite:///… o sin variable → SQLite (en memoria por defecto)
    file_repo = create_repository(f"sqlite:///{(tmp_path / 'a.db').as_posix()}")
    assert isinstance(file_repo, SQLiteIncidentRepository)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    default_repo = create_repository()
    assert isinstance(default_repo, SQLiteIncidentRepository)
    assert default_repo.check_health() is True
    # And ambos cumplen exactamente el mismo puerto
    for repo in (pg, file_repo, default_repo):
        assert isinstance(repo, IncidentRepositoryPort)
    # And un esquema no soportado es un error de configuración
    with pytest.raises(ValueError, match="no soportada"):
        create_repository("mysql://u:p@db/incidentops")


def test_bdd_escenario_4_orquestacion_api_y_db():
    # Given el repositorio con su definición de contenedores
    dockerfile = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    compose = (PROJECT_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    dockerignore = (PROJECT_ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    # Then la imagen usa Python 3.12 slim + uv con dependencias congeladas
    assert dockerfile.startswith("#") and "FROM python:3.12-slim" in dockerfile
    assert "uv==" in dockerfile and "uv sync --frozen --no-dev" in dockerfile
    assert "create_app" in dockerfile and "--factory" in dockerfile
    # And la imagen queda limpia (RNF-006)
    for entry in (".venv", ".git", "**/__pycache__", "*.db", "tests", ".env"):
        assert entry in dockerignore
    # And compose define db (postgres:16-alpine, volumen, pg_isready) y api (DATABASE_URL → db)
    assert "\n  db:\n" in compose and "\n  api:\n" in compose
    assert "image: pgvector/pgvector:pg16" in compose  # ADR-005: pgvector
    assert "pgdata:/var/lib/postgresql/data" in compose and "\nvolumes:\n  pgdata:" in compose
    assert "pg_isready" in compose
    assert "DATABASE_URL: postgresql://" in compose and "@db:5432/" in compose
    assert "condition: service_healthy" in compose
    assert "localhost:8000/health" in compose


# --- Remediación de /speckit-analyze (T016, T017) -------------------------------------------


def test_health_con_postgres_inalcanzable_responde_503_en_tiempo_acotado():
    client = TestClient(create_app(IncidentService(create_repository(UNREACHABLE_POSTGRES_URL))))
    start = time.perf_counter()
    response = client.get("/health")
    elapsed = time.perf_counter() - start
    assert response.status_code == 503
    assert response.json() == UNHEALTHY
    assert elapsed < 5


def _sqlite_repo(tmp_path):
    return SQLiteIncidentRepository(str(tmp_path / "contract.db"))


def _postgres_repo(tmp_path):
    url = os.environ.get("TEST_POSTGRES_URL")
    if not url:
        pytest.skip("Define TEST_POSTGRES_URL para probar el contrato contra PostgreSQL real.")
    return PostgresIncidentRepository(url)


@pytest.mark.parametrize("make_repo", [_sqlite_repo, _postgres_repo], ids=["sqlite", "postgres"])
def test_contrato_del_puerto_es_igual_en_ambos_motores(make_repo, tmp_path):
    repo = make_repo(tmp_path)
    assert isinstance(repo, IncidentRepositoryPort)
    assert repo.check_health() is True
    # IDs y clave únicos por ejecución: la base PostgreSQL puede tener datos previos.
    run = uuid.uuid4().hex[:6]
    key = f"contract-{run}:http-502-outage"
    component = f"contract-{run}"

    def make(suffix, status, created, team="Backend-Core"):
        return Incident(
            incident_id=f"C{run}-{suffix}",
            title=f"Contrato {suffix}",
            component=component,
            severity="P1",
            status=status,
            created_at=created,
            duplicate_group_key=key,
            recommended_team=team,
        )

    repo.save_incident(make("1", "OPEN", datetime(2026, 11, 6, 9, 0)))
    repo.save_incident(make("2", "RESOLVED", datetime(2026, 11, 6, 8, 0)))
    repo.save_incident(make("3", "ESCALATION_REQUIRED", datetime(2026, 11, 6, 10, 0)))
    repo.save_incident(make("4", "IN_PROGRESS", datetime(2026, 11, 6, 11, 0)))
    # Upsert: re-guardar cambia el título sin duplicar la fila
    repo.save_incident(make("1", "OPEN", datetime(2026, 11, 6, 9, 0), team="Platform-SRE"))

    stored = repo.get_incident(f"C{run}-1")
    assert stored is not None
    assert stored.created_at == datetime(2026, 11, 6, 9, 0)
    assert stored.recommended_team == "Platform-SRE"
    assert repo.get_incident(f"C{run}-404") is None

    duplicates = repo.find_open_duplicates(key, exclude_incident_id=f"C{run}-4")
    assert [i.incident_id for i in duplicates] == [f"C{run}-1", f"C{run}-3"]

    active = repo.list_active_incidents(component)
    assert [i.incident_id for i in active] == [f"C{run}-1", f"C{run}-4"]
