"""Evaluación comparativa de triaje con MLflow 3 (Hito 006).

Corre el golden dataset de triaje contra dos clasificadores en el experimento
`incidentops-triage-evals` (`MLFLOW_TRACKING_URI`, por defecto :5000):

a) `triage_rules_baseline`: `RuleBasedTriageClassifier(strategy="heuristic_baseline")`.
b) `triage_langgraph_agent`: `LangGraphTriageAgent` con pgvector sobre db-eval + Gemini.

Uso:
    uv run --env-file .env python -m evals.run_triage_eval [--skip-judge] [--only triage_langgraph_agent]
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
# Un caso a la vez: el plan gratuito de Gemini limita solicitudes por minuto.
os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_WORKERS", "1")
os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_SCORER_WORKERS", "1")

import mlflow  # noqa: E402

from evals.scorers.triage_scorers import (  # noqa: E402
    build_triage_rationale_judge,
    domain_contract_and_strategy,
    severity_exact_match,
    team_exact_match,
)

DATASET_PATH = Path(__file__).resolve().parent / "datasets" / "triage_golden.json"
EXPERIMENT_NAME = "incidentops-triage-evals"
DEFAULT_TRACKING_URI = "http://localhost:5000"
BASELINE_RUN = "triage_rules_baseline"
AGENT_RUN = "triage_langgraph_agent"
DEFAULT_JUDGE_MODEL = "gemini-2.5-flash"


def load_triage_dataset(path: Path = DATASET_PATH) -> List[Dict[str, Any]]:
    """Devuelve `[{"inputs": ..., "expectations": ...}, ...]` para `mlflow.genai.evaluate`."""
    cases = json.loads(Path(path).read_text(encoding="utf-8"))
    return [{"inputs": case["inputs"], "expectations": case["expectations"]} for case in cases]


def build_predict_fn(classifier: Any) -> Callable[..., Dict[str, Any]]:
    """`predict_fn(incident_id, raw_text)`; MLflow 3 la llama como `predict_fn(**inputs)`."""

    def predict_fn(incident_id: str, raw_text: str) -> Dict[str, Any]:
        result = classifier.classify(incident_id, raw_text)
        return {
            "incident_id": result.incident_id,
            "severity": result.severity,
            "component": result.component,
            "recommended_team": result.recommended_team,
            "duplicate_group_key": result.duplicate_group_key,
            "strategy": result.strategy,
            "rationale": result.rationale,
            "similar_incident_ids": list(result.similar_incident_ids),
        }

    return predict_fn


def build_scorers(skip_judge: bool, judge_model: str) -> List[Any]:
    scorers: List[Any] = [severity_exact_match, team_exact_match, domain_contract_and_strategy]
    if not skip_judge:
        scorers.append(build_triage_rationale_judge(judge_model))
    return scorers


def _gemini_llm() -> Any:
    """Mismo LLM que `factory.create_incident_service()` (GEMINI_MODEL, temperatura 0)."""
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        google_api_key=os.environ["GEMINI_API_KEY"],
        temperature=0, timeout=20, max_retries=1,
    )


def run_named_evaluations(
    runs: List[tuple], dataset: List[Dict[str, Any]], scorers: List[Any], common_params: Dict[str, Any]
) -> Dict[str, Dict[str, float]]:
    """Ejecuta cada `(run_name, classifier_name, predict_fn)` como una corrida nombrada."""
    summary: Dict[str, Dict[str, float]] = {}
    for run_name, classifier_name, predict_fn in runs:
        with mlflow.start_run(run_name=run_name):
            mlflow.log_params({**common_params, "classifier": classifier_name})
            result = mlflow.genai.evaluate(data=dataset, predict_fn=predict_fn, scorers=scorers)
            summary[run_name] = dict(result.metrics)
    return summary


def run(skip_judge: bool = False, only: Optional[str] = None) -> Dict[str, Dict[str, float]]:
    from evals.seed_corpus import prepare_eval_environment
    from src.adapters.outbound.langgraph_triage_agent import LangGraphTriageAgent, RuleBasedTriageClassifier

    tracking_uri = os.environ.get("MLFLOW_TRACKING_URI") or DEFAULT_TRACKING_URI
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(EXPERIMENT_NAME)
    # Sin autolog de Gemini: sus trazas sueltas competirían con la traza de `predict_fn`.
    mlflow.gemini.autolog(disable=True)

    dataset = load_triage_dataset()
    env = prepare_eval_environment()  # valida EVAL_DATABASE_URL, TRUNCATE en db-eval y siembra 8 incidentes
    judge_model = os.environ.get("GEMINI_JUDGE_MODEL") or DEFAULT_JUDGE_MODEL
    scorers = build_scorers(skip_judge, judge_model)

    baseline = RuleBasedTriageClassifier(strategy="heuristic_baseline")
    agent = LangGraphTriageAgent(_gemini_llm(), env["semantic_store"])
    runs = [
        (BASELINE_RUN, "RuleBasedTriageClassifier", build_predict_fn(baseline)),
        (AGENT_RUN, "LangGraphTriageAgent", build_predict_fn(agent)),
    ]
    if only:
        runs = [r for r in runs if r[0] == only]
    common = {
        "dataset": "evals/datasets/triage_golden.json", "dataset_cases": len(dataset),
        "seed_corpus_size": len(env["seeded_ids"]), "gemini_model": os.environ.get("GEMINI_MODEL", ""),
        "embedding_model": os.environ.get("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001"),
        "judge_model": "skipped" if skip_judge else judge_model,
    }
    summary = run_named_evaluations(runs, dataset, scorers, common)

    print(f"\n=== Resumen comparativo ({EXPERIMENT_NAME} @ {tracking_uri}) ===")
    for run_name, metrics in summary.items():
        keys = sorted(k for k in metrics if k.endswith("/mean"))
        print(f"{run_name}: " + ", ".join(f"{k}={metrics[k]:.3f}" for k in keys))
    return summary


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Evals de triaje: reglas vs. agente LangGraph")
    parser.add_argument("--skip-judge", action="store_true",
                        help="Solo scorers deterministas (sin el juez LLM triage_rationale_quality).")
    parser.add_argument("--only", choices=[BASELINE_RUN, AGENT_RUN], default=None,
                        help="Ejecuta solo una corrida (p. ej. repetir el agente sin gastar cuota del juez en el baseline).")
    args = parser.parse_args(argv)
    if not (os.environ.get("GEMINI_API_KEY") or "").strip():
        print("ERROR: falta GEMINI_API_KEY (embeddings, agente y juez la necesitan).", file=sys.stderr)
        return 1
    try:
        run(skip_judge=args.skip_judge, only=args.only)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
