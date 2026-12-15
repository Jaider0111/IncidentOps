# CLAUDE.md

@AGENTS.md

## Notas específicas de Claude Code

- Spec Kit está integrado como skills en `.claude/skills/speckit-*`; invócalas con `/speckit-specify`, `/speckit-clarify`, `/speckit-plan`, `/speckit-tasks`, `/speckit-analyze` y `/speckit-implement`.
- Los scripts de Spec Kit son PowerShell (`.specify/scripts/powershell/`). La feature activa se guarda en `.specify/feature.json`, que es local y no se versiona.
- Las skills de proyecto `hexagonal-architecture` y `bdd-acceptance` se cargan bajo demanda por su `description`; no copies su contenido aquí.
- No hagas commits salvo que el usuario lo pida.
