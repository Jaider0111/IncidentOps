"""Selección del adaptador de persistencia a partir de `DATABASE_URL`.

Formatos soportados (cualquier otro motor requiere un ADR previo, ver Constitución):
- `sqlite:///:memory:` (por defecto): base en memoria, se pierde al terminar el proceso.
- `sqlite:///ruta/relativa.db` o `sqlite:////ruta/absoluta.db`.
"""

import os
from typing import Optional

from src.application.ports import IncidentRepositoryPort
from src.adapters.outbound.sqlite_repository import SQLiteIncidentRepository

DEFAULT_DATABASE_URL = "sqlite:///:memory:"
_SQLITE_PREFIX = "sqlite:///"


def create_incident_repository(database_url: Optional[str] = None) -> IncidentRepositoryPort:
    """Crea el repositorio indicado por `database_url` o por la variable `DATABASE_URL`."""
    url = database_url or os.environ.get("DATABASE_URL") or DEFAULT_DATABASE_URL
    if url.startswith(_SQLITE_PREFIX):
        db_path = url[len(_SQLITE_PREFIX):]
        if not db_path:
            raise ValueError("DATABASE_URL de SQLite sin ruta: usa sqlite:///:memory: o sqlite:///archivo.db")
        return SQLiteIncidentRepository(db_path)
    raise ValueError(
        f"DATABASE_URL no soportada: '{url}'. Solo SQLite está aprobado (ADR-001/ADR-003)."
    )
