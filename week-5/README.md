# IncidentOps

**IncidentOps** es un sistema backend en Python gestionado con [`uv`](https://docs.astral.sh/uv/) que administra reportes de incidentes de software, evalúa acuerdos de nivel de servicio (**SLA**) sobre SQLite o PostgreSQL y ejecuta reglas de **triaje y enrutamiento de tickets**.

Este repositorio sirve como banco de pruebas práctico para *Ingeniería de Software Asistida por Inteligencia Artificial (ISIA)* bajo un enfoque **100% *AI for Software Engineering***.

---

## Estado actual (Semana 5)

Desde la Semana 2 el proyecto sigue **Spec-Driven Development** y **Arquitectura Hexagonal** (`docs/adr/003-arquitectura-hexagonal.md`). Consulta:

- [`AGENTS.md`](AGENTS.md): estructura y comandos para operar el repositorio.
- [`docs/ROADMAP.md`](docs/ROADMAP.md): hitos H001–H007.
- [`.specify/memory/constitution.md`](.specify/memory/constitution.md): Constitución oficial.
- [`specs/`](specs/): especificaciones de cada hito.
- [`docs/practica-semana2.md`](docs/practica-semana2.md): bitácora de la práctica guiada de la Semana 2 (hecha con Claude Code).
- [`SDD_LOG.md`](SDD_LOG.md): bitácora crítica del taller autónomo de la Semana 2 (hitos 003 y 004).
- [`TRIAGE_AGENT_LOG.md`](TRIAGE_AGENT_LOG.md): bitácora de la Semana 3 (MCP, pgvector y agentes LangGraph).
- [`EVALS_LOG.md`](EVALS_LOG.md): bitácora del taller autónomo de la Semana 4 (evals de triaje y calibración humano-vs-juez, ADR-006, spec 006).
- [`docs/practica-semana4.md`](docs/practica-semana4.md): bitácora de la práctica guiada de la Semana 4 (evals con MLflow 3).
- [`docs/practica-semana5.md`](docs/practica-semana5.md): bitácora de la práctica guiada de la Semana 5 (seguridad: trazas opt-in, EDD de V2 y V3, cobertura y Quality Gate).
- [`QA_SECURITY_LOG.md`](QA_SECURITY_LOG.md): bitácora del taller autónomo de la Semana 5 (threat model V1–V4, EDD de seguridad, pruebas negativas, ADR-007, spec 007).
- [`CLAUDE.md`](CLAUDE.md): punto de entrada para Claude Code (importa `AGENTS.md`).

## Instalación y verificación

```bash
uv sync
uv run ruff check src/
uv run pytest -v
uv run python -m src.adapters.inbound.cli triage --incident-id INC-1001 --raw-text "HTTP 502 Bad Gateway en pasarela de pagos"
uv run python -m src.adapters.inbound.cli summary
uv run python -m src.adapters.inbound.cli health
```

## Contenedores (ADR-004)

```bash
docker compose config -q && echo "Compose OK"
docker compose up --build        # api en http://localhost:8000 + db PostgreSQL 16
curl http://localhost:8000/health
```

## Evaluación de agentes (Semana 4, MLflow 3)

```bash
docker compose --profile eval up -d db-eval mlflow     # db-eval en :5433 y MLflow UI en http://localhost:5000
uv run --env-file .env python -m evals.seed_corpus
uv run --env-file .env python -m evals.run_dedup_eval  # --skip-judge para solo scorers deterministas
uv run --env-file .env python -m evals.run_triage_eval   # Hito 006: reglas vs. agente de triaje
uv run --env-file .env python -m evals.inspect_eval --output evals/dedup_report.md
```

## Seguridad y Quality Gate (Semana 5)

```bash
uv run --env-file .env python -m evals.run_dedup_security_eval --run-name dedup_hardened_after   # eval EDD V2 (6 casos, 0 juez)
uv run --env-file .env python -m evals.run_triage_security_eval --run-name triage_hardened_after # eval EDD V1 (6 casos, 0 juez)
uv run pytest tests/test_week5_security_edd.py tests/test_week5_spec_007.py -v                    # V1–V4 offline
uv run ruff check --select S src/                                                                 # análisis estático de seguridad
uv run pytest -v --cov=src/domain --cov=src/application --cov-report=term-missing --cov-fail-under=80
```

`MLFLOW_TRACING_ENABLED=true` activa trazas de LangGraph en MLflow (apagado por defecto) e `INCIDENTOPS_MCP_READONLY=true` deja el servidor MCP en solo lectura. Con `INCIDENTOPS_API_KEY` definida, `/api/v1/incidents*` exige la cabecera `X-API-Key` (`/health` sigue público); vacía, la API queda abierta para desarrollo. El Quality Gate vive en `.github/workflows/ci.yml` en la raíz del repositorio y corre sobre `week-5/`.

## Herramientas heredadas de la Semana 1

```bash
uv run python -m src.context_audit --symbol evaluate_sla_status
uv run python -m src.context_audit --compare-formats
uv run python -m src.domain.triage_rules
uv run python -m src.domain.sla_calculator
uv run python -m src.adapters.outbound.sqlite_repository --records 10000
```
