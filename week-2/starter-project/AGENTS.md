# AGENTS.md — Manual operativo de IncidentOps

Guía para agentes de código (Claude Code, vía `CLAUDE.md`) que trabajan en este repositorio. Describe **cómo operar** el código actual; los principios innegociables están en `.specify/memory/constitution.md` (oficial) y `docs/constitution.md`, y la visión de producto en `docs/ROADMAP.md`.

## Estructura actual (Arquitectura Hexagonal, ADR-003)

```text
src/
├── domain/                 # Núcleo puro (solo stdlib): models.py, triage_rules.py, sla_calculator.py
├── application/            # ports.py (IncidentRepositoryPort) y services.py (IncidentService, ValidationError)
├── adapters/
│   ├── inbound/            # api/ (FastAPI: app.py, schemas.py) y cli.py (Typer)
│   └── outbound/           # sqlite_repository.py y factory.py (DATABASE_URL)
└── context_audit.py        # Herramienta de la Semana 1 (auditoría de tokens)
tests/                      # Pruebas de aceptación BDD (test_spec_<NNN>_*.py)
specs/                      # 001-triage-endpoint-manual.md (SDD manual), 002-*/ (Spec Kit)
docs/                       # ROADMAP.md, constitution.md, adr/ (MADR: 000-template.md, 001–003)
data/sample_incidents.json  # 10 reportes de ejemplo para el motor de triaje
.specify/                   # Spec Kit (plantillas, scripts, memory/constitution.md)
.claude/skills/              # speckit-* (Spec Kit), hexagonal-architecture y bdd-acceptance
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
uv run uvicorn src.adapters.inbound.api.app:create_app --factory --reload   # API REST
```

`DATABASE_URL` elige el almacenamiento (por defecto `sqlite:///:memory:`; p. ej. `sqlite:///incidentops.db`).

## Reglas de trabajo del agente

1. Empieza en **modo Plan** (solo lectura; en Claude Code, `Shift+Tab`): lee la Constitución, la spec y el código; pregunta lo ambiguo. Edita solo con un plan aprobado.
2. Nuevas funcionalidades: `/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-analyze` → `/speckit-implement`.
3. Usa la skill `hexagonal-architecture` al tocar `src/` y `bdd-acceptance` al escribir specs o pruebas.
4. Dependencias solo con `uv add` / `uv add --dev`, y solo si una spec o plan aprobado las justifica.
5. Nombres de componentes y claves de duplicado en kebab-case (`payments-gateway:http-502-outage`).
6. No des una tarea por terminada sin `uv run ruff check src/` y `uv run pytest -v` en verde.
7. Las decisiones estructurales van en un ADR nuevo (`docs/adr/000-template.md`); no reescribas ADRs aceptados.
