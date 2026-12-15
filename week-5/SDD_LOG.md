# Bitácora de Desarrollo Guiado por Especificaciones — Semana 2 (`SDD_LOG.md`)

**Estudiante(s)**: `Jaider Andrés Pinto Pinto`

**Fecha**: `2026-12-01`

**Modelos Utilizados en Claude Code (Plan/Razonamiento vs. Build/Implementación)**: Claude Code con **Claude Opus 5.5** tanto para clarify/plan/analyze como para implement.

> **Nota de herramienta.** Se usó **Claude Code** en lugar de OpenCode (decisión tomada en la práctica guiada, ver `docs/practica-semana2.md`). Por eso, donde la guía dice `.opencode/commands/speckit.*.md` o `.opencode/skills/<nombre>/SKILL.md`, este repositorio usa `.claude/skills/speckit-*/SKILL.md` (comandos `/speckit-*`) y `.claude/skills/<nombre>/SKILL.md`. La tercera skill quedó en `.claude/skills/adr-writer/SKILL.md`.

---

## 1. Elicitación con `/speckit-clarify` y Auditoría con `/speckit-analyze`

### 1.1 Feature `003-incident-lifecycle-sla`

- **Ambigüedades y casos borde detectados con `/speckit-clarify`** (sesión completa en `specs/003-incident-lifecycle-sla/spec.md`, sección *Clarifications*):
  1. **"Equivalente abierto" no estaba definido.** La Constitución solo definía *activos* (`OPEN`, `IN_PROGRESS`). Se fijó que para duplicados cuenta todo lo no resuelto, incluido `ESCALATION_REQUIRED`: ignorar un incidente escalado abriría un segundo frente justo en el caso más grave. Esto obligó a crear `OPEN_STATUSES` aparte de `ACTIVE_STATUSES`.
  2. **Registrar dos veces el mismo identificador.** Sin esta regla, un reintento del cliente se reportaba como duplicado de sí mismo. Se acordó un upsert idempotente que excluye el propio ID.
  3. **Fechas con y sin zona horaria.** El Hito 002 rechazaba `reference_time` con zona; el 003 pide normalizar. Se decidió convertir las fechas con zona a hora local de Operaciones (UTC−05:00, offset fijo para no depender de `tzdata` en Windows) en lugar de UTC, porque el horario hábil L–V 08:00–18:00 es local: normalizar a UTC habría corrido la ventana 5 horas.
  4. **Errores de auditoría.** Inexistente → `404` y `reference_time` anterior a la creación → `422`, ambos con código `1` en la CLI. Antes no había un error "no encontrado" en la capa de aplicación; se agregó `IncidentNotFoundError`.
  5. **Valores por defecto deterministas.** `INC-<HEX8>` y "ahora" introducen aleatoriedad y reloj. Para no violar el principio I, el reloj y el generador de IDs se inyectan en `IncidentService` y las pruebas los fijan.
- **Hallazgos o validaciones de `/speckit-analyze` antes de implementar** (reporte completo en `docs/speckit-analyze-003.md`). Esta vez sí se corrió **antes** de `/speckit-implement`: 0 CRITICAL, 0 HIGH, 3 MEDIUM y 2 LOW. Lo más útil fueron dos huecos de cobertura: FR-003 (valores por defecto) y FR-008 (fechas con zona) tenían tarea de código pero ninguna prueba, y el estado inválido no tenía prueba. También detectó una inconsistencia entre hitos: H002 rechaza fechas con zona y H003 las normaliza. Se agregó la tarea T017 con 5 pruebas antes de escribir código, se documentó la diferencia con H002 en *Assumptions* y la terminología "abierto vs. activo" se llevó a la enmienda de la Constitución.

### 1.2 Feature `004-postgres-container-runtime`

