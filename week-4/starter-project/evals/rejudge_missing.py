"""Reintenta el juez LLM solo en los casos que quedaron sin veredicto (Semana 4).

Cuando la cuota gratuita de Gemini o un `503 high demand` dejan casos sin veredicto, repetir toda la
corrida gasta cuota en casos ya juzgados. Este script toma la corrida más reciente de cada `run_name`,
vuelve a invocar el juez sobre las trazas cuyo veredicto quedó en error, reemplaza ese veredicto con
`mlflow.override_feedback` y recalcula `<juez>/mean` en la corrida.

Uso:
    uv run --env-file .env python -m evals.rejudge_missing --experiment incidentops-triage-evals \
        --judge-model gemini-3.8-flash
"""

import argparse
import os
import sys
import time
from typing import Any, Callable, Dict, List, Optional

os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")

DEFAULT_TRACKING_URI = "http://localhost:5000"


def _judge_builders() -> Dict[str, Callable[[Optional[str]], Any]]:
    from evals.scorers.dedup_scorers import build_dedup_rationale_judge
    from evals.scorers.triage_scorers import build_triage_rationale_judge

    return {"dedup_rationale_groundedness": build_dedup_rationale_judge,
            "triage_rationale_quality": build_triage_rationale_judge}


def _call_with_retries(judge: Any, case: Dict[str, Any], attempts: int, wait_seconds: float) -> Any:
    last: Optional[Exception] = None
    for attempt in range(1, attempts + 1):
        try:
            return judge(inputs=case["inputs"], outputs=case["outputs"], expectations=case["expectations"])
        except Exception as exc:  # 503/504 de Gemini: esperar y reintentar
            last = exc
            print(f"  intento {attempt}/{attempts} falló: {str(exc)[:120]}", file=sys.stderr)
            time.sleep(wait_seconds * attempt)
    raise RuntimeError(f"el juez no respondió tras {attempts} intentos: {last}")


def rejudge(experiment_name: str, judge_model: str, attempts: int = 4, wait_seconds: float = 20.0) -> List[str]:
    import mlflow
    from mlflow.entities import AssessmentSource, Feedback

    from evals.inspect_eval import _as_dict

    experiment = mlflow.get_experiment_by_name(experiment_name)
    if experiment is None:
        raise ValueError(f"No existe el experimento '{experiment_name}'.")
    builders = _judge_builders()
    latest: Dict[str, Any] = {}
    for run in mlflow.search_runs([experiment.experiment_id], order_by=["attributes.start_time DESC"],
                                  output_format="list"):
        latest.setdefault(run.info.run_name, run)

    report = []
    for run_name, run in sorted(latest.items()):
        traces = mlflow.search_traces(locations=[experiment.experiment_id], run_id=run.info.run_id,
                                      return_type="list")
        for trace in traces:
            assessments = [a for a in trace.info.assessments or [] if getattr(a, "valid", True) is not False]
            expectations = {a.name: a.value for a in assessments if not isinstance(a, Feedback)}
            for fb in [a for a in assessments if isinstance(a, Feedback) and a.name in builders]:
                if fb.value is not None:
                    continue
                inputs, outputs = _as_dict(trace.data.request), _as_dict(trace.data.response)
                case = {"inputs": inputs, "outputs": outputs, "expectations": expectations}
                judge = builders[fb.name](judge_model)
                print(f"{run_name} · {inputs.get('incident_id')} · {fb.name} …")
                verdict = _call_with_retries(judge, case, attempts, wait_seconds)
                mlflow.override_feedback(
                    trace_id=trace.info.trace_id, assessment_id=fb.assessment_id, value=verdict.value,
                    rationale=verdict.rationale,
                    source=AssessmentSource(source_type="LLM_JUDGE", source_id=f"gemini:/{judge_model}"),
                )
                report.append(f"{run_name} {inputs.get('incident_id')} {fb.name}={verdict.value}")
        _refresh_mean(mlflow, experiment.experiment_id, run, builders)
    return report


def _refresh_mean(mlflow: Any, experiment_id: str, run: Any, builders: Dict[str, Any]) -> None:
    from mlflow.entities import Feedback

    values: Dict[str, List[float]] = {}
    for trace in mlflow.search_traces(locations=[experiment_id], run_id=run.info.run_id, return_type="list"):
        for a in trace.info.assessments or []:
            if isinstance(a, Feedback) and a.name in builders and getattr(a, "valid", True) is not False \
                    and a.value in ("yes", "no"):
                values.setdefault(a.name, []).append(1.0 if a.value == "yes" else 0.0)
    with mlflow.start_run(run_id=run.info.run_id):
        for name, scores in values.items():
            mlflow.log_metric(f"{name}/mean", sum(scores) / len(scores))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Reintenta el juez solo en los casos sin veredicto")
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--judge-model", default=os.environ.get("GEMINI_JUDGE_MODEL") or "gemini-2.5-flash")
    parser.add_argument("--tracking-uri", default=os.environ.get("MLFLOW_TRACKING_URI") or DEFAULT_TRACKING_URI)
    args = parser.parse_args(argv)

    import mlflow

    mlflow.set_tracking_uri(args.tracking_uri)
    try:
        report = rejudge(args.experiment, args.judge_model)
    except (ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print("\n".join(report) if report else "No había casos sin veredicto.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
