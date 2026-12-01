"""Selección del adaptador de persistencia a partir de `DATABASE_URL` (ADR-001, ADR-004).

Formatos soportados (cualquier otro motor requiere un ADR previo, ver Constitución §IV):
- Variable ausente o `sqlite:///:memory:` (por defecto): SQLite en memoria, se pierde al terminar.
- `sqlite:///ruta/relativa.db` o `sqlite:////ruta/absoluta.db`: SQLite en archivo.
- `postgresql://usuario:clave@host:5432/base` (o `postgres://…`): PostgreSQL con psycopg, sin ORM.
"""

import os
from typing import Optional

from src.application.ports import IncidentRepositoryPort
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
