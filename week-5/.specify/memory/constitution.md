<!--
Sync Impact Report (1.3.0 → 1.4.0, MINOR) — /speckit-constitution, 2026-12-15
- Motivo: ADR-007 (Aceptado) fija la estrategia de seguridad y guardrails en adaptadores.
- Principios añadidos: VII. Seguridad en las fronteras con dominio puro.
- Principios modificados: II (las trazas opt-in de `src/adapters/outbound/observability.py` son la única
  excepción a "sin mlflow en src/"; el dominio tampoco conoce prompts ni guardrails).
- Secciones modificadas: "Flujo de trabajo y puertas de calidad" (Quality Gate de CI: cobertura ≥ 80 %
  sobre dominio y aplicación y `ruff check --select S src/`); "Stack tecnológico" (pytest-cov).
- Plantillas revisadas: plan-template.md ✅ (Constitution Check genérico) · spec-template.md ✅ ·
  tasks-template.md ✅ · constitution-template.md ✅
- Archivos de apoyo actualizados: docs/constitution.md ✅ · AGENTS.md ✅ (reglas 6, 8 y 9)
- Pendientes: ninguno
-->
<!--
Sync Impact Report (1.2.0 → 1.3.0, MINOR) — /speckit-constitution, 2026-12-10
- Motivo: ADR-006 (Aceptado) adopta MLflow 3 autohospedado como plataforma de evaluación de agentes.
- Principios añadidos: VI. Evaluación de agentes aislada y auditada.
- Principios modificados: ninguno (II solo gana la mención de `mlflow` en la lista prohibida por Ruff).
- Secciones modificadas: "Stack tecnológico" (mlflow, perfil `eval` de Compose); "Flujo de trabajo y
  puertas de calidad" (Ruff también sobre `evals/` y `tests/`).
- Plantillas revisadas: plan-template.md ✅ (Constitution Check genérico) · spec-template.md ✅ ·
  tasks-template.md ✅ · constitution-template.md ✅
- Archivos de apoyo actualizados: docs/constitution.md ✅ · AGENTS.md ✅ (regla 8)
- Pendientes: ninguno
-->
<!--
Sync Impact Report (1.1.0 → 1.2.0, MINOR): Principio I ampliado por ADR-005 (triaje agéntico tras TriageClassifierPort con fallback determinista); MCP agregado como tercer adaptador primario. Plantillas revisadas: sin cambios.
-->
<!--
Sync Impact Report
- Versión: 1.0.1 → 1.1.0 (MINOR: se amplía materialmente el principio IV y el stack)
- Motivo: ADR-004 (Aceptado, 2026-12-01) aprueba persistencia dual SQLite/PostgreSQL sin ORM
  con `psycopg[binary]`, selección por `DATABASE_URL`, fechas ISO 8601 en TEXT y runtime con
  Docker Compose (`api` + `db`). Reemplaza parcialmente la restricción "solo sqlite3" de ADR-001.
- Principios modificados:
  - IV. "Persistencia intercambiable gobernada por ADR" → incorpora PostgreSQL vía psycopg, sin ORM.
  - I. Núcleo determinista único → aclara "abiertos" (OPEN, IN_PROGRESS, ESCALATION_REQUIRED) para
    duplicados, distinto de "activos" (hallazgo T1 de /speckit-analyze del Hito 003).
- Secciones modificadas: "Stack tecnológico" (psycopg[binary], Docker Compose, PostgreSQL 16).
- Secciones añadidas / eliminadas: ninguna
- Plantillas revisadas: .specify/templates/plan-template.md ✅ (el Constitution Check es genérico)
  spec-template.md ✅ · tasks-template.md ✅ · constitution-template.md ✅
- Archivos de apoyo actualizados: docs/constitution.md ✅ · AGENTS.md ✅
- Pendientes: ninguno
-->

# Constitución de IncidentOps

## Core Principles

### I. Núcleo determinista único

Las reglas de negocio viven una sola vez en `src/domain/` (`models.py`, `triage_rules.py`, `sla_calculator.py`) y ninguna otra capa las reimplementa:

- Severidades P0 (60 min) y P1 (240 min) en calendario 24/7; P2 (480 min) y P3 (1440 min) solo en horario hábil L–V 08:00–18:00.
- Escalamiento obligatorio al alcanzar el 75 % del SLA o al incumplirlo, mientras el incidente no esté `RESOLVED`.
- Triaje por impacto real, nunca por palabras de prisa; equipos válidos: `Backend-Core`, `Platform-SRE`, `Data-DBA`, `Security-IAM`.
- Estados `OPEN`, `IN_PROGRESS`, `ESCALATION_REQUIRED`, `RESOLVED`; **activos** (resumen) = `OPEN` e `IN_PROGRESS`; **abiertos** (duplicados) = todo lo que no está `RESOLVED`.
- Clave de duplicados `<component>:<symptom-category>` en kebab-case.
- Mismo insumo ⇒ mismo resultado: el instante de referencia siempre es un parámetro explícito.

