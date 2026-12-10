"""Pruebas de aceptación BDD de `specs/003-incident-lifecycle-sla/spec.md` (Hito 003)."""

from datetime import datetime
import json
import re

from fastapi.testclient import TestClient
import pytest

from src.adapters.inbound.api.app import create_app
from src.adapters.inbound.cli import app as cli_app
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.application.services import IncidentService

INCIDENTS_URL = "/api/v1/incidents"
PAYMENTS_502 = "HTTP 502 Bad Gateway en pasarela de pagos"
SLOW_REPORTS = (
    "El dashboard de reportes históricos tarda cerca de 4.5 segundos en cargar cuando un "
    "cliente tiene más de 10,000 órdenes registradas."
)


def _sla_url(incident_id: str) -> str:
    return f"{INCIDENTS_URL}/{incident_id}/sla"


@pytest.fixture
def repository(tmp_path) -> SQLiteIncidentRepository:
    return SQLiteIncidentRepository(str(tmp_path / "incidentops-h003.db"))


@pytest.fixture
def client(repository) -> TestClient:
    return TestClient(create_app(IncidentService(repository)))


@pytest.fixture
def cli_database_url(tmp_path, monkeypatch) -> str:
    url = f"sqlite:///{(tmp_path / 'incidentops-cli.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    return url


def test_bdd_escenario_1_registro_inicial_sin_duplicados(client):
    # Given que no hay incidentes registrados
    # When Operaciones registra el reporte de la pasarela con INC-3001
    response = client.post(
        INCIDENTS_URL,
        json={"title": "Pasarela caída", "raw_text": PAYMENTS_502, "incident_id": "INC-3001"},
    )
    # Then el registro es exitoso, OPEN, clasificado y sin duplicados
    assert response.status_code == 201
    body = response.json()
    assert body["incident_id"] == "INC-3001"
    assert body["status"] == "OPEN"
    assert (body["severity"], body["component"], body["recommended_team"]) == (
        "P0",
        "payments-gateway",
        "Backend-Core",
    )
    assert body["duplicate_group_key"] == "payments-gateway:http-502-outage"
    assert body["is_duplicate"] is False
    assert body["duplicate_of"] == []
    # And el incidente quedó guardado y se puede auditar
    assert client.get(_sla_url("INC-3001")).status_code == 200


def test_bdd_escenario_2_duplicado_abierto_ignora_resueltos(client):
    # Given INC-3000 resuelto e INC-3001 abierto, ambos de la pasarela con HTTP 502
    resolved = client.post(
        INCIDENTS_URL,
        json={
            "title": "Caída anterior",
            "raw_text": PAYMENTS_502,
            "incident_id": "INC-3000",
            "status": "RESOLVED",
            "created_at": "2026-11-06T08:00:00",
        },
    )
    assert resolved.status_code == 201
    first = client.post(
        INCIDENTS_URL,
        json={
            "title": "Pasarela caída",
            "raw_text": PAYMENTS_502,
            "incident_id": "INC-3001",
            "created_at": "2026-11-06T09:00:00",
        },
    )
    assert first.json()["duplicate_of"] == []
    # When Operaciones registra el reporte equivalente INC-3002
    response = client.post(
        INCIDENTS_URL,
        json={"title": "Pagos rechazados", "raw_text": PAYMENTS_502, "incident_id": "INC-3002"},
    )
    # Then se registra con is_duplicate=true y solo apunta al abierto
    assert response.status_code == 201
    body = response.json()
    assert body["is_duplicate"] is True
    assert body["duplicate_of"] == ["INC-3001"]


def test_bdd_escenario_3_auditoria_sla_horario_habil(client):
    # Given un P2 de reporting-api registrado el viernes 2026-11-06 a las 17:00
    created = client.post(
        INCIDENTS_URL,
        json={
            "title": "Reportes lentos",
            "raw_text": SLOW_REPORTS,
            "incident_id": "INC-3003",
            "created_at": "2026-11-06T17:00:00",
        },
    )
    assert (created.json()["severity"], created.json()["component"]) == ("P2", "reporting-api")
    # When Operaciones audita su SLA el lunes 2026-11-09 a las 09:00
    response = client.get(_sla_url("INC-3003"), params={"reference_time": "2026-11-09T09:00:00"})
    # Then el fin de semana no cuenta
    assert response.status_code == 200
    assert response.json() == {
        "incident_id": "INC-3003",
        "severity": "P2",
        "elapsed_minutes": 120,
        "allowed_minutes": 480,
        "remaining_minutes": 360,
        "is_breached": False,
        "requires_escalation": False,
    }


def test_bdd_escenario_4_sla_inexistente_404_y_anterior_422(client):
    # Given que INC-9999 no existe
    # When se audita su SLA / Then 404
    assert client.get(_sla_url("INC-9999")).status_code == 404
    # And Given el P2 del escenario 3
    client.post(
        INCIDENTS_URL,
        json={
            "title": "Reportes lentos",
            "raw_text": SLOW_REPORTS,
            "incident_id": "INC-3003",
            "created_at": "2026-11-06T17:00:00",
        },
    )
    # When se audita con un instante anterior a su creación / Then 422
    response = client.get(_sla_url("INC-3003"), params={"reference_time": "2026-11-06T16:00:00"})
    assert response.status_code == 422