- **Ambigüedades y RNF aclarados antes de diseñar PostgreSQL/Compose** (sesión en `specs/004-postgres-container-runtime/spec.md`):
  1. **Arranque con la base caída.** Si el adaptador se conectaba en el constructor, el contenedor `api` moría en bucle mientras `db` arrancaba y `/health` nunca podía responder `503`. Se acordó conexión perezosa con reconexión automática.
  2. **Tiempo máximo del chequeo (RNF-003).** Sin límite, un `SELECT 1` contra una base colgada deja colgados los healthchecks del orquestador. Se fijó un `connect_timeout` de 3 s.
  3. **Esquemas de `DATABASE_URL`.** Se aceptan `postgresql://` y `postgres://` (los dos que usan los proveedores), `sqlite:///` o ausencia → SQLite en memoria, y cualquier otro esquema es error de configuración al arrancar, no un fallback silencioso.
  4. **Credenciales y durabilidad (RNF-004/005).** Credenciales solo por variables de entorno (valores de desarrollo en Compose, ninguno en el código) y volumen `pgdata` para que `docker compose down` no borre los datos.
  5. **Pruebas sin Docker (RNF-002).** La suite debe correr sin daemon. Por eso la paridad real con PostgreSQL quedó en una prueba de contrato opcional (`TEST_POSTGRES_URL`). El `/speckit-analyze` del hito (`docs/speckit-analyze-004.md`) la pidió como remediación, porque `isinstance` solo verificaba la forma del puerto y no su comportamiento.

---

## 2. Comparación Crítica: SDD Manual (Iteración 1) vs. GitHub Spec Kit (Iteración 2 y Retos)

| Dimensión Comparada | SDD Manual (Iteración 1: `001`) | GitHub Spec Kit (Iteración 2 y Retos: `002`–`004`) |
| :--- | :--- | :--- |
| **Separación *QUÉ* vs. *CÓMO* vs. *TAREAS*** | Un solo archivo (`specs/001-triage-endpoint-manual.md`) mezcla escenarios de negocio, rutas HTTP y códigos. El plan y las tareas solo existieron en el chat. | Archivos separados y versionados: `spec.md` (qué), `plan.md` + `research.md` + `data-model.md` + `contracts/` (cómo) y `tasks.md` (pasos con IDs). Se puede retomar en otra sesión. |
| **Gestión de ambigüedades (`/speckit-clarify`)** | Dependía de acordarse de preguntar; las decisiones quedaron implícitas en el código. | Taxonomía fija y máximo 5 preguntas con recomendación; las respuestas quedan en *Clarifications* con fecha. En 003 salieron cosas que no habría visto escribiendo código (zona horaria vs. horario hábil, upsert vs. duplicado). |
| **Consistencia contra la Constitución (`/speckit-analyze`)** | No existía. `pytest` era la única red, y actúa después del código. | Revisión de solo lectura entre spec, plan, tasks y Constitución antes de implementar. Encontró huecos de prueba en 003 y 004 y una inconsistencia entre hitos. Con la Constitución v1.0.1, `psycopg` habría sido CRITICAL. |
| **Riesgo de verbosidad / exceso de Markdown** | Bajo: una página por spec. | Alto: 8–9 archivos por hito, muchos con información repetida (el *Constitution Check* repite la Constitución; `quickstart.md` repite los contratos). Se mitigó con plantillas recortadas y tareas cortas. |

- **Análisis basado en MartinFowler.com (Birgitta Böckeler)**:
  1. **Nivel.** IncidentOps está en **Spec-first con rasgos de Spec-anchored**. Las specs se escriben antes del código y se mantienen después (cada escenario tiene su `test_bdd_*`, y `tasks.md` queda marcado), así que no son desechables. Pero no es *Spec-as-source*: el código se edita a mano o con el agente, y nadie regenera `src/` a partir de `spec.md`. Si la spec y el código divergen, son las pruebas BDD, y no la spec, las que lo detectan.
  2. **Evitar "montañas de Markdown".** (a) `docs/ROADMAP.md` es una tabla de 4 filas en lenguaje de negocio, así que cada `/speckit-specify` arranca acotado. (b) En `clarify` solo se aceptaron preguntas que cambian pruebas o arquitectura, y en `plan` se pidió no crear archivos nuevos en `src/` si no hacía falta (003 no creó ninguno). (c) `tasks.md` se mantuvo en 17 tareas por hito, una línea cada una. (d) No aprobé la spec por leerla: cada escenario tiene una prueba determinista con fechas fijas (`2026-11-06T17:00` → `2026-11-09T09:00` = 120 min), y el reporte de `analyze` se usó como lista de chequeo para buscar requisitos sin prueba, no para releer todo. En la práctica guiada el Hito 002 se implementó antes de correr `/speckit-analyze`, así que el análisis solo pudo confirmar a posteriori. En el taller se corrió antes de `/speckit-implement` y los huecos se cerraron en `tasks.md`, no en el código.

