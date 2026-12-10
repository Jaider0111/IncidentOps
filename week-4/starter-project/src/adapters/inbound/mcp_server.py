"""Adaptador primario MCP de IncidentOps (transporte stdio).

Ejecutar: `uv run python -m src.adapters.inbound.mcp_server`
Todo log va a `sys.stderr`: stdout está reservado para los mensajes JSON-RPC del protocolo.
"""

from dataclasses import asdict
from datetime import datetime
import logging
import sys
from typing import Any, Optional

from mcp.server import MCPServer

from src.adapters.outbound.factory import create_incident_service
from src.application.services import IncidentService, ValidationError

logging.basicConfig(stream=sys.stderr, level=logging.INFO)

mcp = MCPServer("incidentops")
_service: Optional[IncidentService] = None


def set_service(service: Optional[IncidentService]) -> None:
    """Inyecta un servicio (pruebas); `None` vuelve a la composición de `factory.py`."""
    global _service
    _service = service


def _get_service() -> IncidentService:
    global _service
    if _service is None:
        _service = create_incident_service()
    return _service


def _clean(data: Any) -> Any:
    if isinstance(data, dict):
        return {k: _clean(v) for k, v in data.items()}
    if isinstance(data, (list, tuple)):
        return [_clean(v) for v in data]
    if isinstance(data, datetime):
        return data.isoformat()
    return data


@mcp.tool()
def triage_incident(incident_id: str, raw_text: str) -> dict:
    """Clasifica y enruta un reporte de incidente SIN persistirlo.

    Usa el mismo `IncidentService` que REST y CLI. Con `GEMINI_API_KEY` el agente LangGraph
    consulta primero la memoria semántica (pgvector, hasta 3 incidentes históricos similares,
    abiertos o resueltos) y razona la clasificación; si falta la clave, el modelo falla o
    responde fuera de los literales válidos, cae al motor de reglas determinista.

    Args:
        incident_id: identificador del incidente (no vacío), p. ej. "INC-3105".
        raw_text: reporte en texto libre (no vacío).

    Returns:
        dict con incident_id, severity (P0–P3), component, rationale, recommended_team,
        duplicate_group_key, consistency_ratio, strategy ("langgraph_agent" o
        "heuristic_fallback") y similar_incident_ids (máx. 3 IDs de referencia).

    Errores: devuelve {"error": "..."} si incident_id o raw_text están vacíos.
    """
    try:
        return _clean(asdict(_get_service().triage_incident(incident_id, raw_text)))
    except ValidationError as exc:
        return {"error": str(exc)}


@mcp.tool()
def create_incident(title: str, raw_text: str, incident_id: Optional[str] = None) -> dict:
    """Registra un incidente: lo clasifica, detecta duplicados abiertos y lo indexa semánticamente.

    Args:
        title: título corto (no vacío).
        raw_text: reporte en texto libre (no vacío).
        incident_id: opcional; si se omite se genera INC-<HEX8>.

    Returns:
        dict con los campos del incidente, is_duplicate/duplicate_of (agente de duplicados
        Retrieve + Verify o clave heurística), triage_strategy ("langgraph_agent" o
        "heuristic_fallback") y similar_incident_ids usados como contexto por el agente.

    Errores: {"error": "..."} ante campos vacíos o estado inválido. Un fallo del servicio de IA
    nunca impide el registro: se usa el respaldo determinista.
    """
    try:
        return _clean(asdict(_get_service().create_incident(title=title, raw_text=raw_text, incident_id=incident_id)))
    except ValidationError as exc:
        return {"error": str(exc)}


@mcp.tool()
def search_similar_incidents(query: str, limit: int = 5, only_open: bool = False) -> dict:
    """Busca incidentes parecidos por similitud coseno sobre embeddings (pgvector).

    Args:
        query: texto a comparar (no vacío).
        limit: máximo de resultados (> 0).
        only_open: si True, excluye incidentes RESOLVED.

    Returns:
        {"results": [{incident_id, title, component, status, similarity_score, snippet}, ...]}

    Errores: {"error": "..."} ante query vacía, limit <= 0, o si el índice semántico no está
    configurado (requiere DATABASE_URL PostgreSQL y GEMINI_API_KEY).
    """
    try:
        matches = _get_service().search_similar_incidents(query, limit=limit, only_open=only_open)
    except (ValidationError, RuntimeError) as exc:
        return {"error": str(exc)}
    return {"results": [asdict(m) for m in matches]}


@mcp.tool()
def check_health() -> dict:
    """Comprueba el almacenamiento. Returns: {"status": "ok"|"error", "database": ...}."""
    return asdict(_get_service().check_health())


if __name__ == "__main__":
    mcp.run()
