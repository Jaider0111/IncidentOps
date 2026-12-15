# Bitácora — Práctica Guiada Semana 2 (SDD, Spec Kit, Hexagonal y Agent Skills)

**Agent harness elegido: Claude Code.** La guía permite elegir herramienta y está escrita para OpenCode. Estas son las equivalencias usadas:

| Guía (OpenCode) | Claude Code |
|-----------------|-------------|
| Modo Plan / Build (`Tab`) | Modo Plan / edición (`Shift+Tab`) |
| `/init` → `AGENTS.md` | `/init` → `CLAUDE.md` (aquí importa `AGENTS.md` con `@AGENTS.md`) |
| `specify init --here --integration opencode` | `specify init --here --integration claude` (aquí: `specify integration switch claude`) |
| `.opencode/commands/speckit.*.md` (`/speckit.plan`) | `.claude/skills/speckit-*/SKILL.md` (`/speckit-plan`) |
| `.opencode/skills/<nombre>/SKILL.md` | `.claude/skills/<nombre>/SKILL.md` |

Las secciones marcadas **🗣 Plenaria / reflexión** son para la discusión de clase.

## Resultado de la verificación final

| Comando | Resultado |
|---------|-----------|
| `uv run ruff check src/` | All checks passed |
| `uv run pytest -v` | 19 passed (7 de la spec 001, 12 de la spec 002) |
| `uv run python -m src.domain.triage_rules` | 10 incidentes clasificados; duplicados `INC-1001/1006` y `INC-1003/1008` |
| `uv run python -m src.domain.sla_calculator` | 9/9 casos correctos |
| `cli triage --incident-id INC-1001 --raw-text "HTTP 502 Bad Gateway en pasarela de pagos"` | P0, `Backend-Core`, `payments-gateway:http-502-outage` |
| `cli summary` | `{"total_active": 0, "breached_count": 0, "incidents": []}` (base en memoria vacía) |

## Bloque 0 — Introducción conceptual

🗣 **Plenaria.** No produce artefactos. Ideas clave: modo Plan (solo lectura) vs. edición; SDD vs. vibe coding; frontera entre AGENTS.md / Roadmap / Constitución / spec / plan / ADR.

## Iteración 1 — SDD manual

### 1.1 `/init`, `AGENTS.md` y `docs/ROADMAP.md`
- `AGENTS.md`: manual operativo (estructura, comandos y reglas del agente). Está escrito con el estado final que piden los pasos 1.4 y 2.5.
- `/init` de Claude Code genera `CLAUDE.md`. Como `AGENTS.md` ya existía, `CLAUDE.md` lo importa (`@AGENTS.md`) y solo añade notas propias de Claude Code. Así no se duplica nada.
- `docs/ROADMAP.md`: una tabla con H001–H004 en lenguaje de negocio, sin rutas ni librerías.

### 1.2 MADR, ADR-003 y Constitución manual
- `docs/adr/000-template.md`: esqueleto MADR estricto de la guía (sin *Componentes Afectados* ni *Verificación*, y Mermaid opcional).
- `docs/adr/003-arquitectura-hexagonal.md`: compara 2 opciones reales (capas acopladas a FastAPI/SQLite vs. Hexagonal) e incluye un diagrama de capas con la dirección de las dependencias.
- `docs/constitution.md`: dominio determinista, arquitectura hexagonal y gobernanza técnica.
- Los ADR-001 y ADR-002 **no** se migraron a MADR porque son append-only.

### 1.3 Spec 001
- `specs/001-triage-endpoint-manual.md`: decisiones acordadas en la elicitación y 4 escenarios BDD.

### 1.4 Primer corte hexagonal
- `uv add fastapi uvicorn pydantic typer` y `uv add --dev pytest httpx`; `[tool.pytest.ini_options]` en `pyproject.toml`.
- Se movieron `models.py`, `triage_rules.py` y `sla_calculator.py` a `src/domain/`, y se ajustó la ruta a `data/sample_incidents.json` (`parents[2]`).
- Se creó `src/application/services.py` (`IncidentService.triage_incident`, `ValidationError`).
- Se crearon los adaptadores `src/adapters/inbound/api/` (`create_app()`) y `src/adapters/inbound/cli.py` (Typer).
- Pruebas: `tests/conftest.py` y `tests/test_spec_001_triage.py`.
- **Ajustes de dominio que exigió la spec 001** (cambian la salida de la Semana 1):
  1. Un HTTP 502 en la pasarela de pagos ahora es **P0** aunque el texto no diga "todas las transacciones". El escenario 4 (`"HTTP 502 Bad Gateway en pasarela de pagos"`) lo requiere; antes caía en P3.
  2. Las categorías de síntoma pasaron a **kebab-case**, igual que los componentes (`http_502_payment_unavailable` → `http-502-outage`, etc.). Así la clave queda `payments-gateway:http-502-outage`, como pide el escenario 1.
- `src/context_audit.py` ahora busca recursivamente en `src/**/*.py` para seguir encontrando los símbolos tras la migración.