---

## 3. *Commands* vs. *Agent Skills*, Arquitectura Hexagonal, ADRs y Uso de *Reasoning*

- **Diferencia entre *Commands* (`/speckit-*`) y *Agent Skills* (`hexagonal-architecture`, `bdd-acceptance`, `adr-writer`)**: en Claude Code ambos viven como `SKILL.md`, pero se activan distinto. Los `/speckit-*` los **invoca el humano** en un orden fijo y cada uno produce un artefacto (spec, plan, tasks, reporte). Las skills de proyecto las **elige el agente**: al iniciar solo se carga su `name` y `description`, y el cuerpo entra al contexto cuando la tarea coincide (*progressive disclosure*). Por ejemplo, `adr-writer` entra al redactar `docs/adr/004-…` y `hexagonal-architecture` al tocar `src/`.

  El orden causal **ADR → Constitución → Hito** importa porque `/speckit-plan` y `/speckit-analyze` juzgan contra la Constitución. Si se hubiera especificado el Hito 004 con la Constitución v1.0.1 ("solo SQLite3"), el *Constitution Check* habría fallado o, peor, el agente habría "arreglado" la Constitución sin justificar la decisión. Primero se registró el porqué (ADR-004, que reemplaza parcialmente ADR-001), luego se enmendó la regla (v1.1.0, principio IV), y solo entonces la spec pudo apoyarse en ambas. En clase pasó lo mismo con ADR-003 antes de `docs/constitution.md`.
- **Valor de la Arquitectura Hexagonal**: el Hito 004 agregó un motor de base de datos completo sin tocar `src/domain/` ni las reglas de `IncidentService`. Solo se agregó `postgres_repository.py`, una rama en `factory.py` y un método `check_health()`. FastAPI y Typer ya llamaban a los mismos casos de uso (`create_incident`, `evaluate_incident_sla`, `check_health`), así que la paridad REST/CLI salió gratis y se comprobó comparando JSON. `IncidentRepositoryPort` permitió escribir una sola prueba de contrato y correrla contra ambos motores. Ruff (`TID251`) impide que `psycopg` se filtre a `domain`, `application` o `inbound`. Un futuro adaptador MCP sería otro adaptador primario sobre `IncidentService`, sin duplicar el triaje ni el SLA.
- **Uso intencional de *Reasoning / Extended Thinking* en Claude Code**: el razonamiento extendido aportó más en `/speckit-clarify` (detectar que normalizar a UTC rompe el horario hábil, o que `ESCALATION_REQUIRED` debe contar como abierto), en `/speckit-plan` (conexión perezosa para que `/health` pueda dar `503`) y en `/speckit-analyze` (cruzar requisitos con tareas y ver que el FR-005 de la spec 004 (mismas operaciones en ambos motores) solo se verificaba por forma). En `/speckit-implement` las tareas ya eran pequeñas y verificables con `ruff` y `pytest`, así que un modelo rápido basta: el criterio de terminado lo da la suite, no el modelo.

---

## 4. Evidencia de Verificación Determinista

> Ejecutado el 2026-12-01 sobre `week-2/starter-project` (Linux, `uv` 0.11.32, Python 3.13 en local; Docker Engine 29.9 y Compose v5.7).

- **Análisis estático de fronteras hexagonales (`uv run ruff check src/`)**:

```text
$ uv run ruff check src/
All checks passed!
```

- **Salida completa de `uv run pytest -v`** (con `TEST_POSTGRES_URL` apuntando al contenedor `db`, para que la prueba de contrato también corra contra PostgreSQL real; sin esa variable el resultado es `38 passed, 1 skipped`, y el omitido es esa variante):

