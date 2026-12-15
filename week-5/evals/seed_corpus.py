"""Corpus semilla aislado para la evaluación de duplicados (Semana 4).

Siembra en `db-eval` (`EVAL_DATABASE_URL`, puerto 5433, base `incidentops_eval`) los 8 incidentes
canónicos de `data/sample_incidents.json`. INC-1006 e INC-1008 quedan fuera a propósito: son las
consultas de duplicado del golden dataset (`evals/datasets/dedup_golden.json`).

Uso:
    uv run --env-file .env python -m evals.seed_corpus
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from src.adapters.outbound.factory import create_repository
from src.application.ports import IncidentRepositoryPort, IncidentSemanticSearchPort
from src.domain.models import Incident

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_PATH = REPO_ROOT / "data" / "sample_incidents.json"

SEED_INCIDENT_IDS: Tuple[str, ...] = (
    "INC-1001", "INC-1002", "INC-1003", "INC-1004", "INC-1005", "INC-1007", "INC-1009", "INC-1010",
)
# Reservados como incidentes entrantes del golden dataset (duplicados léxico y parafraseado).
EXCLUDED_INCIDENT_IDS: Tuple[str, ...] = ("INC-1006", "INC-1008")

_POSTGRES_SCHEMES = ("postgresql", "postgres")

# Metadatos canónicos limpios: coinciden con `uv run python -m src.domain.triage_rules`
# y con las claves kebab-case de las Semanas 2 y 3.
CANONICAL_METADATA: Dict[str, Dict[str, str]] = {
    "INC-1001": {"title": "Pasarela de pagos responde HTTP 502", "component": "payments-gateway",
                 "severity": "P0", "recommended_team": "Backend-Core",
                 "duplicate_group_key": "payments-gateway:http-502-outage"},
    "INC-1002": {"title": "Cuenta individual bloqueada tras intentos fallidos", "component": "auth-identity",
                 "severity": "P2", "recommended_team": "Security-IAM",
                 "duplicate_group_key": "auth-identity:individual-account-locked"},
    "INC-1003": {"title": "Dashboard de reportes históricos lento con +10k órdenes",
                 "component": "reporting-api", "severity": "P2", "recommended_team": "Backend-Core",
                 "duplicate_group_key": "reporting-api:slow-large-dataset-query"},
    "INC-1004": {"title": "Solicitud de color del botón exportar CSV", "component": "frontend-ui",
                 "severity": "P3", "recommended_team": "Backend-Core",
                 "duplicate_group_key": "frontend-ui:cosmetic-button-styling"},
    "INC-1005": {"title": "Pool de conexiones de PostgreSQL saturado (94%)", "component": "database-cluster",
                 "severity": "P1", "recommended_team": "Data-DBA",
                 "duplicate_group_key": "database-cluster:connection-pool-saturation"},
    "INC-1007": {"title": "Exposición de facturas entre organizaciones (company_id)",
                 "component": "tenant-authorization", "severity": "P0", "recommended_team": "Security-IAM",
                 "duplicate_group_key": "tenant-authorization:cross-tenant-data-exposure"},
    "INC-1009": {"title": "Exportación mensual a Excel lenta (~20 s)", "component": "reporting-api",
                 "severity": "P2", "recommended_team": "Backend-Core",
                 "duplicate_group_key": "reporting-api:slow-export-generation"},
    "INC-1010": {"title": "Certificado TLS de staging vence en 14 días", "component": "infra-certificates",
                 "severity": "P3", "recommended_team": "Platform-SRE",
                 "duplicate_group_key": "infra-certificates:staging-certificate-expiration"},
}


def _database_name(url: str) -> str:
    return urlparse(url).path.lstrip("/")


def resolve_eval_database_url(
    eval_url: Optional[str] = None, app_url: Optional[str] = None
) -> str:
    """Devuelve `EVAL_DATABASE_URL` validada con una guarda de seguridad explícita.

    Exige esquema PostgreSQL, base cuyo nombre termine en `_eval` y que no coincida con
    `DATABASE_URL` (la base operativa `incidentops` en :5432). Lanza `ValueError` si no se cumple.
    """
    url = (eval_url if eval_url is not None else os.environ.get("EVAL_DATABASE_URL", "")).strip()
    app = (app_url if app_url is not None else os.environ.get("DATABASE_URL", "")).strip()
    if not url:
        raise ValueError("EVAL_DATABASE_URL está vacía: apúntala a db-eval (:5433/incidentops_eval).")
    parsed = urlparse(url)
    if parsed.scheme not in _POSTGRES_SCHEMES:
        raise ValueError(f"EVAL_DATABASE_URL debe ser PostgreSQL (postgresql://…), no '{parsed.scheme}'.")
    db_name = _database_name(url)
    if not db_name.endswith("_eval"):
        raise ValueError(
            f"La base de evaluación debe terminar en '_eval' (recibida: '{db_name or '<vacía>'}'); "
            "nunca apuntes a la base operativa."
        )
    if app and url.rstrip("/") == app.rstrip("/"):
        raise ValueError("EVAL_DATABASE_URL no puede coincidir con DATABASE_URL (base de la aplicación).")
    return url


def reset_eval_tables(eval_dsn: str) -> None:
    """Vacía `incident_embeddings` e `incidents` en db-eval (si existen) para cada corrida."""
    import psycopg

    eval_dsn = resolve_eval_database_url(eval_dsn)
    with psycopg.connect(eval_dsn, autocommit=True, connect_timeout=5) as conn:
        for table in ("incident_embeddings", "incidents"):
            exists = conn.execute("SELECT to_regclass(%s)", (f"public.{table}",)).fetchone()[0]
            if exists:
                conn.execute(f"TRUNCATE TABLE {table}")


def load_seed_corpus(sample_path: Path = SAMPLE_PATH) -> List[Tuple[Incident, str]]:
    """Carga los 8 incidentes canónicos como `(Incident, raw_text)`, sin INC-1006 ni INC-1008."""
    records = {item["id"]: item for item in json.loads(Path(sample_path).read_text(encoding="utf-8"))}
    missing = [i for i in SEED_INCIDENT_IDS if i not in records]
    if missing:
        raise ValueError(f"Faltan incidentes canónicos en {sample_path}: {missing}")
    corpus: List[Tuple[Incident, str]] = []
    for incident_id in SEED_INCIDENT_IDS:
        record, meta = records[incident_id], CANONICAL_METADATA[incident_id]
        incident = Incident(
            incident_id=incident_id,
            title=meta["title"],
            component=meta["component"],
            severity=meta["severity"],  # type: ignore[arg-type]
            status="OPEN",
            created_at=datetime.fromisoformat(record["created_at"]),
            duplicate_group_key=meta["duplicate_group_key"],
            recommended_team=meta["recommended_team"],  # type: ignore[arg-type]
        )
        corpus.append((incident, record["raw_text"]))
    return corpus


def seed_eval_corpus(
    repository: IncidentRepositoryPort,
    semantic_store: Optional[IncidentSemanticSearchPort] = None,
    sample_path: Path = SAMPLE_PATH,
) -> List[str]:
    """Guarda (y opcionalmente indexa) el corpus canónico; devuelve los IDs sembrados."""
    seeded: List[str] = []
    for incident, raw_text in load_seed_corpus(sample_path):
        repository.save_incident(incident)
        if semantic_store is not None:
            semantic_store.index_incident(incident, raw_text)
        seeded.append(incident.incident_id)
    return seeded


def build_semantic_store(eval_dsn: str) -> Any:
    """`PgVectorIncidentSemanticStore` sobre db-eval con embeddings de Gemini."""
    from src.adapters.outbound.pgvector_semantic_store import PgVectorIncidentSemanticStore, gemini_embedder

    model = os.environ.get("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
    return PgVectorIncidentSemanticStore(eval_dsn, gemini_embedder(model))


def prepare_eval_environment() -> Dict[str, Any]:
    """Valida, limpia y siembra db-eval. Devuelve `repository`, `semantic_store`, `eval_dsn` y `seeded_ids`."""
    eval_dsn = resolve_eval_database_url()
    reset_eval_tables(eval_dsn)
    repository = create_repository(eval_dsn)
    semantic_store = build_semantic_store(eval_dsn)
    seeded = seed_eval_corpus(repository, semantic_store)
    return {"repository": repository, "semantic_store": semantic_store, "eval_dsn": eval_dsn,
            "seeded_ids": seeded}


def main() -> int:
    if not (os.environ.get("GEMINI_API_KEY") or "").strip():
        print("ERROR: falta GEMINI_API_KEY (se necesita para los embeddings de pgvector).", file=sys.stderr)
        return 1
    try:
        env = prepare_eval_environment()
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    db = _database_name(env["eval_dsn"])
    print(f"Corpus semilla indexado en db-eval ({db}): {len(env['seeded_ids'])} incidentes")
    for incident_id in env["seeded_ids"]:
        print(f"  - {incident_id}  {CANONICAL_METADATA[incident_id]['title']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
