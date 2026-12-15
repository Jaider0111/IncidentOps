"""Trazabilidad opt-in con MLflow 3 (Semana 5, anti-Repudiation).

Vive solo en `src/adapters/outbound/`: Ruff (TID251) prohíbe `mlflow` en dominio, aplicación y
adaptadores primarios. Con `MLFLOW_TRACING_ENABLED` ausente o `false` (por defecto) todo es no-op y
`mlflow` ni siquiera se importa, así que pytest y CI no tocan red ni servidor de tracking.
"""

import logging
import os
import threading
from typing import Any, Mapping, Optional

logger = logging.getLogger(__name__)  # nunca stdout: el transporte MCP stdio lo usa

_TRUE_VALUES = {"1", "true", "yes", "on"}
_lock = threading.Lock()
_configured = False


def is_mlflow_tracing_enabled() -> bool:
    """`True` solo si `MLFLOW_TRACING_ENABLED` vale 1/true/yes/on (por defecto, apagado)."""
    return (os.environ.get("MLFLOW_TRACING_ENABLED") or "false").strip().lower() in _TRUE_VALUES


def configure_mlflow_tracing(
    tracking_uri: Optional[str] = None, experiment_name: Optional[str] = None
) -> bool:
    """Activa `mlflow.langchain.autolog` una sola vez si la trazabilidad está encendida.

    Devuelve `True` si quedó configurada (ahora o antes) y `False` si está apagada o falló.
    Nunca lanza: la observabilidad no puede tumbar un caso de uso.
    """
    global _configured
    if not is_mlflow_tracing_enabled():
        return False
    with _lock:
        if _configured:
            return True
        try:
            import mlflow

            uri = tracking_uri or os.environ.get("MLFLOW_TRACKING_URI")
            if uri:
                mlflow.set_tracking_uri(uri)
            experiment = experiment_name or os.environ.get("MLFLOW_EXPERIMENT_NAME")
            if experiment:
                mlflow.set_experiment(experiment)
            mlflow.langchain.autolog(log_traces=True, silent=True)
            _configured = True
        except Exception as exc:  # pragma: no cover - depende del entorno de MLflow
            logger.warning("No se pudo activar la trazabilidad MLflow: %s", exc)
            return False
    return True


def _serializable(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, (list, tuple, set)):
        return [_serializable(v) for v in value]
    if isinstance(value, Mapping):
        return {str(k): _serializable(v) for k, v in value.items()}
    return str(value)


def record_trace_attributes(attributes: Mapping[str, Any]) -> None:
    """Adjunta atributos serializables al span activo, si hay trazabilidad y span; si no, no hace nada."""
    if not is_mlflow_tracing_enabled():
        return
    try:
        import mlflow

        span = mlflow.get_current_active_span()
        if span is None:
            return
        span.set_attributes({str(k): _serializable(v) for k, v in attributes.items()})
    except Exception as exc:  # pragma: no cover - la traza nunca rompe el agente
        logger.debug("record_trace_attributes ignorado: %s", exc)