```text
$ uv run pytest -v
============================= test session starts ==============================
platform linux -- Python 3.13.18, pytest-9.2.0, pluggy-1.7.0 -- ./.venv/bin/python
cachedir: .pytest_cache
rootdir: .
configfile: pyproject.toml
testpaths: tests
plugins: anyio-4.16.0
collecting ... collected 39 items

tests/test_spec_001_triage.py::test_bdd_escenario_1_caida_http_502_en_pasarela_de_pagos_es_p0 PASSED [  2%]
tests/test_spec_001_triage.py::test_bdd_escenario_2_cuenta_bloqueada_con_hoy_es_p2_sin_falso_p0 PASSED [  5%]
tests/test_spec_001_triage.py::test_bdd_escenario_3_entradas_vacias_se_rechazan_con_422[payload0] PASSED [  7%]
tests/test_spec_001_triage.py::test_bdd_escenario_3_entradas_vacias_se_rechazan_con_422[payload1] PASSED [ 10%]
tests/test_spec_001_triage.py::test_bdd_escenario_3_entradas_vacias_se_rechazan_con_422[payload2] PASSED [ 12%]
tests/test_spec_001_triage.py::test_bdd_escenario_4_paridad_cli_devuelve_el_mismo_triaje_en_json PASSED [ 15%]
tests/test_spec_001_triage.py::test_bdd_escenario_4b_cli_con_entrada_vacia_termina_con_codigo_1 PASSED [ 17%]
tests/test_spec_002_summary.py::test_bdd_escenario_1_resumen_global_excluye_resueltos PASSED [ 20%]
tests/test_spec_002_summary.py::test_bdd_escenario_2_resumen_filtrado_por_componente PASSED [ 23%]
tests/test_spec_002_summary.py::test_bdd_escenario_3_sin_incidentes_activos_devuelve_resumen_vacio PASSED [ 25%]
tests/test_spec_002_summary.py::test_bdd_escenario_4_paridad_cli_summary PASSED [ 28%]
tests/test_spec_002_summary.py::test_bdd_escenario_4b_cli_rechaza_reference_time_invalido PASSED [ 30%]
tests/test_spec_002_summary.py::test_bdd_api_rechaza_componente_vacio_con_422 PASSED [ 33%]
tests/test_spec_002_summary.py::test_sqlite_repository_cumple_incident_repository_port PASSED [ 35%]
tests/test_spec_002_summary.py::test_sqlite_repository_find_open_duplicates_ignora_resueltos PASSED [ 38%]
tests/test_spec_002_summary.py::test_bdd_borde_reference_time_con_zona_horaria_se_rechaza PASSED [ 41%]
tests/test_spec_002_summary.py::test_bdd_borde_reference_time_anterior_a_la_creacion_se_rechaza PASSED [ 43%]
tests/test_spec_002_summary.py::test_bdd_borde_cli_componente_vacio_termina_con_codigo_1 PASSED [ 46%]
tests/test_spec_002_summary.py::test_rendimiento_consulta_filtrada_sobre_10000_incidentes PASSED [ 48%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_1_registro_inicial_sin_duplicados PASSED [ 51%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_2_duplicado_abierto_ignora_resueltos PASSED [ 53%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_3_auditoria_sla_horario_habil PASSED [ 56%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_4_sla_inexistente_404_y_anterior_422 PASSED [ 58%]
tests/test_spec_003_lifecycle_sla.py::test_bdd_escenario_5_paridad_cli_create_y_sla PASSED [ 61%]
tests/test_spec_003_lifecycle_sla.py::test_valores_por_defecto_id_generado_fecha_del_reloj_y_estado_open PASSED [ 64%]
tests/test_spec_003_lifecycle_sla.py::test_fechas_con_zona_horaria_se_normalizan_a_hora_local PASSED [ 66%]
tests/test_spec_003_lifecycle_sla.py::test_escalation_required_cuenta_como_abierto_para_duplicados PASSED [ 69%]
tests/test_spec_003_lifecycle_sla.py::test_registro_invalido_devuelve_422[payload0] PASSED [ 71%]
tests/test_spec_003_lifecycle_sla.py::test_registro_invalido_devuelve_422[payload1] PASSED [ 74%]
tests/test_spec_003_lifecycle_sla.py::test_registro_invalido_devuelve_422[payload2] PASSED [ 76%]
tests/test_spec_003_lifecycle_sla.py::test_registro_invalido_devuelve_422[payload3] PASSED [ 79%]
tests/test_spec_003_lifecycle_sla.py::test_estado_invalido_en_cli_termina_con_codigo_1 PASSED [ 82%]
tests/test_spec_004_runtime_health.py::test_bdd_escenario_1_health_operativo_api_y_cli PASSED [ 84%]
tests/test_spec_004_runtime_health.py::test_bdd_escenario_2_health_503_si_la_base_no_responde PASSED [ 87%]
tests/test_spec_004_runtime_health.py::test_bdd_escenario_3_seleccion_transparente_por_database_url PASSED [ 89%]
tests/test_spec_004_runtime_health.py::test_bdd_escenario_4_orquestacion_api_y_db PASSED [ 92%]
tests/test_spec_004_runtime_health.py::test_health_con_postgres_inalcanzable_responde_503_en_tiempo_acotado PASSED [ 94%]
tests/test_spec_004_runtime_health.py::test_contrato_del_puerto_es_igual_en_ambos_motores[sqlite] PASSED [ 97%]
tests/test_spec_004_runtime_health.py::test_contrato_del_puerto_es_igual_en_ambos_motores[postgres] PASSED [100%]

=============================== warnings summary ===============================
.venv/lib/python3.13/site-packages/fastapi/testclient.py:1
  ./.venv/lib/python3.13/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================== 39 passed, 1 warning in 0.91s =========================
```

