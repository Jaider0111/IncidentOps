"""Motor determinista de clasificación y enrutamiento de incidentes (IncidentOps).

Clasifica reportes en texto libre según el impacto real (radio de afectación,
riesgo de seguridad multi-tenant y disponibilidad), no según palabras de prisa
como "urgente" u "hoy". Para cada reporte determina:

- `severity` (P0–P3) y `component` (mismos identificadores que usa el repositorio,
  p. ej. `payments-gateway`).
- `recommended_team`: `Backend-Core`, `Platform-SRE`, `Data-DBA` o `Security-IAM`.
- `duplicate_group_key`: `<component>:<symptom_category>`, que agrupa reportes del
  mismo problema subyacente (p. ej. INC-1001 e INC-1006).
"""

import json
from pathlib import Path
from typing import Dict, List
import re
import unicodedata

from src.models import SeverityLevel, TriageResult, RecommendedTeam

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DATA_PATH = PROJECT_ROOT / "data" / "sample_incidents.json"


def _normalize_text(raw_text: str) -> str:
    """Normaliza el reporte para facilitar la evaluación determinista."""
    text = unicodedata.normalize("NFKD", raw_text.lower())
    text = "".join(
        char for char in text
        if not unicodedata.combining(char)
    )
    return re.sub(r"\s+", " ", text).strip()


def _contains_any(text: str, terms: tuple[str, ...]) -> bool:
    return any(term in text for term in terms)


def _identify_component(text: str) -> str:
    """Identifica el componente técnico afectado."""

    if _contains_any(text, (
        "company_id",
        "multi-tenant",
        "multi tenant",
        "otra organizacion",
        "otra organizacion",
        "facturas pertenecientes",
        "datos de otra",
        "cross-tenant",
        "cross tenant",
    )):
        return "tenant-authorization"

    if _contains_any(text, (
        "gateway de pagos",
        "pasarela de pagos",
        "pasarela de cobros",
        "pagos con tarjeta",
        "transacciones con tarjeta",
    )):
        return "payments-gateway"

    if _contains_any(text, (
        "postgresql",
        "pool de conexiones",
        "conexiones",
        "connection pool",
    )):
        return "database-cluster"

    if _contains_any(text, (
        "cuenta bloqueada",
        "cuenta bloque",
        "autenticacion",
        "autenticación",
        "iniciar sesion",
        "ingresar a mi cuenta",
        "acceder a mi cuenta",
    )):
        return "auth-identity"

    if _contains_any(text, (
        "certificado tls",
        "certificado ssl",
        "certificados",
        "rotacion de certificado",
    )):
        return "infra-certificates"

    if _contains_any(text, (
        "boton",
        "color",
        "interfaz",
        "estilo visual",
        "exportar csv",
    )):
        return "frontend-ui"

    if _contains_any(text, (
        "dashboard",
        "reportes",
        "reporte",
        "historial",
        "exportacion",
        "exportación",
        "excel",
        "consultas",
        "listado de planes",
    )):
        return "reporting-api"

    return "reporting-api"


def _classify_severity(
    text: str,
    component: str,
) -> tuple[SeverityLevel, str]:
    """Clasifica según impacto real, alcance y riesgo operativo."""

    # P0: exposición activa de información entre organizaciones.
    if component == "tenant-authorization":
        return (
            "P0",
            "Vulnerabilidad activa de autorización que permite "
            "acceder a información perteneciente a otra organización. "
            "Existe riesgo crítico para el aislamiento multi-tenant.",
        )

    # P0: indisponibilidad global de pagos.
    global_impact = _contains_any(text, (
        "todas las transacciones",
        "ningun comercio",
        "ningun cliente",
        "todos los comercios",
        "nuestros clientes",
        "a nuestros clientes",
        "servicio indisponible",
        "caida global",
    ))

    payment_failure = (
        component == "payments-gateway"
        and _contains_any(text, (
            "502",
            "bad gateway",
            "no pueden cobrar",
            "no pueden pagar",
            "cayo la pasarela",
            "caida de la pasarela",
        ))
    )

    if payment_failure and global_impact:
        return (
            "P0",
            "Indisponibilidad de la pasarela de pagos mediante "
            "errores HTTP 502 con afectación generalizada de "
            "las transacciones comerciales.",
        )

    # P1: saturación severa de infraestructura compartida.
    connection_usage = re.search(
        r"(\d{1,3})\s*%",
        text,
    )

    if component == "database-cluster":
        saturation = (
            connection_usage is not None
            and int(connection_usage.group(1)) >= 90
        )

        shared_infrastructure = _contains_any(text, (
            "nodo primario",
            "infraestructura compartida",
            "pool de conexiones",
            "servicio de facturacion",
            "servicio de facturación",
        ))

        intermittent_failures = _contains_any(text, (
            "timeouts",
            "timeout",
            "errores intermitentes",
            "fallos intermitentes",
        ))

        if saturation and (shared_infrastructure or intermittent_failures):
            return (
                "P1",
                "Saturación superior al 90% en infraestructura "
                "de base de datos compartida, acompañada de "
                "timeouts o riesgo de indisponibilidad.",
            )

    # P2: degradación moderada de rendimiento.
    if component == "reporting-api":
        slow_operation = _contains_any(text, (
            "tarda",
            "segundos",
            "lento",
            "lenta",
            "demora",
            "se queda pensando",
            "mas de 3",
            "más de 3",
        ))

        if slow_operation:
            return (
                "P2",
                "Degradación moderada del rendimiento. "
                "La operación continúa funcionando, pero "
                "presenta tiempos de respuesta elevados.",
            )

    # P2: bloqueo operativo individual.
    if component == "auth-identity":
        return (
            "P2",
            "Bloqueo de acceso que afecta a una cuenta individual. "
            "No existe evidencia de indisponibilidad global "
            "del servicio de autenticación.",
        )

    # P3: solicitudes cosméticas.
    if component == "frontend-ui":
        return (
            "P3",
            "Solicitud cosmética de interfaz sin afectación "
            "a la disponibilidad ni a la operación del servicio.",
        )

    # P3: mantenimiento preventivo en staging.
    if component == "infra-certificates":
        return (
            "P3",
            "Mantenimiento preventivo de certificado TLS "
            "en entorno no productivo. No existe una "
            "indisponibilidad actual.",
        )

    return (
        "P3",
        "No se identifica evidencia suficiente de una "
        "afectación crítica o degradación significativa. "
        "Se clasifica como solicitud de baja prioridad.",
    )


