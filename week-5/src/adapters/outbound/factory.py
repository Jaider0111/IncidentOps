"""Selección del adaptador de persistencia a partir de `DATABASE_URL` (ADR-001, ADR-004).

Formatos soportados (cualquier otro motor requiere un ADR previo, ver Constitución §IV):
- Variable ausente o `sqlite:///:memory:` (por defecto): SQLite en memoria, se pierde al terminar.
- `sqlite:///ruta/relativa.db` o `sqlite:////ruta/absoluta.db`: SQLite en archivo.
- `postgresql://usuario:clave@host:5432/base` (o `postgres://…`): PostgreSQL con psycopg, sin ORM.
"""

import os
from typing import TYPE_CHECKING, Optional

from src.application.ports import IncidentRepositoryPort

if TYPE_CHECKING:
    from src.application.services import IncidentService
from src.adapters.outbound.observability import configure_mlflow_tracing
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository

DEFAULT_DATABASE_URL = "sqlite:///:memory:"
_SQLITE_PREFIX = "sqlite:///"
_POSTGRES_PREFIXES = ("postgresql://", "postgres://")


def create_repository(database_url: Optional[str] = None) -> IncidentRepositoryPort:
    """Crea el repositorio indicado por `database_url` o por la variable `DATABASE_URL`."""
    url = database_url or os.environ.get("DATABASE_URL") or DEFAULT_DATABASE_URL
    if url.startswith(_POSTGRES_PREFIXES):
        # Import perezoso: el driver solo se carga cuando de verdad se usa PostgreSQL.
        from src.adapters.outbound.postgres_repository import PostgresIncidentRepository

        return PostgresIncidentRepository(url)
    if url.startswith(_SQLITE_PREFIX):
        db_path = url[len(_SQLITE_PREFIX):]
        if not db_path:
            raise ValueError("DATABASE_URL de SQLite sin ruta: usa sqlite:///:memory: o sqlite:///archivo.db")
        return SQLiteIncidentRepository(db_path)
    raise ValueError(
        f"DATABASE_URL no soportada: '{url}'. Usa sqlite:///… o postgresql://… (ADR-004)."
    )


# Alias histórico (Hito 002): los adaptadores primarios lo siguen usando.
create_incident_repository = create_repository


def _gemini_llm() -> object:
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        google_api_key=os.environ["GEMINI_API_KEY"],
        temperature=0,
        timeout=20,
        max_retries=1,
    )


def create_incident_service(database_url: Optional[str] = None) -> "IncidentService":
    """Compone `IncidentService` (Semana 3, ADR-005).

    - Siempre: repositorio según `DATABASE_URL`.
    - PostgreSQL + `GEMINI_API_KEY`: índice pgvector + `LangGraphDuplicateDetector`.
    - `GEMINI_API_KEY`: `LangGraphTriageAgent`; sin clave, `RuleBasedTriageClassifier` (heuristic_fallback).
    """
    from src.application.services import IncidentService
    from src.adapters.outbound.langgraph_triage_agent import LangGraphTriageAgent, RuleBasedTriageClassifier

    configure_mlflow_tracing()  # Semana 5: no-op salvo MLFLOW_TRACING_ENABLED=true
    url = database_url or os.environ.get("DATABASE_URL") or DEFAULT_DATABASE_URL
    repository = create_repository(url)
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return IncidentService(repository, triage_classifier=RuleBasedTriageClassifier())

    llm = _gemini_llm()
    semantic_store = None
    duplicate_detector = None
    if url.startswith(_POSTGRES_PREFIXES):
        from src.adapters.outbound.langgraph_duplicate_detector import (
            HeuristicDuplicateDetector,
            LangGraphDuplicateDetector,
        )
        from src.adapters.outbound.pgvector_semantic_store import PgVectorIncidentSemanticStore, gemini_embedder

        semantic_store = PgVectorIncidentSemanticStore(
            url, gemini_embedder(os.environ.get("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001"))
        )
        duplicate_detector = LangGraphDuplicateDetector(
            semantic_store, llm, HeuristicDuplicateDetector(repository)
        )
    return IncidentService(
        repository,
        semantic_store=semantic_store,
        duplicate_detector=duplicate_detector,
        triage_classifier=LangGraphTriageAgent(llm, semantic_store),
    )