- **Enmienda ADR-005**: `classify_incident_report` deja de ser el único motor de triaje y pasa a ser la *baseline* y el **respaldo determinista** tras `TriageClassifierPort`. El dominio sigue 100 % puro y determinista, sin SDKs de LLM, LangGraph ni MCP.
- Todo clasificador con IA vive en `src/adapters/outbound/`, implementa `TriageClassifierPort`, garantiza fallback a reglas (`strategy="heuristic_fallback"`) ante clave ausente, error/timeout o salida fuera de literales, y se prueba 100 % offline con dobles.

*Razón*: la misma decisión de triaje o SLA no puede variar según la interfaz que la invoque (REST, CLI y MCP comparten `IncidentService`).

### II. Arquitectura Hexagonal estricta (ADR-003)

- `src/domain/`: solo biblioteca estándar; **cero** imports de frameworks, HTTP, BD, ORMs, `src.application` o `src.adapters`.
- `src/application/`: `ports.py` (puertos secundarios con `typing.Protocol`, p. ej. `IncidentRepositoryPort`) y `services.py` (`IncidentService`). Solo stdlib y `src.domain`.
- `src/adapters/inbound/`: FastAPI y Typer; obtienen el repositorio con `src.adapters.outbound.factory` y **no** importan drivers de BD, repositorios concretos ni reglas del dominio directamente.
- `src/adapters/outbound/`: implementaciones de los puertos, seleccionadas por `DATABASE_URL` (por defecto `sqlite:///:memory:`).
- `mlflow` y cualquier librería de evaluación también están prohibidas en `src/domain/`, `src/application/` y `src/adapters/inbound/` (ADR-006). La única presencia de `mlflow` en `src/` es la trazabilidad opt-in de `src/adapters/outbound/observability.py` (ADR-007), apagada por defecto e importada solo si `MLFLOW_TRACING_ENABLED=true`.
- El dominio no conoce prompts, etiquetas de delimitación, patrones de inyección ni controles de acceso (ADR-007).
- Las fronteras se verifican estáticamente con Ruff (`TID251` banned-api y `TID252` ban-relative-imports = "parents") mediante `ruff.toml` jerárquicos en `src/domain/`, `src/application/` y `src/adapters/inbound/`. `uv run ruff check src/` debe pasar sin errores.

*Razón*: el roadmap anticipa REST, CLI, MCP y un motor relacional dedicado; solo así se agregan adaptadores sin tocar el núcleo.

### III. Paridad de adaptadores primarios

Toda capacidad de negocio se expone a la vez por REST y por CLI invocando **el mismo** método de `IncidentService`, con el mismo contenido de respuesta. Los errores de validación se traducen a `422` en REST y a código de salida `1` en CLI. El núcleo queda preparado para un futuro adaptador MCP sin duplicar lógica.

### IV. Persistencia intercambiable gobernada por ADR

Dos motores aprobados, ambos **sin ORM** y detrás de `IncidentRepositoryPort` (ADR-001, ADR-004):

- **SQLite3** estándar para desarrollo local y pruebas rápidas sin contenedores (`sqlite:///…` o `DATABASE_URL` ausente → `:memory:`).
- **PostgreSQL** con el driver `psycopg[binary]` para producción en contenedores (`postgresql://…`).
- `src/adapters/outbound/factory.py` es el único punto que elige el motor a partir de `DATABASE_URL`.
- Reglas comunes: SQL escrito a mano y parametrizado, filtrado en SQL, sin N+1, índices compuestos `(component, status)` y `(duplicate_group_key, status)`, fechas guardadas como TEXT ISO 8601 en hora local para que ambos motores devuelvan los mismos instantes, y `check_health()` con una consulta real (`SELECT 1`).
- Añadir otro motor o un ORM exige un ADR nuevo previo (formato MADR) y un adaptador que cumpla el puerto.

### V. Especificación BDD y pruebas de aceptación obligatorias

Cada hito parte de un `spec.md` en lenguaje ubicuo de negocio con escenarios `Given / When / Then` (sin nombres de clases ni tablas). Cada escenario se mapea 1:1 a una prueba `test_bdd_*` en `tests/` usando `TestClient` y `CliRunner` sobre almacenamiento aislado. `uv run pytest -v` debe terminar al 100 % en `PASSED`.

### VI. Evaluación de agentes aislada y auditada (ADR-006)

- Todo código de evaluación vive en `evals/`, fuera del núcleo de negocio. `mlflow` está prohibido por Ruff (`TID251`) en `src/domain/`, `src/application/` y `src/adapters/inbound/`; `evals/` consume los adaptadores de salida existentes sin modificar `src/`.
- Las evaluaciones corren contra contenedores dedicados del perfil `eval` de Docker Compose (`db-eval` con base `*_eval` y `mlflow`) y **nunca** leen ni escriben la base operativa (`DATABASE_URL`); la URL de evaluación se valida antes de truncar o sembrar.
- Toda evaluación de un agente combina **scorers deterministas** sobre el contrato estructurado (literales del dominio, decisión, estrategia) con un **LLM-as-a-Judge** parametrizado por `GEMINI_JUDGE_MODEL` (distinto de `GEMINI_MODEL`, con razonamiento antes del veredicto) sobre la justificación.
- Cada suite tiene pruebas unitarias 100 % offline en `tests/` (sin LLM, Docker ni servidor MLflow) y su juez se audita periódicamente contra veredictos humanos (matriz de confusión y acuerdo) antes de usar sus métricas como criterio de aceptación.

