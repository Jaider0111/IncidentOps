---
name: hexagonal-architecture
description: Reglas de capas e imports de la Arquitectura Hexagonal de IncidentOps (ADR-003). Úsala al crear, mover o revisar código en src/, al diseñar un plan.md o al agregar un adaptador REST, CLI, MCP o de base de datos.
---

# Arquitectura Hexagonal en IncidentOps

Las dependencias apuntan siempre hacia el núcleo: `adapters → application → domain`.

## Qué puede importar cada capa

| Capa | Puede importar | No puede importar |
|------|----------------|-------------------|
| `src/domain/` | Solo biblioteca estándar y `src.domain` | Frameworks (FastAPI, Typer, Pydantic), HTTP, `sqlite3`, ORMs, `src.application`, `src.adapters` |
| `src/application/` | Stdlib, `src.domain`, sus propios `ports.py` | `src.adapters`, frameworks, drivers de BD |
| `src/adapters/inbound/` | FastAPI/Pydantic (solo en `api/`), Typer, `src.application`, `src.adapters.outbound.factory`, `src.domain.models` | `sqlite3`, repositorios concretos (`sqlite_repository`), reglas del dominio (`triage_rules`, `sla_calculator`) |
| `src/adapters/outbound/` | Drivers de BD, `src.domain`, `src.application.ports` | Frameworks HTTP/CLI, `src.adapters.inbound` |

## Reglas

1. **Lógica de negocio solo en `src/domain/`.** Si una validación o cálculo aparece en un adaptador, muévela al dominio o a `IncidentService`.
2. **Puertos con `typing.Protocol`** en `src/application/ports.py`. Un adaptador secundario implementa `IncidentRepositoryPort` sin heredar de él; agrega una prueba que verifique `isinstance(repo, IncidentRepositoryPort)` (`@runtime_checkable`).
3. **Inyección por constructor**: `IncidentService(repository)`. Los adaptadores primarios construyen el repositorio con `create_incident_repository()` de `src/adapters/outbound/factory.py` (lee `DATABASE_URL`, por defecto `sqlite:///:memory:`). Un motor nuevo exige ADR previo.
4. **Paridad REST/CLI**: cada capacidad nueva se expone en ambos adaptadores llamando al mismo método de `IncidentService`. `ValidationError` → `422` en REST y código de salida `1` en CLI. El JSON de la CLI debe ser igual al cuerpo de la respuesta REST.
5. **Esquemas de transporte** (Pydantic) solo en `src/adapters/inbound/api/schemas.py`; el dominio y la aplicación usan `dataclass`.
6. **Imports absolutos** (`from src.domain.models import ...`); nunca relativos hacia el padre.

## Verificación estática

Ruff aplica las fronteras con `flake8-tidy-imports`:

- `pyproject.toml`: `[tool.ruff.lint] select = ["E4", "E7", "E9", "F", "TID"]`.
- `src/domain/ruff.toml`, `src/application/ruff.toml`, `src/adapters/inbound/ruff.toml`: `extend` hacia `pyproject.toml`, `[lint.flake8-tidy-imports] ban-relative-imports = "parents"` (TID252) y `[lint.flake8-tidy-imports.banned-api]` (TID251) con los módulos prohibidos de la tabla.

Ejecuta `uv run ruff check src/` después de cada cambio. Si aparece `TID251`, corrige la dirección de la dependencia; nunca agregues `# noqa` ni relajes el `ruff.toml` sin un ADR.
