"""Pruebas de aceptación BDD de `specs/002-active-incidents-summary/spec.md` (Hito 002)."""

import json

from src.adapters.inbound.cli import app as cli_app
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository
from src.application.ports import IncidentRepositoryPort
from tests.conftest import REFERENCE_TIME

SUMMARY_URL = "/api/v1/incidents/summary"
REFERENCE = REFERENCE_TIME.isoformat()


def _ids(body) -> list[str]:
    return [item["incident_id"] for item in body["incidents"]]


def test_bdd_escenario_1_resumen_global_excluye_resueltos(seeded_api_client):
    # Given incidentes abiertos, en curso y uno resuelto en varios componentes
    # When Operaciones consulta el resumen sin filtro
    response = seeded_api_client.get(SUMMARY_URL, params={"reference_time": REFERENCE})
    # Then ve solo los activos, cuántos incumplieron su SLA y el detalle de cada uno
    assert response.status_code == 200
    body = response.json()
    assert body["total_active"] == 4
    assert body["breached_count"] == 1
    assert _ids(body) == ["INC-2001", "INC-2002", "INC-2005", "INC-2003"]
    assert "INC-2004" not in _ids(body)
    first = body["incidents"][0]
    assert first == {
        "incident_id": "INC-2001",
        "title": "Incidente INC-2001 en payments-gateway",
        "component": "payments-gateway",
        "severity": "P0",
        "status": "OPEN",
        "elapsed_minutes": 225,
        "is_breached": True,
        "requires_escalation": True,
    }
    p2 = body["incidents"][1]
    assert (p2["elapsed_minutes"], p2["is_breached"], p2["requires_escalation"]) == (170, False, False)


def test_bdd_escenario_2_resumen_filtrado_por_componente(seeded_api_client):
    # Given incidentes activos en payments-gateway y en otros componentes
    # When se consulta el resumen filtrando por payments-gateway
    response = seeded_api_client.get(
        SUMMARY_URL, params={"component": "payments-gateway", "reference_time": REFERENCE}
    )
    # Then solo aparecen los activos de ese componente
    assert response.status_code == 200
    body = response.json()
    assert body["total_active"] == 2
    assert body["breached_count"] == 1
    assert _ids(body) == ["INC-2001", "INC-2005"]
    assert {item["component"] for item in body["incidents"]} == {"payments-gateway"}


def test_bdd_escenario_3_sin_incidentes_activos_devuelve_resumen_vacio(
    seeded_api_client, empty_api_client
):
    # Given un componente sin incidentes activos y una base sin incidentes
    empty = {"total_active": 0, "breached_count": 0, "incidents": []}
    # When se consulta el resumen
    filtered = seeded_api_client.get(
        SUMMARY_URL, params={"component": "frontend-ui", "reference_time": REFERENCE}
    )
    no_data = empty_api_client.get(SUMMARY_URL)
    # Then la respuesta es exitosa y vacía, no un error
    assert filtered.status_code == 200 and filtered.json() == empty
    assert no_data.status_code == 200 and no_data.json() == empty


def test_bdd_escenario_4_paridad_cli_summary(cli_runner, seeded_database_url, seeded_api_client):
    # Given los mismos incidentes registrados
    # When soporte consulta el resumen desde la terminal
    result = cli_runner.invoke(cli_app, ["summary", "--reference-time", REFERENCE])
    # Then obtiene JSON válido idéntico al de la API
    assert result.exit_code == 0
    body = json.loads(result.stdout)
    assert body["total_active"] == 4
    assert body["breached_count"] == 1
    http_body = seeded_api_client.get(SUMMARY_URL, params={"reference_time": REFERENCE}).json()
    assert body == http_body
    # And el filtro por componente también funciona en la CLI
    filtered = cli_runner.invoke(
        cli_app,
        ["summary", "--component", "payments-gateway", "--reference-time", REFERENCE],
    )
    assert filtered.exit_code == 0
    assert json.loads(filtered.stdout)["total_active"] == 2


def test_bdd_escenario_4b_cli_rechaza_reference_time_invalido(cli_runner, seeded_database_url):
    result = cli_runner.invoke(cli_app, ["summary", "--reference-time", "ayer"])
    assert result.exit_code == 1


def test_bdd_api_rechaza_componente_vacio_con_422(seeded_api_client):
    response = seeded_api_client.get(SUMMARY_URL, params={"component": "   "})
    assert response.status_code == 422


def test_sqlite_repository_cumple_incident_repository_port(seeded_repository):
    # El adaptador secundario cumple el puerto que define la aplicación.
    assert isinstance(seeded_repository, IncidentRepositoryPort)
    assert isinstance(SQLiteIncidentRepository(), IncidentRepositoryPort)
    assert seeded_repository.check_health() is True
    assert seeded_repository.get_incident("INC-2004").status == "RESOLVED"
    assert seeded_repository.get_incident("NO-EXISTE") is None


def test_sqlite_repository_find_open_duplicates_ignora_resueltos(empty_repository):
    from dataclasses import replace

    from tests.conftest import SEED_INCIDENTS

    key = "payments-gateway:http-502-outage"
    for incident in SEED_INCIDENTS:
        tagged = replace(incident, duplicate_group_key=key) if incident.component == "payments-gateway" else incident
        empty_repository.save_incident(tagged)
    assert [i.incident_id for i in empty_repository.find_open_duplicates(key)] == ["INC-2001", "INC-2005"]


def test_bdd_borde_reference_time_con_zona_horaria_se_rechaza(seeded_api_client):
    # Given incidentes registrados con fechas locales sin zona horaria
    # When se consulta con un instante que incluye zona horaria
    response = seeded_api_client.get(SUMMARY_URL, params={"reference_time": "2026-11-05T12:00:00+00:00"})
    # Then se rechaza como entidad no procesable
    assert response.status_code == 422


def test_bdd_borde_reference_time_anterior_a_la_creacion_se_rechaza(seeded_api_client):
    # Given un incidente activo creado el 2026-11-05 a las 11:45
    # When se consulta con un instante anterior a su creación
    response = seeded_api_client.get(SUMMARY_URL, params={"reference_time": "2026-11-05T09:00:00"})
    # Then se rechaza como entidad no procesable
    assert response.status_code == 422


def test_bdd_borde_cli_componente_vacio_termina_con_codigo_1(cli_runner, seeded_database_url):
    result = cli_runner.invoke(cli_app, ["summary", "--component", "   "])
    assert result.exit_code == 1


def test_rendimiento_consulta_filtrada_sobre_10000_incidentes():
    # SC-003: < 50 ms de promedio por consulta filtrada sobre 10.000 incidentes.
    import time

    repository = SQLiteIncidentRepository()
    repository.seed_synthetic_incidents(total_records=10000)
    iterations = 10
    start = time.perf_counter()
    for _ in range(iterations):
        assert repository.list_active_incidents("payments-gateway")
    average_ms = (time.perf_counter() - start) * 1000 / iterations
    assert average_ms < 50