- **Evidencia de CLI Typer y containerización (`docker compose config` / `docker compose up --build`)**:

```text
$ export DATABASE_URL=sqlite:///incidentops.db   # PowerShell: $env:DATABASE_URL = "sqlite:///incidentops.db"
$ uv run python -m src.adapters.inbound.cli health
{
  "status": "ok",
  "database": "connected"
}
(exit 0)

$ uv run python -m src.adapters.inbound.cli create --incident-id INC-3003 --title "Reportes lentos" --raw-text "El dashboard de reportes históricos tarda cerca de 4.5 segundos en cargar cuando un cliente tiene más de 10,000 órdenes registradas." --created-at 2026-11-06T17:00:00
{
  "incident_id": "INC-3003",
  "title": "Reportes lentos",
  "status": "OPEN",
  "created_at": "2026-11-06T17:00:00",
  "severity": "P2",
  "component": "reporting-api",
  "recommended_team": "Backend-Core",
  "duplicate_group_key": "reporting-api:slow-large-dataset-query",
  "rationale": "Degradación moderada del rendimiento. La operación continúa funcionando, pero presenta tiempos de respuesta elevados.",
  "is_duplicate": false,
  "duplicate_of": []
}

$ uv run python -m src.adapters.inbound.cli create --incident-id INC-3004 --title "Reportes lentos otra vez" --raw-text "(mismo reporte)"
  "incident_id": "INC-3004",
  "is_duplicate": true,
  "duplicate_of": [
    "INC-3003"
  ]

$ uv run python -m src.adapters.inbound.cli sla --incident-id INC-3003 --reference-time 2026-11-09T09:00:00
{
  "incident_id": "INC-3003",
  "severity": "P2",
  "elapsed_minutes": 120,
  "allowed_minutes": 480,
  "remaining_minutes": 360,
  "is_breached": false,
  "requires_escalation": false
}

$ uv run python -m src.adapters.inbound.cli sla --incident-id INC-9999
Error: No existe el incidente 'INC-9999'.
(exit 1)

$ uv run python -m src.adapters.inbound.cli summary --reference-time 2026-11-09T09:00:00
{
  "total_active": 2,
  "breached_count": 0,
  "incidents": [
    {
      "incident_id": "INC-3003",
      "title": "Reportes lentos",
      "component": "reporting-api",
      "severity": "P2",
      "status": "OPEN",
      "elapsed_minutes": 120,
      "is_breached": false,
      "requires_escalation": false
    },

$ DATABASE_URL=postgresql://incidentops:incidentops@127.0.0.1:1/incidentops uv run python -m src.adapters.inbound.cli health
{
  "status": "error",
  "database": "unavailable"
}
(exit 1)
```

