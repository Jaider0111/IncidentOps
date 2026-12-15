"""Evaluación comparativa de detectores de duplicados con MLflow 3 (Semana 4).

Corre el golden dataset contra dos detectores y registra cada corrida en el experimento
`incidentops-dedup-evals` del servidor MLflow (`MLFLOW_TRACKING_URI`, por defecto :5000):

a) `dedup_heuristic_baseline`: `HeuristicDuplicateDetector` (misma `duplicate_group_key`).
b) `dedup_langgraph_agent`: `LangGraphDuplicateDetector` (pgvector en db-eval + Gemini).

Uso:
    uv run --env-file .env python -m evals.run_dedup_eval [--skip-judge]
"""

import argparse
import json
import os
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

# Antes de importar mlflow: sin telemetría y con pocos hilos para no agotar la cuota gratuita de Gemini.
os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_WORKERS", "2")
os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_SCORER_WORKERS", "2")

import mlflow  # noqa: E402

from evals.scorers.dedup_scorers import (  # noqa: E402
    AGENT_STRATEGY,
    FALLBACK_STRATEGY,
    SHORT_CIRCUIT_STRATEGY,
    build_dedup_rationale_judge,
    duplicate_decision_exact,
    short_circuit_strategy,
)
from src.domain.models import Incident, SimilarIncidentMatch  # noqa: E402

DATASET_PATH = Path(__file__).resolve().parent / "datasets" / "dedup_golden.json"
EXPERIMENT_NAME = "incidentops-dedup-evals"
DEFAULT_TRACKING_URI = "http://localhost:5000"
BASELINE_RUN = "dedup_heuristic_baseline"
AGENT_RUN = "dedup_langgraph_agent"
BASELINE_STRATEGY = "heuristic_baseline"
# Instante fijo para los incidentes entrantes: la evaluación no depende del reloj.
INCOMING_CREATED_AT = datetime(2026, 11, 6, 9, 0)


def load_dedup_dataset(path: Path = DATASET_PATH) -> List[Dict[str, Any]]:
    """Devuelve `[{"inputs": ..., "expectations": ...}, ...]` listo para `mlflow.genai.evaluate`."""
    cases = json.loads(Path(path).read_text(encoding="utf-8"))
    return [{"inputs": case["inputs"], "expectations": case["expectations"]} for case in cases]


class RecordingSemanticSearch:
    """Envuelve el índice semántico y anota (por hilo) cuántos candidatos devolvió la última búsqueda.

    Permite saber, sin tocar `src/`, si el grafo terminó en `retrieve_candidates` (cortocircuito
    sin LLM) o pasó por `verify_duplicates` (llamado `verify_candidates` hasta la Semana 4).
    """

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self._local = threading.local()

    def reset(self) -> None:
        self._local.candidates = None

    @property
    def last_candidates(self) -> Optional[List[SimilarIncidentMatch]]:
        return getattr(self._local, "candidates", None)

    def index_incident(self, incident: Incident, raw_text: str) -> None:
        self._inner.index_incident(incident, raw_text)

    def search_similar(self, query: str, limit: int = 5, only_open: bool = True,
                       exclude_incident_id: Optional[str] = None, min_similarity: float = 0.0
                       ) -> List[SimilarIncidentMatch]:
        self._local.candidates = None
        result = self._inner.search_similar(query, limit=limit, only_open=only_open,
                                            exclude_incident_id=exclude_incident_id,
                                            min_similarity=min_similarity)
        self._local.candidates = list(result)
        return result


def _component_from_key(duplicate_group_key: str) -> str:
    return (duplicate_group_key or "unknown").split(":", 1)[0] or "unknown"


def build_incoming_incident(incident_id: str, title: str, duplicate_group_key: str) -> Incident:
    """Incidente entrante (no se persiste: se compara contra el corpus sembrado)."""
    return Incident(
        incident_id=incident_id, title=title, component=_component_from_key(duplicate_group_key),
        severity="P3", status="OPEN", created_at=INCOMING_CREATED_AT,
        duplicate_group_key=duplicate_group_key,
    )


def normalize_strategy(raw_strategy: str, mode: str, candidates: Optional[list]) -> str:
    """Traduce la `strategy` de `src/` al vocabulario de la evaluación.

    - baseline → `heuristic_baseline`.
    - agente que devolvió `heuristic` → `heuristic_fallback` (falló LLM/pgvector y degradó).
    - agente sin candidatos ≥ 0.50 → `semantic_short_circuit` (no llamó al LLM).
    - agente con candidatos → `langgraph_semantic_agent`.
    """
    if mode == "baseline":
        return BASELINE_STRATEGY
    if raw_strategy == "heuristic":
        return FALLBACK_STRATEGY
    if not candidates:
        return SHORT_CIRCUIT_STRATEGY
    return AGENT_STRATEGY


