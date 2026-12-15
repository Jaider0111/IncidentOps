# Constitución de IncidentOps

Principios innegociables que todo hito del `docs/ROADMAP.md` debe respetar. Este documento adopta decisiones ya justificadas en los ADRs; no describe cómo operar el repositorio (eso vive en `AGENTS.md`).

## I. Dominio determinista único

Las reglas de negocio existen **una sola vez**, en `src/domain/`, y ninguna capa externa las reimplementa ni las duplica.

- **Severidades y SLA** (`SLA_POLICY_TABLE`):

  | Severidad | Tiempo máximo | Reloj |
  |-----------|---------------|-------|
  | P0 | 60 min | 24/7 calendario continuo |
  | P1 | 240 min | 24/7 calendario continuo |
  | P2 | 480 min | Horario hábil L–V 08:00–18:00 |
  | P3 | 1440 min | Horario hábil L–V 08:00–18:00 |

- **Escalamiento**: un incidente no resuelto requiere escalamiento al alcanzar el **75 %** de su SLA o al incumplirlo (ADR-002).
- **Triaje por impacto real** (radio de afectación, seguridad multi-tenant, disponibilidad), nunca por palabras de prisa como "urgente" u "hoy".
- **Equipos válidos**: `Backend-Core`, `Platform-SRE`, `Data-DBA`, `Security-IAM`.
- **Estados**: `OPEN`, `IN_PROGRESS`, `ESCALATION_REQUIRED`, `RESOLVED`. Se consideran activos `OPEN` e `IN_PROGRESS`; se consideran abiertos (para duplicados) todos menos `RESOLVED`.
- **Clave de duplicados**: `<component>:<symptom-category>`, ambos en kebab-case (p. ej. `payments-gateway:http-502-outage`).
- Mismo insumo ⇒ mismo resultado: sin aleatoriedad, red ni reloj implícito en el dominio (el instante de referencia siempre se recibe como parámetro).

## II. Arquitectura Hexagonal (ADR-003)

- `src/domain/`: núcleo puro (`models.py`, `triage_rules.py`, `sla_calculator.py`). Solo biblioteca estándar; cero imports de frameworks, HTTP, BD, ORMs o de otras capas.
- `src/application/`: casos de uso compartidos (`services.py` con `IncidentService`) y puertos secundarios (`ports.py`, `typing.Protocol`). Solo stdlib y `src.domain`.
- `src/adapters/inbound/`: adaptadores primarios — API REST (FastAPI) y CLI (Typer) — que **siempre delegan en `IncidentService`**. Toda capacidad nueva se expone con paridad en REST y CLI. El núcleo queda listo para un futuro adaptador MCP sin duplicar lógica.
- `src/adapters/outbound/`: adaptadores secundarios intercambiables que implementan los puertos; se seleccionan con `DATABASE_URL` mediante `factory.py`.

## III. Gobernanza técnica y calidad

- Python ≥ 3.10 gestionado exclusivamente con `uv` (`uv add`, `uv run`).
- FastAPI + Pydantic v2 para REST; Typer para CLI; persistencia sin ORM: SQLite3 estándar para desarrollo y pruebas (ADR-001) y PostgreSQL con `psycopg[binary]` en contenedores, elegidos por `DATABASE_URL` (ADR-004). **Cualquier otro cambio de motor de BD requiere su propio ADR previo.**
- Cada hito se especifica en BDD (`Given / When / Then`) en lenguaje de negocio, y cada escenario tiene su prueba de aceptación automatizada con `pytest`.
- Puertas de calidad obligatorias antes de dar un hito por terminado, también automatizadas en CI (`.github/workflows/ci.yml`): `uv run ruff check src/ evals/ tests/` (fronteras hexagonales), `uv run ruff check --select S src/` (seguridad), `uv run pytest -v` al 100 % con cobertura real ≥ 80 % sobre `src/domain/` y `src/application/`, y `docker compose --profile eval config -q`.
- Una decisión estructural nueva se registra como ADR (formato MADR, `docs/adr/000-template.md`); los ADR aceptados son append-only.

## IV. Evaluación de agentes aislada y auditada (ADR-006)

- El código de evaluación vive en `evals/`; `mlflow` está prohibido por Ruff en dominio, aplicación y adaptadores primarios.
- Las evaluaciones usan solo los contenedores del perfil `eval` (`db-eval`, `mlflow`) y nunca la base operativa.
- Cada evaluación combina scorers deterministas con un LLM-as-a-Judge configurable (`GEMINI_JUDGE_MODEL`), tiene pruebas 100 % offline y se calibra periódicamente contra veredictos humanos.
- Las evaluaciones de seguridad (EDD) usan solo scorers deterministas, sin juez LLM, e incluyen controles benignos para medir over-blocking.

## V. Seguridad en las fronteras con dominio puro (ADR-007)

- Todo texto externo que llegue a un LLM se sanea y se delimita con etiquetas `<untrusted_...>` en los adaptadores secundarios (`agent_guardrails.py`); el dominio no conoce prompts ni patrones de inyección.
- Guardas deterministas sobre la decisión del modelo: una inyección no fuerza duplicados ni degrada un incidente crítico por debajo de las reglas del dominio (IDOR/fuga multi-tenant → P0 `Security-IAM`; caída total de pagos atacada → P0 `Backend-Core`).
- Mínimo privilegio en las fronteras: MCP de solo lectura opcional y con `untrusted_content_warning`, `X-API-Key` opcional en la API (con `/health` público), límites de entrada, errores 500 genéricos y contenedor sin `root`.
- Cada guardrail deja traza (`guardrail.*`) con `MLFLOW_TRACING_ENABLED=true` y tiene prueba negativa offline.
