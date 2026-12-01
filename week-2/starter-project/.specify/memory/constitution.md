<!--
Sync Impact Report
- Versión: 1.0.0 → 1.0.1 (PATCH: aclaraciones, sin cambios de principios)
- Motivo: el agente elegido es Claude Code; Spec Kit cambió de integración opencode → claude
  (`specify integration switch claude`). Los comandos pasan a ser skills `/speckit-*`.
- Principios modificados: ninguno (I–V se mantienen con el mismo título)
- Secciones modificadas: "Flujo de trabajo y puertas de calidad" (nombres de comandos `/speckit-*`)
- Secciones añadidas / eliminadas: ninguna
- Plantillas revisadas: .specify/templates/constitution-template.md ✅ (estructura de encabezados respetada)
  .specify/templates/plan-template.md ✅ · spec-template.md ✅ · tasks-template.md ✅
- Pendientes: ninguno
-->

# Constitución de IncidentOps

## Core Principles

### I. Núcleo determinista único

Las reglas de negocio viven una sola vez en `src/domain/` (`models.py`, `triage_rules.py`, `sla_calculator.py`) y ninguna otra capa las reimplementa:

- Severidades P0 (60 min) y P1 (240 min) en calendario 24/7; P2 (480 min) y P3 (1440 min) solo en horario hábil L–V 08:00–18:00.
- Escalamiento obligatorio al alcanzar el 75 % del SLA o al incumplirlo, mientras el incidente no esté `RESOLVED`.
- Triaje por impacto real, nunca por palabras de prisa; equipos válidos: `Backend-Core`, `Platform-SRE`, `Data-DBA`, `Security-IAM`.
- Estados `OPEN`, `IN_PROGRESS`, `ESCALATION_REQUIRED`, `RESOLVED`; activos = `OPEN` e `IN_PROGRESS`.
- Clave de duplicados `<component>:<symptom-category>` en kebab-case.
- Mismo insumo ⇒ mismo resultado: el instante de referencia siempre es un parámetro explícito.

*Razón*: la misma decisión de triaje o SLA no puede variar según la interfaz que la invoque.

### II. Arquitectura Hexagonal estricta (ADR-003)

- `src/domain/`: solo biblioteca estándar; **cero** imports de frameworks, HTTP, BD, ORMs, `src.application` o `src.adapters`.
- `src/application/`: `ports.py` (puertos secundarios con `typing.Protocol`, p. ej. `IncidentRepositoryPort`) y `services.py` (`IncidentService`). Solo stdlib y `src.domain`.
- `src/adapters/inbound/`: FastAPI y Typer; obtienen el repositorio con `src.adapters.outbound.factory` y **no** importan drivers de BD, repositorios concretos ni reglas del dominio directamente.
- `src/adapters/outbound/`: implementaciones de los puertos, seleccionadas por `DATABASE_URL` (por defecto `sqlite:///:memory:`).
- Las fronteras se verifican estáticamente con Ruff (`TID251` banned-api y `TID252` ban-relative-imports = "parents") mediante `ruff.toml` jerárquicos en `src/domain/`, `src/application/` y `src/adapters/inbound/`. `uv run ruff check src/` debe pasar sin errores.

*Razón*: el roadmap anticipa REST, CLI, MCP y un motor relacional dedicado; solo así se agregan adaptadores sin tocar el núcleo.

### III. Paridad de adaptadores primarios

Toda capacidad de negocio se expone a la vez por REST y por CLI invocando **el mismo** método de `IncidentService`, con el mismo contenido de respuesta. Los errores de validación se traducen a `422` en REST y a código de salida `1` en CLI. El núcleo queda preparado para un futuro adaptador MCP sin duplicar lógica.

### IV. Persistencia intercambiable gobernada por ADR

SQLite3 estándar sin ORMs pesados (ADR-001): consultas parametrizadas, filtrado en SQL, sin N+1 y con el índice compuesto `(component, status)`. Cambiar o añadir un motor de BD exige un ADR específico previo (formato MADR) y un nuevo adaptador que cumpla `IncidentRepositoryPort`.

### V. Especificación BDD y pruebas de aceptación obligatorias

Cada hito parte de un `spec.md` en lenguaje ubicuo de negocio con escenarios `Given / When / Then` (sin nombres de clases ni tablas). Cada escenario se mapea 1:1 a una prueba `test_bdd_*` en `tests/` usando `TestClient` y `CliRunner` sobre almacenamiento aislado. `uv run pytest -v` debe terminar al 100 % en `PASSED`.

## Stack tecnológico

Python ≥ 3.10 gestionado con `uv` (`uv add`, `uv run`); FastAPI + Pydantic v2 (solo en el adaptador REST); Typer; SQLite3 estándar; `pytest` + `httpx`; Ruff para análisis estático. No se agregan dependencias sin que una especificación o plan aprobado las justifique.

## Flujo de trabajo y puertas de calidad

1. `docs/ROADMAP.md` → `/speckit-specify` (`spec.md`, qué y por qué) → `/speckit-clarify` → `/speckit-plan` (`plan.md`, cómo) → `/speckit-tasks` (`tasks.md`) → `/speckit-analyze` → `/speckit-implement`.
2. Puertas antes de cerrar un hito: `uv run ruff check src/`, `uv run pytest -v` y prueba manual del CLI.
3. Las decisiones estructurales se registran como ADR en `docs/adr/` (append-only; un ADR nuevo reemplaza al anterior, nunca se reescribe).

## Governance

Esta Constitución prevalece sobre cualquier otra práctica del repositorio. `AGENTS.md` (importado por `CLAUDE.md`) describe cómo operar el repositorio y no puede contradecirla. Toda enmienda requiere: (1) un ADR cuando cambie una decisión estructural, (2) actualizar este archivo con su Sync Impact Report y versión semántica (MAJOR: se elimina o redefine un principio; MINOR: se agrega un principio o sección; PATCH: aclaraciones), y (3) revisar que `plan-template.md`, `spec-template.md` y `tasks-template.md` sigan alineadas. Todo `plan.md` debe superar el *Constitution Check* antes de generar tareas.

**Version**: 1.0.1 | **Ratified**: 2026-12-01 | **Last Amended**: 2026-12-01