def build_predict_fn(detector: Any, mode: str, recorder: Optional[RecordingSemanticSearch] = None
                     ) -> Callable[..., Dict[str, Any]]:
    """Crea `predict_fn`; MLflow 3 la llama como `predict_fn(**inputs)`."""

    def predict_fn(incident_id: str, title: str, raw_text: str, duplicate_group_key: str) -> Dict[str, Any]:
        if recorder is not None:
            recorder.reset()
        incident = build_incoming_incident(incident_id, title, duplicate_group_key)
        result = detector.detect(incident, raw_text)
        candidates = recorder.last_candidates if recorder is not None else None
        return {
            "incident_id": incident_id,
            "is_duplicate": bool(result.is_duplicate),
            "duplicate_of": list(result.duplicate_of),
            "strategy": normalize_strategy(result.strategy, mode, candidates),
            "rationale": result.rationale,
            "candidates": [
                {"incident_id": c.incident_id, "similarity": c.similarity_score} for c in (candidates or [])
            ],
        }

    return predict_fn


def _gemini_llm() -> Any:
    """Mismo LLM que `factory.create_incident_service()` (GEMINI_MODEL, temperatura 0)."""
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        google_api_key=os.environ["GEMINI_API_KEY"],
        temperature=0, timeout=20, max_retries=1,
    )


def _summarize(name: str, metrics: Dict[str, float]) -> str:
    keys = sorted(k for k in metrics if k.endswith("/mean"))
    return f"{name}: " + ", ".join(f"{k}={metrics[k]:.3f}" for k in keys)


def run(skip_judge: bool = False) -> Dict[str, Dict[str, float]]:
    from evals.seed_corpus import prepare_eval_environment
    from src.adapters.outbound.langgraph_duplicate_detector import (
        HeuristicDuplicateDetector,
        LangGraphDuplicateDetector,
    )

    tracking_uri = os.environ.get("MLFLOW_TRACKING_URI") or DEFAULT_TRACKING_URI
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(EXPERIMENT_NAME)
    # Sin autolog del SDK de Gemini: sus trazas sueltas (los nodos de LangGraph corren en otro hilo)
    # competirían con la traza de `predict_fn`, que es la que reciben los scorers.
    mlflow.gemini.autolog(disable=True)

    dataset = load_dedup_dataset()
    env = prepare_eval_environment()  # valida EVAL_DATABASE_URL, TRUNCATE en db-eval y siembra 8 incidentes
    repository = env["repository"]
    recorder = RecordingSemanticSearch(env["semantic_store"])

    scorers: List[Any] = [duplicate_decision_exact, short_circuit_strategy]
    judge_model = os.environ.get("GEMINI_JUDGE_MODEL") or "gemini-2.5-flash"
    if not skip_judge:
        scorers.append(build_dedup_rationale_judge(judge_model))

    baseline = HeuristicDuplicateDetector(repository)
    agent = LangGraphDuplicateDetector(recorder, _gemini_llm(), HeuristicDuplicateDetector(repository))
    runs = [
        (BASELINE_RUN, "HeuristicDuplicateDetector", build_predict_fn(baseline, "baseline")),
        (AGENT_RUN, "LangGraphDuplicateDetector", build_predict_fn(agent, "agent", recorder)),
    ]
    common = {
        "dataset": "evals/datasets/dedup_golden.json", "dataset_cases": len(dataset),
        "seed_corpus_size": len(env["seeded_ids"]), "gemini_model": os.environ.get("GEMINI_MODEL", ""),
        "embedding_model": os.environ.get("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001"),
        "judge_model": "skipped" if skip_judge else judge_model, "min_similarity": 0.50,
    }
    summary: Dict[str, Dict[str, float]] = {}
    for run_name, detector_name, predict_fn in runs:
        with mlflow.start_run(run_name=run_name):
            mlflow.log_params({**common, "detector": detector_name})
            result = mlflow.genai.evaluate(data=dataset, predict_fn=predict_fn, scorers=scorers)
            summary[run_name] = dict(result.metrics)

    print(f"\n=== Resumen comparativo ({EXPERIMENT_NAME} @ {tracking_uri}) ===")
    for run_name, metrics in summary.items():
        print(_summarize(run_name, metrics))
    return summary


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Evals de duplicados: baseline heurístico vs. agente LangGraph")
    parser.add_argument("--skip-judge", action="store_true",
                        help="Solo scorers deterministas (sin el juez LLM dedup_rationale_groundedness).")
    args = parser.parse_args(argv)
    if not (os.environ.get("GEMINI_API_KEY") or "").strip():
        print("ERROR: falta GEMINI_API_KEY (embeddings, agente y juez la necesitan).", file=sys.stderr)
        return 1
    try:
        run(skip_judge=args.skip_judge)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