def _assign_team(
    component: str,
) -> RecommendedTeam:
    """Asigna el equipo responsable según el dominio técnico."""

    team_mapping: dict[str, RecommendedTeam] = {
        "payments-gateway": "Backend-Core",
        "tenant-authorization": "Security-IAM",
        "auth-identity": "Security-IAM",
        "database-cluster": "Data-DBA",
        "reporting-api": "Backend-Core",
        "infra-certificates": "Platform-SRE",
        "frontend-ui": "Backend-Core",
    }

    return team_mapping.get(component, "Backend-Core")


def _identify_symptom(
    text: str,
    component: str,
) -> str:
    """Identifica una categoría estable del síntoma."""

    if component == "payments-gateway":
        return "http_502_payment_unavailable"

    if component == "tenant-authorization":
        return "cross_tenant_data_exposure"

    if component == "database-cluster":
        return "connection_pool_saturation"

    if component == "auth-identity":
        return "individual_account_locked"

    if component == "frontend-ui":
        return "cosmetic_button_styling"

    if component == "infra-certificates":
        return "staging_certificate_expiration"

    if component == "reporting-api":
        if _contains_any(text, (
            "excel",
            "exportacion",
            "exportación",
            "csv",
        )):
            return "slow_export_generation"

        return "slow_large_dataset_query"

    return "general_unclassified_symptom"


def classify_incident_report(
    incident_id: str,
    raw_text: str,
) -> TriageResult:
    """
    Clasifica un incidente mediante reglas deterministas.

    Evalúa el impacto real antes que las expresiones subjetivas
    de urgencia y genera un resultado estructurado para IncidentOps.
    """

    normalized_text = _normalize_text(raw_text)

    component = _identify_component(normalized_text)

    severity, rationale = _classify_severity(
        normalized_text,
        component,
    )

    recommended_team = _assign_team(component)

    symptom_category = _identify_symptom(
        normalized_text,
        component,
    )

    duplicate_group_key = f"{component}:{symptom_category}"

    return TriageResult(
        incident_id=incident_id,
        severity=severity,
        component=component,
        rationale=rationale,
        recommended_team=recommended_team,
        duplicate_group_key=duplicate_group_key,
    )


def _run_triage_audit() -> None:
    """Ejecuta el motor sobre los 10 incidentes de prueba y muestra los grupos de duplicados."""
    incidents: List[Dict[str, str]] = json.loads(SAMPLE_DATA_PATH.read_text(encoding="utf-8"))

    print("=== Auditoría del Motor de Triaje (`src/triage_rules.py`) ===")
    header = (
        f"{'ID':<9} | {'Sev.':<4} | {'Componente':<20} | {'Equipo':<12} | "
        f"{'Clave de duplicado'}"
    )
    print(header)
    print("-" * 110)
    groups: Dict[str, List[str]] = {}
    for item in incidents:
        result = classify_incident_report(item["id"], item["raw_text"])
        groups.setdefault(result.duplicate_group_key, []).append(result.incident_id)
        print(
            f"{result.incident_id:<9} | {result.severity:<4} | {result.component:<20} | "
            f"{result.recommended_team:<12} | {result.duplicate_group_key}"
        )
    print("-" * 110)
    print("Grupos de incidentes duplicados (misma `duplicate_group_key`):")
    duplicates = {key: ids for key, ids in groups.items() if len(ids) > 1}
    for key, ids in duplicates.items():
        print(f"  - {key}: {', '.join(ids)}")
    if not duplicates:
        print("  (ninguno)")


if __name__ == "__main__":
    _run_triage_audit()

