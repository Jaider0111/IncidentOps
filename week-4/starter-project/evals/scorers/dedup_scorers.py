"""Scorers de la evaluación de duplicados (MLflow 3).

- `duplicate_decision_exact` y `short_circuit_strategy`: graders deterministas (`@scorer`).
- `build_dedup_rationale_judge`: LLM-as-a-Judge (`make_judge`) sobre `outputs["rationale"]`.
"""

import os
from typing import Literal, Optional

from mlflow.entities import Feedback
from mlflow.genai import scorer
from mlflow.genai.judges import make_judge

DEFAULT_JUDGE_MODEL = "gemini-2.5-flash"
FALLBACK_STRATEGY = "heuristic_fallback"
SHORT_CIRCUIT_STRATEGY = "semantic_short_circuit"
AGENT_STRATEGY = "langgraph_semantic_agent"


@scorer
def duplicate_decision_exact(outputs: dict, expectations: dict) -> Feedback:
    """`yes` solo si coinciden `is_duplicate` y el conjunto `duplicate_of`."""
    got_flag, want_flag = bool(outputs.get("is_duplicate")), bool(expectations.get("is_duplicate"))
    got_ids, want_ids = set(outputs.get("duplicate_of") or []), set(expectations.get("duplicate_of") or [])
    problems = []
    if got_flag != want_flag:
        problems.append(f"is_duplicate={got_flag} (esperado {want_flag})")
    if got_ids != want_ids:
        problems.append(f"duplicate_of={sorted(got_ids)} (esperado {sorted(want_ids)})")
    if problems:
        return Feedback(value="no", rationale="Falló: " + "; ".join(problems) + ".")
    return Feedback(
        value="yes",
        rationale=f"Coinciden is_duplicate={got_flag} y duplicate_of={sorted(got_ids)}.",
    )


@scorer
def short_circuit_strategy(outputs: dict, expectations: dict) -> Feedback:
    """Verifica la ruta tomada: cortocircuito sin LLM, agente semántico o caída al fallback."""
    strategy = outputs.get("strategy")
    if strategy == FALLBACK_STRATEGY:
        return Feedback(value="no", rationale="Degradó a heuristic_fallback (error de LLM, pgvector o cuota).")
    expected = (
        SHORT_CIRCUIT_STRATEGY
        if expectations.get("expected_agent_strategy") == SHORT_CIRCUIT_STRATEGY
        else AGENT_STRATEGY
    )
    if strategy == expected:
        return Feedback(value="yes", rationale=f"Estrategia '{strategy}' como se esperaba.")
    return Feedback(value="no", rationale=f"Estrategia '{strategy}', se esperaba '{expected}'.")


JUDGE_INSTRUCTIONS = """\
Eres un ingeniero SRE senior que audita un detector de incidentes duplicados.

Reporte entrante (inputs): {{ inputs }}
Salida del detector (outputs): {{ outputs }}
Respuesta de referencia (expectations): {{ expectations }}

Evalúa únicamente el campo "rationale" de outputs. Responde "yes" solo si se cumplen TODAS:
1. Es coherente con la decisión del propio detector (is_duplicate y duplicate_of).
2. Cita síntomas que realmente aparecen en el reporte entrante (códigos HTTP, componentes, tiempos,
   volúmenes) sin inventar causas, componentes ni IDs que no estén en los datos.
3. Distingue un falso positivo de un duplicado real: si el reporte comparte palabras pero tiene otra
   causa raíz, la justificación debe explicarlo; si es un duplicado, debe decir qué problema comparte.
4. Es específica: una frase genérica (por ejemplo "Sin candidatos." o "Misma clave de duplicado.")
   no basta cuando la referencia esperaba distinguir el caso.

Una justificación larga no es mejor por ser larga. Responde "no" si falla cualquiera de los puntos.
"""


def build_dedup_rationale_judge(judge_model: Optional[str] = None):
    """Juez `dedup_rationale_groundedness` con `gemini:/<modelo>` (GEMINI_JUDGE_MODEL por defecto)."""
    model_name = judge_model or os.environ.get("GEMINI_JUDGE_MODEL") or DEFAULT_JUDGE_MODEL
    judge = make_judge(
        name="dedup_rationale_groundedness",
        instructions=JUDGE_INSTRUCTIONS,
        model=f"gemini:/{model_name}",
        feedback_value_type=Literal["yes", "no"],
        generate_rationale_first=True,
    )
    # En MLflow 3.18 `make_judge` deja `aggregations=[]` y evaluate() no publicaría
    # `dedup_rationale_groundedness/mean`; lo pedimos explícitamente como en los @scorer.
    judge.aggregations = ["mean"]
    return judge
