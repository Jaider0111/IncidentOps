"""Pruebas de aceptación BDD de `specs/001-triage-endpoint-manual.md` (Hito 001)."""

import json

import pytest

from src.adapters.inbound.cli import app as cli_app

TRIAGE_URL = "/api/v1/incidents/triage"


def test_bdd_escenario_1_caida_http_502_en_pasarela_de_pagos_es_p0(api_client):
    # Given un reporte de caída crítica con HTTP 502 en la pasarela de pagos
    payload = {
        "incident_id": "INC-1001",
        "raw_text": "Caída crítica: la pasarela de pagos devuelve HTTP 502 Bad Gateway "
        "en todas las transacciones con tarjeta.",
    }
    # When se solicita el triaje por HTTP
    response = api_client.post(TRIAGE_URL, json=payload)
    # Then se clasifica como P0 para Backend-Core con su clave de duplicado
    assert response.status_code == 200
    body = response.json()
    assert body["incident_id"] == "INC-1001"
    assert body["severity"] == "P0"
    assert body["component"] == "payments-gateway"
    assert body["recommended_team"] == "Backend-Core"
    assert body["duplicate_group_key"] == "payments-gateway:http-502-outage"
    assert body["rationale"]
    assert body["consistency_ratio"] == 1.0


def test_bdd_escenario_2_cuenta_bloqueada_con_hoy_es_p2_sin_falso_p0(api_client):
    # Given un usuario con su cuenta individual bloqueada que dice necesitar acceso "hoy"
    payload = {
        "incident_id": "INC-1002",
        "raw_text": "He intentado ingresar a mi cuenta tres veces y ahora aparece bloqueada. "
        "Necesito acceder hoy mismo.",
    }
    # When se solicita el triaje por HTTP
    response = api_client.post(TRIAGE_URL, json=payload)
    # Then la urgencia subjetiva no lo eleva a P0: es P2 para Security-IAM
    assert response.status_code == 200
    body = response.json()
    assert body["severity"] == "P2"
    assert body["recommended_team"] == "Security-IAM"


@pytest.mark.parametrize(
    "payload",
    [
        {"incident_id": "INC-1003", "raw_text": "   "},
        {"incident_id": "", "raw_text": "HTTP 502 en pasarela de pagos"},
        {"incident_id": "  ", "raw_text": ""},
    ],
)
def test_bdd_escenario_3_entradas_vacias_se_rechazan_con_422(api_client, payload):
    # Given un reporte con identificador o texto vacío / solo espacios
    # When se solicita el triaje por HTTP
    response = api_client.post(TRIAGE_URL, json=payload)
    # Then se rechaza como entidad no procesable
    assert response.status_code == 422


def test_bdd_escenario_4_paridad_cli_devuelve_el_mismo_triaje_en_json(cli_runner, api_client):
    raw_text = "HTTP 502 Bad Gateway en pasarela de pagos"
    # Given soporte técnico quiere probar un reporte desde la terminal
    # When ejecuta el subcomando triage
    result = cli_runner.invoke(
        cli_app, ["triage", "--incident-id", "INC-1001", "--raw-text", raw_text]
    )
    # Then obtiene JSON válido con código 0, P0 y Backend-Core
    assert result.exit_code == 0
    body = json.loads(result.stdout)
    assert body["severity"] == "P0"
    assert body["recommended_team"] == "Backend-Core"
    # And es idéntico a la respuesta de la API para el mismo reporte (paridad)
    http_body = api_client.post(
        TRIAGE_URL, json={"incident_id": "INC-1001", "raw_text": raw_text}
    ).json()
    assert body == http_body


def test_bdd_escenario_4b_cli_con_entrada_vacia_termina_con_codigo_1(cli_runner):
    # Given un reporte con texto solo de espacios
    # When se ejecuta el subcomando triage
    result = cli_runner.invoke(
        cli_app, ["triage", "--incident-id", "INC-1001", "--raw-text", "   "]
    )
    # Then la CLI informa el error y termina con código 1
    assert result.exit_code == 1
    assert "vacío" in result.output
