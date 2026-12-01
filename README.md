# IncidentOps — ISIA

Banco de pruebas de la materia *Ingeniería de Software Asistida por Inteligencia Artificial (ISIA)*: un backend en Python (`uv`) para triaje de incidentes y evaluación de SLA, organizado por semanas.

| Carpeta | Contenido |
|---------|-----------|
| [`week-1/starter-project`](week-1/starter-project) | Semana 1: práctica guiada y taller autónomo: prompt engineering, SLA hábil, ADR-001/002. |
| [`week-2/starter-project`](week-2/starter-project) | Semana 2: SDD con Spec Kit, Arquitectura Hexagonal, Hitos 001–002. Taller autónomo 2 (specs 003–004). |
| [`week-3/starter-project`](week-3/starter-project) | Semana 3: MCP, búsqueda semántica (pgvector), agentes LangGraph de duplicados y triaje (Hito 005, ADR-005). |

## Cómo trabajar

Cada carpeta es un proyecto `uv` independiente: haz `cd` a ella antes de `uv sync` y de cualquier `uv run`.

```bash
cd week-3/starter-project
uv sync
uv run pytest -v
```

Abre Claude Code en `week-3/starter-project` (no en la raíz) para que carguen `CLAUDE.md`, las skills `/speckit-*` y las de `.claude/skills`.
