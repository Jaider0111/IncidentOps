"""Inspector de resultados de evaluación en consola/Markdown (Semana 4).

Útil cuando no hay acceso directo a la UI de MLflow (:5000). Toma la corrida más reciente de cada
`run_name`, imprime la tabla comparativa de métricas `*/mean` y el detalle caso por caso.

Uso:
    uv run --env-file .env python -m evals.inspect_eval --experiment incidentops-dedup-evals
    uv run --env-file .env python -m evals.inspect_eval --output evals/dedup_report.md
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")

DEFAULT_EXPERIMENT = "incidentops-dedup-evals"
DEFAULT_TRACKING_URI = "http://localhost:5000"


def _as_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _cell(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text.replace("|", "\\|").replace("\n", " ")


# Campos de la salida que se muestran en su propia línea (o se omiten) en lugar del resumen clave=valor.
_LONG_OUTPUT_FIELDS = ("incident_id", "rationale", "candidates")


def _pairs(data: Dict[str, Any], skip: tuple) -> str:
    return " · ".join(f"{k}=`{_cell(v)}`" for k, v in data.items() if k not in skip)


def render_experiment_markdown(experiment_name: str, runs: List[Dict[str, Any]]) -> str:
    """Formatea el reporte (función pura, probada offline).

    Sirve para cualquier experimento (duplicados o triaje): la salida y las expectativas se muestran
    como pares clave-valor.

    `runs`: `[{"run_name", "run_id", "metrics": {...}, "params": {...}, "cases": [case, ...]}]`,
    con `case = {"inputs", "outputs", "expectations", "feedbacks": [{"name", "value", "rationale"}]}`.
    """
    lines = [f"# Reporte de evaluación: `{experiment_name}`", ""]
    if not runs:
        return "\n".join(lines + ["_No hay corridas registradas en el experimento._", ""])

    metric_names = sorted({m for run in runs for m in run.get("metrics", {}) if m.endswith("/mean")})
    lines += ["## Métricas comparativas", "",
              "| Métrica | " + " | ".join(f"`{r['run_name']}`" for r in runs) + " |",
              "| --- | " + " | ".join("---:" for _ in runs) + " |"]
    for metric in metric_names:
        values = []
        for run in runs:
            value = run.get("metrics", {}).get(metric)
            values.append("—" if value is None else f"{value:.3f}")
        lines.append(f"| `{metric}` | " + " | ".join(values) + " |")
    lines.append("")

    for run in runs:
        lines += [f"## Corrida `{run['run_name']}`", ""]
        if run.get("run_id"):
            lines.append(f"- run_id: `{run['run_id']}`")
        for key in sorted(run.get("params", {})):
            lines.append(f"- {key}: `{run['params'][key]}`")
        lines.append("")
        cases = sorted(run.get("cases", []), key=lambda c: str(c.get("inputs", {}).get("incident_id", "")))
        for case in cases:
            inputs, outputs = case.get("inputs", {}), case.get("outputs", {})
            expectations = case.get("expectations", {})
            title = f" — {inputs['title']}" if inputs.get("title") else ""
            lines += [
                f"### {inputs.get('incident_id', '¿?')}{title}", "",
                f"- Entrada: {_cell(inputs.get('raw_text', ''))}",
                f"- Salida: {_pairs(outputs, _LONG_OUTPUT_FIELDS)}",
                f"- Rationale del sistema: {_cell(outputs.get('rationale', ''))}",
                f"- Esperado: {_pairs(expectations, ('notes',))}",
            ]
            if outputs.get("candidates"):
                lines.append(f"- Candidatos pgvector: `{_cell(outputs['candidates'])}`")
            lines += ["", "| Scorer | Valor | Rationale |", "| --- | --- | --- |"]
            for fb in sorted(case.get("feedbacks", []), key=lambda f: f.get("name", "")):
                lines.append(f"| `{fb.get('name')}` | `{fb.get('value')}` | {_cell(fb.get('rationale') or '')} |")
            lines.append("")
    return "\n".join(lines)


def _trace_case(trace: Any) -> Optional[Dict[str, Any]]:
    """Extrae inputs/outputs/expectations/feedbacks; ignora trazas sin scorers (p. ej. autolog de Gemini)."""
    from mlflow.entities import Expectation, Feedback

    feedbacks, expectations = [], {}
    for assessment in trace.info.assessments or []:
        if getattr(assessment, "valid", True) is False:
            continue  # reemplazado con override_feedback (p. ej. por evals.rejudge_missing)
        if isinstance(assessment, Feedback):
            feedbacks.append({"name": assessment.name, "value": assessment.value,
                              "rationale": assessment.rationale})
        elif isinstance(assessment, Expectation):
            expectations[assessment.name] = assessment.value
    inputs, outputs = _as_dict(trace.data.request), _as_dict(trace.data.response)
    if not feedbacks or "incident_id" not in inputs:
        return None
    return {"inputs": inputs, "outputs": outputs, "expectations": expectations, "feedbacks": feedbacks}


def collect_runs(experiment_name: str, run_name: Optional[str] = None) -> List[Dict[str, Any]]:
    import mlflow

    experiment = mlflow.get_experiment_by_name(experiment_name)
    if experiment is None:
        raise ValueError(f"No existe el experimento '{experiment_name}'. ¿Ya corriste evals.run_dedup_eval?")
    all_runs = mlflow.search_runs([experiment.experiment_id], order_by=["attributes.start_time DESC"],
                                  output_format="list")
    latest: Dict[str, Any] = {}
    for run in all_runs:  # más reciente primero
        name = run.info.run_name
        if (run_name is None or name == run_name) and name not in latest:
            latest[name] = run
    collected = []
    for name in sorted(latest):
        run = latest[name]
        traces = mlflow.search_traces(locations=[experiment.experiment_id], run_id=run.info.run_id,
                                      return_type="list")
        cases = [case for case in (_trace_case(t) for t in traces) if case is not None]
        collected.append({"run_name": name, "run_id": run.info.run_id, "metrics": dict(run.data.metrics),
                          "params": dict(run.data.params), "cases": cases})
    return collected


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Inspecciona un experimento de evals de MLflow 3")
    parser.add_argument("--experiment", default=DEFAULT_EXPERIMENT)
    parser.add_argument("--run-name", default=None, help="Filtra una sola corrida (p. ej. dedup_langgraph_agent).")
    parser.add_argument("--tracking-uri", default=os.environ.get("MLFLOW_TRACKING_URI") or DEFAULT_TRACKING_URI)
    parser.add_argument("--output", default=None, help="Ruta para exportar el reporte en Markdown.")
    args = parser.parse_args(argv)

    import mlflow

    mlflow.set_tracking_uri(args.tracking_uri)
    try:
        runs = collect_runs(args.experiment, args.run_name)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    report = render_experiment_markdown(args.experiment, runs)
    if args.output:
        Path(args.output).write_text(report, encoding="utf-8")
        print(f"Reporte exportado a {args.output}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