def test_bdd_escenario_5_paridad_cli_create_y_sla(cli_runner, cli_database_url, tmp_path):
    # Given una base vacía
    # When Soporte ejecuta create y luego sla desde la terminal
    created = cli_runner.invoke(
        cli_app,
        [
            "create",
            "--incident-id", "INC-3003",
            "--title", "Reportes lentos",
            "--raw-text", SLOW_REPORTS,
            "--created-at", "2026-11-06T17:00:00",
        ],
    )
    assert created.exit_code == 0, created.output
    audited = cli_runner.invoke(
        cli_app, ["sla", "--incident-id", "INC-3003", "--reference-time", "2026-11-09T09:00:00"]
    )
    assert audited.exit_code == 0, audited.output
    cli_created = json.loads(created.stdout)
    cli_sla = json.loads(audited.stdout)
    assert cli_created["is_duplicate"] is False and cli_created["duplicate_of"] == []
    assert (cli_sla["elapsed_minutes"], cli_sla["allowed_minutes"]) == (120, 480)

    # Then el JSON es idéntico al de la web para la misma operación
    web = TestClient(create_app(IncidentService(SQLiteIncidentRepository(str(tmp_path / "web.db")))))
    web_created = web.post(
        INCIDENTS_URL,
        json={
            "title": "Reportes lentos",
            "raw_text": SLOW_REPORTS,
            "incident_id": "INC-3003",
            "created_at": "2026-11-06T17:00:00",
        },
    ).json()
    web_sla = web.get(_sla_url("INC-3003"), params={"reference_time": "2026-11-09T09:00:00"}).json()
    assert cli_created == web_created
    assert cli_sla == web_sla

    # And un inexistente o un título vacío terminan con código 1
    missing = cli_runner.invoke(cli_app, ["sla", "--incident-id", "INC-9999"])
    assert missing.exit_code == 1
    blank = cli_runner.invoke(cli_app, ["create", "--title", "   ", "--raw-text", PAYMENTS_502])
    assert blank.exit_code == 1


# --- Remediación de /speckit-analyze (T017): bordes de FR-002, FR-003 y FR-008 ---------------


def test_valores_por_defecto_id_generado_fecha_del_reloj_y_estado_open(repository):
    fixed_now = datetime(2026, 11, 9, 10, 30)
    service = IncidentService(repository, clock=lambda: fixed_now)
    client = TestClient(create_app(service))

    response = client.post(INCIDENTS_URL, json={"title": "Pasarela", "raw_text": PAYMENTS_502})

    assert response.status_code == 201
    body = response.json()
    assert re.fullmatch(r"INC-[0-9A-F]{8}", body["incident_id"])
    assert body["created_at"] == "2026-11-09T10:30:00"
    assert body["status"] == "OPEN"


def test_fechas_con_zona_horaria_se_normalizan_a_hora_local(client):
    # 22:00Z del viernes = 17:00 hora local de Operaciones (UTC−05:00)
    created = client.post(
        INCIDENTS_URL,
        json={
            "title": "Reportes lentos",
            "raw_text": SLOW_REPORTS,
            "incident_id": "INC-3004",
            "created_at": "2026-11-06T22:00:00Z",
        },
    )
    assert created.json()["created_at"] == "2026-11-06T17:00:00"
    # Referencia naive contra creación aware: no falla y da las mismas cifras del escenario 3
    naive = client.get(_sla_url("INC-3004"), params={"reference_time": "2026-11-09T09:00:00"})
    aware = client.get(_sla_url("INC-3004"), params={"reference_time": "2026-11-09T14:00:00+00:00"})
    assert naive.status_code == aware.status_code == 200
    assert naive.json()["elapsed_minutes"] == aware.json()["elapsed_minutes"] == 120


def test_escalation_required_cuenta_como_abierto_para_duplicados(client):
    client.post(
        INCIDENTS_URL,
        json={
            "title": "Escalado",
            "raw_text": PAYMENTS_502,
            "incident_id": "INC-3010",
            "status": "ESCALATION_REQUIRED",
        },
    )
    again = client.post(
        INCIDENTS_URL, json={"title": "Otra vez", "raw_text": PAYMENTS_502, "incident_id": "INC-3011"}
    ).json()
    assert again["duplicate_of"] == ["INC-3010"]
    # Re-registrar el mismo ID no lo marca como duplicado de sí mismo
    same = client.post(
        INCIDENTS_URL, json={"title": "Otra vez", "raw_text": PAYMENTS_502, "incident_id": "INC-3011"}
    ).json()
    assert same["duplicate_of"] == ["INC-3010"]


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "", "raw_text": PAYMENTS_502},
        {"title": "Pasarela", "raw_text": "   "},
        {"title": "Pasarela", "raw_text": PAYMENTS_502, "status": "CLOSED"},
        {"title": "Pasarela", "raw_text": PAYMENTS_502, "incident_id": " "},
    ],
)
def test_registro_invalido_devuelve_422(client, payload):
    assert client.post(INCIDENTS_URL, json=payload).status_code == 422


def test_estado_invalido_en_cli_termina_con_codigo_1(cli_runner, cli_database_url):
    result = cli_runner.invoke(
        cli_app, ["create", "--title", "Pasarela", "--raw-text", PAYMENTS_502, "--status", "CLOSED"]
    )
    assert result.exit_code == 1