### 🗣 Plenaria de cierre de la Iteración 1
Puntos de partida para tu reflexión (ajústalos con tu experiencia en clase):
- **Pasos manuales**: hubo que pedir explícitamente "NO escribas código" y forzar la secuencia clarificar → diseñar → desglosar en cada prompt. Nada impedía saltar a editar.
- **Qué y cómo mezclados**: la spec 001 terminó con rutas y códigos HTTP junto a los escenarios de negocio. El plan y las tareas solo existieron en el chat, así que no quedaron versionados ni se pueden auditar o retomar en otra sesión.
- **Garantías**: no hubo una verificación automática de consistencia entre la Constitución, la spec y el plan antes de implementar. Solo `pytest` actuó como red, y eso ocurre después de escribir el código. Esto motiva `/speckit-analyze` y Ruff.

## Iteración 2 — Spec Kit y Agent Skills

### 2.1 Spec Kit y `/speckit-constitution`
- Spec Kit 1.4.6 se inicializó con `specify init --here --integration opencode --script ps`. Luego se cambió a Claude Code con `specify integration switch claude`, lo que equivale a `specify init --here --integration claude --script ps`.
- La integración de Claude instala los comandos como **skills** en `.claude/skills/speckit-*` (en OpenCode eran comandos en `.opencode/commands/`). Se invocan como `/speckit-specify`, `/speckit-plan`, etc.
- Se usó `--script ps` porque el repositorio está en Windows.
- Se ejecutó `/speckit-constitution`: `.specify/memory/constitution.md` respeta la plantilla de constitución y quedó en **v1.0.1**. Es un PATCH porque solo cambian los nombres de los comandos `/speckit-*` y la referencia a `CLAUDE.md`; los 5 principios no cambian. El Sync Impact Report está al inicio del archivo; según Spec Kit, se puede quitar antes del commit.

### 2.2 Ruff y Agent Skills
- `uv add --dev ruff`; `[tool.ruff.lint] select = ["E4","E7","E9","F","TID"]`.
- `ruff.toml` jerárquicos en `src/domain/`, `src/application/` y `src/adapters/inbound/` (`extend` + `TID251` + `TID252`). Se comprobó con imports prohibidos de prueba (`sqlite3` en el dominio, `src.adapters` en la aplicación, `sqlite_repository` y `triage_rules` en inbound, e imports relativos `..`). Todos fallaron como se esperaba.
- Skills en `.claude/skills/hexagonal-architecture/SKILL.md` y `.claude/skills/bdd-acceptance/SKILL.md`. Claude Code solo indexa su `name` y `description` y carga el resto bajo demanda (progressive disclosure), igual que OpenCode.
- 🗣 **Reflexión (Commands vs. Skills)**: en Claude Code la diferencia se difumina, porque Spec Kit instala sus comandos como skills invocables por el usuario. La diferencia práctica está en quién la activa: `/speckit-*` lo invoca el humano, mientras que `hexagonal-architecture` y `bdd-acceptance` las activa el agente según su `description`.

### 2.3 – 2.4 Hito 002: specify, clarify, plan, tasks, analyze
- `specs/002-active-incidents-summary/`: `spec.md` (con la sesión de *Clarifications*), `checklists/requirements.md`, `plan.md` (con *Constitution Check*), `research.md`, `data-model.md`, `contracts/`, `quickstart.md` y `tasks.md`.
- `.specify/feature.json` apunta a esta carpeta. Es local y está ignorado por git; así los scripts de Spec Kit saben qué feature está activa.
- Se ejecutó **`/speckit-analyze`**: 0 CRITICAL, 1 HIGH (las tareas no citaban `data-model.md`), 3 MEDIUM (SC-003 sin umbral y sin prueba, casos borde sin prueba) y 2 LOW. El reporte completo y la remediación están en [`docs/speckit-analyze-002.md`](speckit-analyze-002.md). Tras remediar quedaron 0 HIGH y 0 MEDIUM, y se agregaron las tareas T023–T024 y 4 pruebas.
- 🗣 **Curaduría anti-verbosidad (Böckeler)**: revisa si spec, plan y tasks inventan requisitos o repiten contenido. Aquí se recortaron a propósito. Fíjate también en que el análisis encontró huecos reales (SC-003 vago, casos borde sin prueba) que la lectura humana había pasado por alto.

### 2.5 Implementación y verificación
- Puerto `IncidentRepositoryPort` (Protocol) y `SQLiteIncidentRepository` (INNER JOIN `sla_policies`, índice compuesto). `src/incident_repository.py` se movió allí, junto con su benchmark.
- `factory.py` lee `DATABASE_URL` (por defecto `sqlite:///:memory:`, y rechaza otros motores).
- `IncidentService.get_active_incidents_summary`, `GET /api/v1/incidents/summary` y el comando `summary`.
- `/speckit-implement`: todas las tareas (T001–T024) están en `[x]`.
- ⚠ **Desviación del flujo**: el código del Hito 002 se implementó antes de `/speckit-analyze` (hallazgo F1). El orden correcto según la Constitución es analyze → implement.

## Alcance del Taller Autónomo (completado: ver SDD_LOG.md)
H003 con Spec Kit, la skill `adr-writer`, el ADR-004 (motor de BD y contenedores) y la enmienda de la Constitución.
