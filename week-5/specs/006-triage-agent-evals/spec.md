# Feature Specification: Evaluación sistemática del agente de triaje

**Feature Branch**: `006-triage-agent-evals` · **Created**: 2026-12-10 · **Status**: Clarified
**Hito**: H006 — Evaluación Sistemática de Agentes (Graders & Evals) · **ADR**: ADR-006 · **Constitución**: v1.3.0
**Input**: "Queremos evaluar cuantitativamente el desempeño del Agente de Triaje frente al motor determinista por reglas sobre los incidentes representativos del sistema, midiendo exactitud de severidad, exactitud de equipo, cumplimiento del contrato/estrategia y calidad de la justificación técnica con un juez LLM en nuestro servidor local de MLflow."

## Clarifications

### Session 2026-12-10 (`/speckit-clarify`)

- Q: ¿Qué incidentes forman el conjunto de referencia y con qué etiquetas? → A: 10 casos fijos (TRIAGE-01 a TRIAGE-10): siete reportes de las Semanas 1–3 (INC-1001, 1002, 1003, 1004, 1005, 1007, 1010), los casos 2 y 5 del taller de la Semana 3 (checkout caído sin "502" y cobro en carrito con historial similar) y un caso nuevo de borde (Ingress de Kubernetes con 35 % de timeouts). Cada caso fija severidad, equipo recomendado y estrategia esperada `langgraph_agent`. Entre todos deben aparecer las 4 severidades y los 4 equipos.
- Q: ¿Qué cuenta como acierto de severidad y de equipo? → A: igualdad exacta del literal (`P0`…`P3`, nombre exacto del equipo). No hay crédito parcial (P1 frente a P0 es un fallo).
- Q: ¿Qué verifica la métrica de contrato y estrategia? → A: que severidad y equipo pertenezcan a los literales del dominio **y** que la estrategia sea exactamente la esperada. El baseline se identifica como `heuristic_baseline` y una degradación del agente como `heuristic_fallback`; ambas cuentan como fallo, para que una degradación silenciosa no pase como acierto.
- Q: ¿Qué ve el juez? → A: el reporte (entradas) y la salida completa del clasificador (severidad, componente, equipo, clave, estrategia, justificación e incidentes similares recuperados). **No** ve las etiquetas esperadas: juzga si la justificación está fundamentada y es coherente con lo que el sistema decidió, no si la decisión es correcta (eso ya lo miden las métricas exactas). Veredicto binario `yes`/`no`, razonando antes de decidir.
- Q: ¿Qué modelo juzga? → A: el indicado por `GEMINI_JUDGE_MODEL` (por defecto `gemini-2.5-flash`), siempre en formato `gemini:/<modelo>` y distinto del modelo del agente.
- Q: ¿Contra qué historial busca el agente? → A: el corpus semilla aislado de la base de evaluación (los 8 incidentes canónicos de la práctica guiada), resembrado al inicio de cada ejecución. Un caso nunca se recupera a sí mismo.
- Q: ¿Cómo se ejecuta sin cuota del juez? → A: la opción `--skip-judge` ejecuta solo las tres métricas deterministas.

## User Scenarios & Testing

### Escenario 1 — Conjunto de referencia válido y con cobertura completa (P1)
- **Given** el conjunto de referencia de triaje
- **When** se valida su estructura
- **Then** contiene exactamente 10 casos únicos TRIAGE-01 a TRIAGE-10, cada uno con identificador de incidente, reporte, severidad, equipo recomendado y estrategia esperada `langgraph_agent`
- **And** entre todos aparecen las severidades P0, P1, P2 y P3 y los equipos Backend-Core, Platform-SRE, Data-DBA y Security-IAM.

### Escenario 2 — Exactitud de severidad y de equipo (P1)
- **Given** un caso etiquetado P0 para Backend-Core
- **When** se evalúa una clasificación P0 para Backend-Core
- **Then** las métricas de severidad y de equipo dan `yes`
- **And** si la clasificación fuera P1 para Platform-SRE, ambas darían `no` con un motivo que nombra el valor obtenido y el esperado.

### Escenario 3 — Contrato del dominio y degradación detectados (P1)
- **Given** un caso cuya estrategia esperada es `langgraph_agent`
- **When** se evalúa una salida con severidad `P5` o equipo `DevOps`, o una salida correcta pero producida por `heuristic_fallback` o `heuristic_baseline`
- **Then** la métrica de contrato y estrategia da `no` y explica la causa
- **And** una salida con literales válidos y estrategia `langgraph_agent` da `yes`.

### Escenario 4 — Juez de calidad de la justificación configurable y sin red (P2)
- **Given** `GEMINI_JUDGE_MODEL=gemini-2.5-flash` (o un modelo pasado explícitamente)
- **When** se construye el juez `triage_rationale_quality`
- **Then** queda configurado con `gemini:/gemini-2.5-flash`, veredicto `yes`/`no`, razonamiento previo al veredicto y agregación por media
- **And** construirlo no realiza ninguna llamada de red.

### Escenario 5 — Comparación de dos corridas nombradas sin tocar la base operativa (P1)
- **Given** la base de evaluación aislada resembrada y el servidor local de MLflow
- **When** se ejecuta la evaluación de triaje
- **Then** el experimento `incidentops-triage-evals` registra las corridas `triage_rules_baseline` y `triage_langgraph_agent` sobre los mismos 10 casos, cada una con sus métricas medias de severidad, equipo, contrato/estrategia y (salvo `--skip-judge`) calidad de justificación
- **And** la base operativa y el código de `src/` no se modifican.

### Edge Cases
- El proveedor LLM falla o no hay cuota: el agente degrada a reglas y la métrica de contrato lo marca `no`; la corrida termina igual.
- El juez agota cuota o supera su tiempo límite: el caso queda sin veredicto y se excluye de la media del juez (se reporta aparte).
- `EVAL_DATABASE_URL` apunta a la base operativa o a una base que no termina en `_eval`: la ejecución se rechaza antes de truncar.

## Requirements

- **FR-001**: Conjunto de referencia de 10 casos versionado en el repositorio con la estructura caso → entradas → expectativas.
- **FR-002**: Métricas deterministas de severidad, equipo y contrato/estrategia con veredicto `yes`/`no` y motivo legible.
- **FR-003**: Juez LLM `triage_rationale_quality` parametrizado por `GEMINI_JUDGE_MODEL`, binario, con razonamiento previo y media agregada.
- **FR-004**: Ejecución de dos corridas nombradas en el experimento `incidentops-triage-evals`, con parámetros de la corrida (clasificador, modelos, tamaño del conjunto) y opción `--skip-judge`.
- **FR-005**: El historial semántico del agente es el corpus aislado de la base de evaluación; nunca la base operativa.
- **FR-006**: El inspector de la práctica guiada exporta también este experimento a Markdown.
- **RNF-001**: Sin cambios en `src/` (Constitución §VI).
- **RNF-002**: Pruebas 100 % offline (sin LLM, Docker ni servidor MLflow).
- **RNF-003**: Llamadas a Gemini mínimas: una corrida completa usa a lo sumo 10 llamadas del agente y 20 del juez.

## Success Criteria
- **SC-001**: Los 5 escenarios tienen prueba en `tests/test_week4_triage_evals.py` y pasan con `uv run pytest -v`.
- **SC-002**: `uv run ruff check src/ evals/ tests/` → `All checks passed!`.
- **SC-003**: Una ejecución real registra ambas corridas con las 4 métricas medias y permite la calibración humano-vs-juez de los 10 casos del agente.
