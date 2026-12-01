"""Puertos secundarios (driven ports) de IncidentOps.

La capa de aplicación define aquí lo que necesita de la persistencia mediante
`typing.Protocol`; los adaptadores de `src/adapters/outbound/` lo implementan sin
que el núcleo conozca el motor de base de datos (ADR-003).
"""

from typing import List, Optional, Protocol, runtime_checkable

from src.domain.models import Incident


@runtime_checkable
class IncidentRepositoryPort(Protocol):
    """Contrato de persistencia de incidentes que debe cumplir cualquier motor."""

    def save_incident(self, incident: Incident) -> None:
        """Inserta o reemplaza un incidente."""
        ...

    def get_incident(self, incident_id: str) -> Optional[Incident]:
        """Devuelve el incidente con ese identificador o `None` si no existe."""
        ...

    def find_open_duplicates(
        self, duplicate_group_key: str, exclude_incident_id: Optional[str] = None
    ) -> List[Incident]:
        """Devuelve los incidentes abiertos con la misma clave de duplicado.

        Abiertos = `OPEN_STATUSES` (`OPEN`, `IN_PROGRESS`, `ESCALATION_REQUIRED`); nunca `RESOLVED`.
        Excluye `exclude_incident_id` y ordena por `created_at` y luego `incident_id`.
        """
        ...

    def list_active_incidents(self, component_filter: Optional[str] = None) -> List[Incident]:
        """Devuelve los incidentes OPEN e IN_PROGRESS, opcionalmente de un solo componente.

        El orden es determinista: `created_at` ascendente y luego `incident_id`.
        """
        ...

    def check_health(self) -> bool:
        """Indica si el almacenamiento responde a una consulta trivial."""
        ...
