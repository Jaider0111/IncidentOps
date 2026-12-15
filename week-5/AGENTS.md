# AGENTS.md — Manual operativo de IncidentOps

Guía para agentes de código (Claude Code, vía `CLAUDE.md`) que trabajan en este repositorio. Describe **cómo operar** el código actual; los principios innegociables están en `.specify/memory/constitution.md` (oficial) y `docs/constitution.md`, y la visión de producto en `docs/ROADMAP.md`.

## Estructura actual (Arquitectura Hexagonal, ADR-003)

```text
src/
├── domain/                 # Núcleo puro (solo stdlib): models.py, triage_rules.py, sla_calculator.py
├── application/            # ports.py (IncidentRepositoryPort) y services.py (IncidentService, ValidationError)
├── adapters/
│   ├── inbound/            # api/ (FastAPI: app.py, schemas.py) y cli.py (Typer)
│   └── outbound/           # sqlite_repository.py, postgres_repository.py (psycopg), factory.py (DATABASE_URL),
│                           # agentes LangGraph, observability.py (trazas MLflow opt-in) y agent_guardrails.py (Semana 5)
└── context_audit.py        # Herramienta de la Semana 1 (auditoría de tokens)
tests/                      # Pruebas de aceptación BDD (test_spec_<NNN>_*.py)
specs/                      # 001-triage-endpoint-manual.md (SDD manual), 002-*/ a 007-*/ (Spec Kit)
docs/                       # ROADMAP.md, constitution.md, adr/ (MADR: 000-template.md, 001–007), speckit-analyze-*.md
data/sample_incidents.json  # 10 reportes de ejemplo para el motor de triaje
.specify/                   # Spec Kit (plantillas, scripts, memory/constitution.md)
.claude/skills/              # speckit-* (Spec Kit), hexagonal-architecture, bdd-acceptance, adr-writer, security-auditor y qa-test-auditor
Dockerfile · .dockerignore · docker-compose.yml   # runtime api + db (ADR-004)
SDD_LOG.md                  # Bitácora crítica del taller autónomo de la Semana 2
evals/                      # Semana 4 (MLflow 3, ADR-006): seed_corpus.py, datasets/{dedup,triage}_golden.json, scorers/, run_dedup_eval.py, run_triage_eval.py, inspect_eval.py, rejudge_missing.py
EVALS_LOG.md                # Bitácora del taller autónomo de la Semana 4 (evals y calibración humano-vs-juez)
evals/run_dedup_security_eval.py  # Semana 5: eval EDD de seguridad V2 (datasets/dedup_security_adversarial.json, scorers/dedup_security_scorers.py)
docs/practica-semana5.md    # Bitácora de la práctica guiada de la Semana 5 (seguridad)
evals/run_triage_security_eval.py # Semana 5 (taller, spec 007): eval EDD de seguridad V1 (datasets/triage_security_adversarial.json, scorers/triage_security_scorers.py)
evals/gemini_llm.py         # Semana 5: cliente Gemini de los evals de seguridad (reintenta 503, cambia de modelo ante 429 vía GEMINI_MODEL_CHAIN, registra models_used)
QA_SECURITY_LOG.md          # Bitácora del taller autónomo de la Semana 5 (threat model V1–V4, EDD, pruebas negativas, revisión humana)
../.github/workflows/ci.yml # Quality Gate (raíz del repo): ruff + ruff --select S + pytest --cov-fail-under=80 + compose config
```

## Comandos