```text
$ docker compose config -q && echo "Compose OK"
Compose OK

$ docker compose up --build -d
 Container incidentops-db-1 Started
 Container incidentops-db-1 Waiting
 Container incidentops-db-1 Healthy
 Container incidentops-api-1 Starting
 Container incidentops-api-1 Started

$ docker compose ps
NAME                IMAGE                    COMMAND                  SERVICE   CREATED          STATUS                    PORTS
incidentops-api-1   incidentops-api:latest   "uvicorn src.adapter…"   api       24 seconds ago   Up 19 seconds (healthy)   0.0.0.0:8000->8000/tcp
incidentops-db-1    postgres:16-alpine       "docker-entrypoint.s…"   db        25 seconds ago   Up 24 seconds (healthy)   5432/tcp

$ curl -s -i http://localhost:8000/health
HTTP/1.1 200 OK
server: uvicorn
content-length: 38
content-type: application/json

{"status":"ok","database":"connected"}

$ curl -s -X POST http://localhost:8000/api/v1/incidents -H "Content-Type: application/json" -d {... INC-4001 P2 reporting-api viernes 17:00 ...}
{"incident_id":"INC-4001","title":"Reportes lentos","status":"OPEN","created_at":"2026-11-06T17:00:00","severity":"P2","component":"reporting-api","recommended_team":"Backend-Core","duplicate_group_key":"reporting-api:slow-large-dataset-query","rationale":"Degradación moderada del rendimiento. La operación continúa funcionando, pero presenta tiempos de respuesta elevados.","is_duplicate":false,"duplicate_of":[]}
HTTP 201

$ curl -s -X POST ... (reporte equivalente INC-4002)
{"incident_id":"INC-4002","title":"Reportes lentos otra vez","status":"OPEN","created_at":"2026-11-06T17:30:00","severity":"P2","component":"reporting-api","recommended_team":"Backend-Core","duplicate_group_key":"reporting-api:slow-large-dataset-query","rationale":"Degradación moderada del rendimiento. La operación continúa funcionando, pero presenta tiempos de respuesta elevados.","is_duplicate":true,"duplicate_of":["INC-4001"]}
HTTP 201

$ curl -s "http://localhost:8000/api/v1/incidents/INC-4001/sla?reference_time=2026-11-09T09:00:00"
{"incident_id":"INC-4001","severity":"P2","elapsed_minutes":120,"allowed_minutes":480,"remaining_minutes":360,"is_breached":false,"requires_escalation":false}
HTTP 200

$ docker compose exec api python -m src.adapters.inbound.cli health
{
  "status": "ok",
  "database": "connected"
}
exit=0

$ docker compose exec api python -m src.adapters.inbound.cli sla --incident-id INC-4001 --reference-time 2026-11-09T09:00:00
{
  "incident_id": "INC-4001",
  "severity": "P2",
  "elapsed_minutes": 120,
  "allowed_minutes": 480,
  "remaining_minutes": 360,
  "is_breached": false,
  "requires_escalation": false
}
exit=0

--- Caso borde: la base cae y vuelve sin reiniciar api ---
$ docker compose stop db
 Container incidentops-db-1 Stopping 
 Container incidentops-db-1 Stopped 
$ curl -s -i http://localhost:8000/health
HTTP/1.1 503 Service Unavailable
server: uvicorn
content-length: 43
content-type: application/json

{"status":"error","database":"unavailable"}
$ docker compose start db
 Container incidentops-db-1 Starting 
 Container incidentops-db-1 Started 
$ curl -s -i http://localhost:8000/health
HTTP/1.1 200 OK
server: uvicorn
content-length: 38
content-type: application/json

{"status":"ok","database":"connected"}

--- Durabilidad: recrear contenedores conserva datos (volumen pgdata) ---
$ docker compose down && docker compose up -d
 Container incidentops-db-1 Removed 
 Network incidentops_default Removing 
 Network incidentops_default Removed 
 Container incidentops-api-1 Starting 
 Container incidentops-api-1 Started 
$ curl -s "http://localhost:8000/api/v1/incidents/INC-4001/sla?reference_time=2026-11-09T09:00:00"
{"incident_id":"INC-4001","severity":"P2","elapsed_minutes":120,"allowed_minutes":480,"remaining_minutes":360,"is_breached":false,"requires_escalation":false}
HTTP 200
```

> La imagen se construyó en un sandbox en la nube cuyo proxy intercepta TLS. Para que `pip install uv` llegara a PyPI hubo que agregar el certificado del proxy en una copia local del `Dockerfile`, que no se versiona. El `Dockerfile` del repositorio no lleva esas líneas y en una máquina normal construye tal cual.
