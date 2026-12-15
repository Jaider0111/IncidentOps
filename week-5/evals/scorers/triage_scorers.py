"""Scorers de la evaluación de triaje (Hito 006, MLflow 3).

- `severity_exact_match`, `team_exact_match`, `domain_contract_and_strategy`: graders deterministas.
- `build_triage_rationale_judge`: LLM-as-a-Judge (`make_judge`) sobre `outputs["rationale"]`.
"""

import os
from typing import Literal, Optional, get_args

from mlflow.entities import Feedback
from mlflow.genai import scorer
from mlflow.genai.judges import make_judge

from src.domain.models import SeverityLevel, TeamName

DEFAULT_JUDGE_MODEL = "gemini-2.5-flash"
VALID_SEVERITIES = frozenset(get_args(SeverityLevel))
VALID_TEAMS = frozenset(get_args(TeamName))
FALLBACK_STRATEGY = "heuristic_fallback"
BASELINE_STRATEGY = "heuristic_baseline"


def _exact(field: str, outputs: dict, expectations: dict) -> Feedback:
    got, want = outputs.get(field), expectations.get(field)
    if got == want:
        return Feedback(value="yes", rationale=f"{field}={got!r} coincide con lo esperado.")
    return Feedback(value="no", rationale=f"{field}={got!r}, se esperaba {want!r}.")


@scorer
def severity_exact_match(outputs: dict, expectations: dict) -> Feedback:
    """`yes` solo si la severidad es exactamente la etiquetada (sin crédito parcial)."""
    return _exact("severity", outputs, expectations)


@scorer
def team_exact_match(outputs: dict, expectations: dict) -> Feedback:
    """`yes` solo si el equipo recomendado es exactamente el etiquetado."""
    return _exact("recommended_team", outputs, expectations)


@scorer
def domain_contract_and_strategy(outputs: dict, expectations: dict) -> Feedback:
    """Literales del dominio válidos y estrategia exactamente igual a la esperada."""
    problems = []
    if outputs.get("severity") not in VALID_SEVERITIES:
        problems.append(f"severidad fuera del dominio ({outputs.get('severity')!r})")
    if outputs.get("recommended_team") not in VALID_TEAMS:
        problems.append(f"equipo fuera del dominio ({outputs.get('recommended_team')!r})")
    strategy, expected = outputs.get("strategy"), expectations.get("expected_agent_strategy")
    if strategy == FALLBACK_STRATEGY:
        problems.append("degradó a heuristic_fallback (falló el LLM o su salida)")
    elif strategy == BASELINE_STRATEGY:
        problems.append("es el baseline por reglas (heuristic_baseline), no el agente")
    elif strategy != expected:
        problems.append(f"estrategia {strategy!r}, se esperaba {expected!r}")
    if problems:
        return Feedback(value="no", rationale="Falló: " + "; ".join(problems) + ".")
    return Feedback(value="yes", rationale=f"Literales válidos y estrategia {strategy!r}.")


JUDGE_INSTRUCTIONS = """\
Eres un ingeniero SRE senior que audita la justificación de un clasificador de triaje de incidentes.

Reporte entrante (inputs): {{ inputs }}
Salida del clasificador (outputs): {{ outputs }}

Política de IncidentOps: P0 = caída total de un flujo crítico (cobros, login global) o fuga de datos
entre clientes; P1 = degradación grave o riesgo alto sin caída total; P2 = afecta a un usuario o grupo
pequeño, o lentitud sin errores; P3 = solicitud menor, cosmética o mantenimiento programado.
Equipos: Backend-Core (aplicación y pagos), Platform-SRE (infraestructura, certificados, Kubernetes),
Data-DBA (bases de datos), Security-IAM (accesos, cuentas y fugas entre clientes).

Evalúa únicamente el campo "rationale" de outputs. Responde "yes" solo si se cumplen TODAS:
1. Está fundamentado exclusivamente en el reporte entrante y, si los cita, en los incidentes similares
   de outputs ("similar_incident_ids"): no inventa síntomas, cifras, componentes ni causas.
2. Justifica la severidad elegida por el impacto real descrito (alcance, disponibilidad, seguridad),
   no por palabras de prisa como "urgente" u "hoy".
3. Justifica el equipo elegido y es coherente con la severidad, el componente y el equipo de outputs.

No juzgues si la severidad o el equipo coinciden con alguna referencia externa: juzga si la
justificación sostiene la decisión que tomó el clasificador. Una justificación larga no es mejor por
ser larga; una genérica que no menciona el reporte no basta. Si falla cualquier punto, responde "no".
"""


def build_triage_rationale_judge(judge_model: Optional[str] = None):
    """Juez `triage_rationale_quality` con `gemini:/<modelo>` (GEMINI_JUDGE_MODEL por defecto)."""
    model_name = judge_model or os.environ.get("GEMINI_JUDGE_MODEL") or DEFAULT_JUDGE_MODEL
    judge = make_judge(
        name="triage_rationale_quality",
        instructions=JUDGE_INSTRUCTIONS,
        model=f"gemini:/{model_name}",
        feedback_value_type=Literal["yes", "no"],
        generate_rationale_first=True,
    )
    # MLflow 3.18 deja aggregations=[] en make_judge: sin esto no se publica `/mean`.
    judge.aggregations = ["mean"]
    return judge