```bash
uv sync                                                    # instalar dependencias
uv run ruff check src/                                     # fronteras hexagonales (TID251/TID252)
uv run pytest -v                                           # pruebas de aceptación BDD
uv run python -m src.domain.triage_rules                   # auditoría del triaje sobre data/sample_incidents.json
uv run python -m src.domain.sla_calculator                 # casos borde de SLA
uv run python -m src.adapters.outbound.sqlite_repository --records 10000   # benchmark SQLite (ADR-001)
uv run python -m src.adapters.inbound.cli triage --incident-id INC-1001 --raw-text "HTTP 502 Bad Gateway en pasarela de pagos"
uv run python -m src.adapters.inbound.cli summary [--component payments-gateway] [--reference-time 2026-11-05T12:00:00]
uv run python -m src.adapters.inbound.cli create --title "Pasarela caída" --raw-text "HTTP 502 Bad Gateway en pasarela de pagos" [--incident-id INC-3001] [--created-at ISO] [--status OPEN]
uv run python -m src.adapters.inbound.cli sla --incident-id INC-3001 [--reference-time 2026-11-09T09:00:00]
uv run python -m src.adapters.inbound.cli health
uv run uvicorn src.adapters.inbound.api.app:create_app --factory --reload   # API REST
docker compose config -q && docker compose up --build                        # api + db (PostgreSQL 16)
docker compose --profile eval up -d db-eval mlflow                           # Semana 4: db-eval :5433 + MLflow UI :5000
uv run --env-file .env python -m evals.seed_corpus                           # siembra 8 incidentes canónicos en db-eval
uv run --env-file .env python -m evals.run_dedup_eval [--skip-judge]         # baseline heurístico vs. agente LangGraph
uv run --env-file .env python -m evals.run_triage_eval [--skip-judge] [--only triage_langgraph_agent]
uv run --env-file .env python -m evals.rejudge_missing --experiment <exp> --judge-model <modelo>   # re-juzga solo casos sin veredicto
uv run --env-file .env python -m evals.inspect_eval [--experiment incidentops-triage-evals] [--output evals/triage_report.md]
uv run --env-file .env python -m evals.run_dedup_security_eval --run-name <nombre>   # Semana 5: EDD de seguridad V2
uv run --env-file .env python -m evals.run_triage_security_eval --run-name <nombre>  # Semana 5: EDD de seguridad V1 (triaje)
uv run ruff check --select S src/                                                     # Semana 5: seguridad estática (paso del Quality Gate)
uv run pytest -v --cov=src/domain --cov=src/application --cov-report=term-missing --cov-fail-under=80
uv run ruff check src/ evals/ tests/
```

Variables de seguridad (Semana 5): `MLFLOW_TRACING_ENABLED` (por defecto `false`; `true` activa `mlflow.langchain.autolog` y los atributos `guardrail.*`), `INCIDENTOPS_MCP_READONLY` (por defecto `false`; `true` hace que la herramienta MCP `create_incident` lance `PermissionError`) e `INCIDENTOPS_API_KEY` (vacía = API abierta; con valor, `/api/v1/incidents*` exige `X-API-Key`, `/health` sigue público).

`DATABASE_URL` elige el almacenamiento (ADR-004): sin variable o `sqlite:///:memory:` (por defecto), `sqlite:///incidentops.db`, o `postgresql://usuario:clave@host:5432/base`. Para encadenar `create` y `sla` en la CLI usa una base en archivo. La prueba de contrato contra PostgreSQL real corre solo con `TEST_POSTGRES_URL` definida.

## Reglas de trabajo del agente

1. Empieza en **modo Plan** (solo lectura; en Claude Code, `Shift+Tab`): lee la Constitución, la spec y el código; pregunta lo ambiguo. Edita solo con un plan aprobado.
2. Nuevas funcionalidades: `/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-analyze` → `/speckit-implement`.
3. Usa la skill `hexagonal-architecture` al tocar `src/` y `bdd-acceptance` al escribir specs o pruebas.
4. Dependencias solo con `uv add` / `uv add --dev`, y solo si una spec o plan aprobado las justifica.
5. Nombres de componentes y claves de duplicado en kebab-case (`payments-gateway:http-502-outage`).
6. No des una tarea por terminada sin `uv run ruff check src/ evals/ tests/`, `uv run ruff check --select S src/` y `uv run pytest -v --cov=src/domain --cov=src/application --cov-fail-under=80` en verde (es el Quality Gate de CI).
7. Las decisiones estructurales van en un ADR nuevo (skill `adr-writer`, plantilla `docs/adr/000-template.md`) y luego `/speckit-constitution`, antes de especificar el hito; no reescribas ADRs aceptados.
8. Las evaluaciones viven en `evals/` y nunca en `src/` (Ruff prohíbe `mlflow` en dominio, aplicación y adaptadores primarios; la única excepción en `src/` es la trazabilidad opt-in de `src/adapters/outbound/observability.py`); solo escriben en `EVAL_DATABASE_URL` (base `*_eval`), nunca en `DATABASE_URL`.
9. Todo texto externo que llegue a un prompt (reporte, título, candidatos de pgvector) pasa por `agent_guardrails.py` y va delimitado en etiquetas `<untrusted_...>`; usa la skill `security-auditor` antes de tocar agentes, MCP o API, y `qa-test-auditor` al escribir pruebas. El SQL siempre es un literal estático con parámetros (nada de f-strings en consultas) y los incidentes críticos los protege `enforce_triage_security_floor` (ADR-007).