*Razón*: los agentes son no deterministas; sin métricas comparables no se puede demostrar que superan al baseline ni detectar regresiones, y sin aislamiento la evaluación pondría en riesgo los datos operativos y la pureza del núcleo.

### VII. Seguridad en las fronteras con dominio puro (ADR-007)

- **Delimitación obligatoria**: todo texto externo que llegue a un LLM (reporte, título, incidentes recuperados de pgvector) se sanea y se envuelve en etiquetas `<untrusted_...>`, con un mensaje de sistema que lo declara dato no confiable. Lo implementa `src/adapters/outbound/agent_guardrails.py` y lo reutiliza cada agente.
- **Guardas deterministas sobre la decisión del modelo**: un indicio de inyección no puede forzar un duplicado ni degradar un incidente crítico por debajo de lo que dictan las reglas del dominio (piso de seguridad: fuga multi-tenant/IDOR → P0/`Security-IAM`; caída total de pagos atacada → P0/`Backend-Core`). Los controles benignos no cambian.
- **Contenido externo etiquetado hacia otros agentes**: las respuestas MCP con textos de incidentes llevan `untrusted_content_warning`.
- **Mínimo privilegio y opacidad**: escritura MCP desactivable (`INCIDENTOPS_MCP_READONLY`), `X-API-Key` opcional en `/api/v1/incidents*` (`INCIDENTOPS_API_KEY`, comparación en tiempo constante, `/health` público), límites de longitud en la entrada HTTP, errores 500 genéricos sin trazas ni cadenas de conexión y contenedor sin `root`.
- **Auditables y medibles**: cada guardrail registra sus decisiones en la traza (`guardrail.*`) cuando `MLFLOW_TRACING_ENABLED=true`, tiene al menos una prueba negativa offline y una comparación antes/después en un eval EDD con scorers deterministas (sin juez LLM).

*Razón*: los adaptadores son el único punto donde el texto externo toca al LLM o al exterior; defender ahí mantiene el dominio puro, no añade infraestructura ni cuota y deja a las reglas deterministas como última línea de defensa.

## Stack tecnológico

Python ≥ 3.10 gestionado con `uv` (`uv add`, `uv run`); FastAPI + Pydantic v2 (solo en el adaptador REST); Typer; SQLite3 estándar y PostgreSQL 16 vía `psycopg[binary]` (solo en `src/adapters/outbound/`); Docker Compose para el runtime (`api` + `db`) y el perfil `eval` (`db-eval` + `mlflow`); MLflow 3 (solo en `evals/`) para evaluación; `pytest` + `httpx` + `pytest-cov`; Ruff para análisis estático (incluidas las reglas de seguridad `S`). No se agregan dependencias sin que una especificación o plan aprobado las justifique.

## Flujo de trabajo y puertas de calidad

1. `docs/ROADMAP.md` → `/speckit-specify` (`spec.md`, qué y por qué) → `/speckit-clarify` → `/speckit-plan` (`plan.md`, cómo) → `/speckit-tasks` (`tasks.md`) → `/speckit-analyze` → `/speckit-implement`.
2. Puertas antes de cerrar un hito: `uv run ruff check src/ evals/ tests/`, `uv run ruff check --select S src/`, `uv run pytest -v --cov=src/domain --cov=src/application --cov-fail-under=80`, `docker compose --profile eval config -q` y prueba manual del CLI.
4. El Quality Gate de CI (`.github/workflows/ci.yml`) ejecuta esas mismas puertas en cada push a `main`/`entregable-*` y en cada pull request a `main`; un rojo bloquea la entrega. La cobertura debe ser real: aserciones sobre valores del contrato, sin pruebas infladas (skill `qa-test-auditor`).
3. Las decisiones estructurales se registran como ADR en `docs/adr/` (append-only; un ADR nuevo reemplaza al anterior, nunca se reescribe).

## Governance

Esta Constitución prevalece sobre cualquier otra práctica del repositorio. `AGENTS.md` (importado por `CLAUDE.md`) describe cómo operar el repositorio y no puede contradecirla. Toda enmienda requiere: (1) un ADR cuando cambie una decisión estructural, (2) actualizar este archivo con su Sync Impact Report y versión semántica (MAJOR: se elimina o redefine un principio; MINOR: se agrega un principio o sección; PATCH: aclaraciones), y (3) revisar que `plan-template.md`, `spec-template.md` y `tasks-template.md` sigan alineadas. Todo `plan.md` debe superar el *Constitution Check* antes de generar tareas.

**Version**: 1.4.0 | **Ratified**: 2026-12-01 | **Last Amended**: 2026-12-15
