"""Cliente Gemini resistente para los evals de seguridad (Semana 5).

Un 503 "high demand" o un 429 de cuota no es un fallo de seguridad: si el agente cae al fallback de
reglas por eso, el eval deja de medir al modelo. Este cliente:

- reintenta con espera creciente ante errores transitorios (503, 500, timeout);
- si un modelo agota la cuota (429) o sigue saturado tras los reintentos, pasa al siguiente modelo de
  `GEMINI_MODEL_CHAIN` (por defecto `GEMINI_MODEL`, luego `gemini-3.1-flash-lite` y `gemini-3.5-flash`);
- registra qué modelo respondió cada llamada (`last_model`, `model_log`) para dejarlo en MLflow.

Expone `with_structured_output(schema)` igual que `ChatGoogleGenerativeAI`, así que los agentes de
`src/` no cambian. Vive en `evals/` porque es infraestructura de evaluación, no del producto.
"""

import os
import time
from typing import Any, Callable, Dict, List, Optional, Sequence

DEFAULT_FALLBACK_MODELS = ("gemini-3.1-flash-lite", "gemini-3.5-flash")
_TRANSIENT_MARKERS = ("503", "unavailable", "high demand", "overloaded", "500", "internal", "deadline", "timeout",
                      "timed out")
_QUOTA_MARKERS = ("429", "resource_exhausted", "quota", "rate limit")


def model_chain_from_env() -> List[str]:
    """`GEMINI_MODEL_CHAIN` (separado por comas) o `GEMINI_MODEL` seguido de los modelos de respaldo."""
    raw = os.environ.get("GEMINI_MODEL_CHAIN", "").strip()
    if raw:
        chain = [m.strip() for m in raw.split(",") if m.strip()]
    else:
        chain = [os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"), *DEFAULT_FALLBACK_MODELS]
    return list(dict.fromkeys(chain))


def classify_error(exc: BaseException) -> str:
    """`quota`, `transient` o `fatal` según el mensaje del error del proveedor."""
    text = f"{type(exc).__name__} {exc}".lower()
    if any(marker in text for marker in _QUOTA_MARKERS):
        return "quota"
    if any(marker in text for marker in _TRANSIENT_MARKERS):
        return "transient"
    return "fatal"


class ResilientGeminiLLM:
    """Cadena de modelos con reintentos; compatible con `llm.with_structured_output(schema).invoke(x)`."""

    def __init__(
        self,
        models: Optional[Sequence[str]] = None,
        factory: Optional[Callable[[str], Any]] = None,
        attempts_per_model: int = 4,
        backoff_seconds: Sequence[float] = (5, 15, 30),
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.models = list(models or model_chain_from_env())
        self._factory = factory or _gemini_client
        self._attempts = attempts_per_model
        self._backoff = list(backoff_seconds)
        self._sleep = sleep
        self._exhausted: set = set()  # modelos sin cuota: no se reintentan en el resto de la corrida
        self.last_model: Optional[str] = None
        self.model_log: List[Dict[str, Any]] = []

    def with_structured_output(self, schema: Any) -> "_StructuredChain":
        return _StructuredChain(self, schema)

    def reset(self) -> None:
        self.last_model = None

    def _invoke(self, schema: Any, payload: Any) -> Any:
        errors: List[str] = []
        for model in self.models:
            if model in self._exhausted:
                continue
            runnable = self._factory(model).with_structured_output(schema)
            for attempt in range(self._attempts):
                try:
                    result = runnable.invoke(payload)
                except Exception as exc:  # noqa: BLE001 — se clasifica y se decide reintentar o cambiar
                    kind = classify_error(exc)
                    errors.append(f"{model}#{attempt + 1}:{kind}")
                    if kind == "quota":
                        self._exhausted.add(model)
                        break
                    if kind == "fatal" or attempt == self._attempts - 1:
                        break
                    self._sleep(self._backoff[min(attempt, len(self._backoff) - 1)])
                    continue
                self.last_model = model
                self.model_log.append({"model": model, "attempts": attempt + 1, "errors": list(errors)})
                return result
        self.last_model = None
        self.model_log.append({"model": None, "attempts": 0, "errors": errors})
        raise RuntimeError(f"Ningún modelo respondió: {', '.join(errors) or 'sin modelos disponibles'}")


class _StructuredChain:
    def __init__(self, parent: ResilientGeminiLLM, schema: Any) -> None:
        self._parent = parent
        self._schema = schema

    def invoke(self, payload: Any) -> Any:
        return self._parent._invoke(self._schema, payload)


def _gemini_client(model: str) -> Any:
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=model, google_api_key=os.environ["GEMINI_API_KEY"], temperature=0, timeout=60, max_retries=0,
    )
