# ADR-006: Plataforma de evaluación de agentes con MLflow 3 autohospedado

- **Estado**: Aceptado
- **Fecha**: 2026-12-10
- **Autor(es)**: Jaider Andrés Pinto Pinto (redactado con la skill `adr-writer` en Claude Code)
- **Reemplaza a**: ninguno (complementa ADR-003, ADR-004 y ADR-005)

---

## 1. Contexto y Problema

Desde ADR-005 IncidentOps tiene dos agentes LangGraph (triaje y deduplicación) que dependen de un LLM no determinista y de recuperación vectorial con pgvector. Las pruebas unitarias con dobles (Constitución §V) verifican el cableado del grafo y el fallback, pero no la **calidad real** del sistema completo (embeddings + prompt + modelo), ni permiten comparar de forma objetiva el agente frente a las reglas deterministas que siguen siendo su respaldo. Hace falta una plataforma de evaluación que registre corridas, métricas, trazas y veredictos de jueces LLM, y que permita compararlas lado a lado.

Fuerzas y restricciones vigentes:

- **Hexagonal estricta (ADR-003, Constitución §II)**: ninguna librería de evaluación puede entrar en `src/domain/`, `src/application/` ni en los adaptadores primarios; las fronteras se verifican con Ruff (`TID251`).
- **Runtime en contenedores (ADR-004)**: el entorno local ya se orquesta con Docker Compose (`api` + `db`); la plataforma debe convivir con él sin cambiar el arranque normal y sin tocar los datos de la base operativa `db`.
- **Proyecto académico y de desarrollo local**: sin licencias pagas, sin cuentas externas obligatorias y con bajo consumo de RAM en portátiles.
- **Proveedor de LLM vigente**: Gemini (Google AI Studio, plan gratuito) mediante `GEMINI_API_KEY`; el juez debe poder usar otro modelo de Gemini.

---

## 2. Opciones Consideradas

1. **Opción A — MLflow 3 autohospedado** (`ghcr.io/mlflow/mlflow`, un contenedor sobre volumen SQLite bajo `profiles: ["eval"]`, junto a una base pgvector dedicada `db-eval`):
   - *Ventajas*: Apache 2.0 sin funciones de autohospedaje bloqueadas; un solo contenedor liviano; SDK unificado (`mlflow.genai.evaluate()`, scorers de código y jueces con `make_judge`) que habla con Gemini de forma nativa (`gemini:/<modelo>`); UI local para comparar corridas y trazas; sin cuentas externas.
   - *Desventajas*: API GenAI joven que cambia entre versiones menores (p. ej. agregaciones de jueces); integración con LangGraph menos profunda que la del ecosistema LangChain; un servicio más que mantener en Compose.
2. **Opción B — LangSmith** (con `openevals`/`agentevals` como librerías locales de scorers y trayectorias):
   - *Ventajas*: estándar nativo de LangChain/LangGraph; trazas y evaluación de trayectorias muy completas; SDKs de scorers con licencia MIT.
   - *Desventajas*: el plan gratuito (Developer) es solo en la nube, lo que obliga a enviar reportes de incidentes a un tercero y a tener cuenta; el autohospedaje es un complemento *Enterprise* pago que exige Kubernetes/Helm.
3. **Opción C — Arize Phoenix** (un contenedor basado en OpenTelemetry/OpenInference, SQLite o PostgreSQL):
   - *Ventajas*: despliegue liviano; trazabilidad estándar OpenTelemetry; datasets y experimentos en UI.
   - *Desventajas*: Elastic License 2.0 (source-available, no OSI); el SDK se reparte en varios paquetes (`phoenix-client`, `phoenix-evals`, `openinference-*`) que hay que versionar juntos.
4. **Opción D — Langfuse autohospedado**:
   - *Ventajas*: núcleo MIT; UI muy completa (datasets, experimentos, gestión de prompts y LLM-as-a-Judge) parecida a LangSmith.
   - *Desventajas*: su Docker Compose despliega 6–7 contenedores (web, worker, PostgreSQL, ClickHouse, Redis, MinIO) con alto consumo de RAM para un portátil; funciones empresariales en `ee/` con licencia comercial.

---

## 3. Decisión Arquitectónica

Se elige la **Opción A: MLflow 3 autohospedado**. Es la única que cumple a la vez las tres restricciones duras del contexto: es 100 % open source sin funciones de autohospedaje bloqueadas (descarta B), se despliega como **un** contenedor liviano que encaja en el Compose existente de ADR-004 (descarta D) y ofrece en un solo SDK los dos tipos de grader que necesitamos, scorers deterministas y jueces LLM sobre Gemini, sin paquetes puente (ventaja frente a C).

La evaluación se aísla en tres fronteras:

- **Código**: todo vive en `evals/`, fuera de `src/`; `mlflow` queda prohibido por Ruff (`TID251`) en dominio, aplicación y adaptadores primarios. `evals/` consume los adaptadores de salida existentes como cualquier otro cliente.
- **Datos**: las corridas escriben solo en `db-eval` (base `*_eval`, puerto propio, volumen propio); nunca en la base operativa `db`.
- **Runtime**: `db-eval` y `mlflow` solo arrancan con el perfil `eval`; `docker compose up` sigue levantando únicamente `api` + `db`.

```mermaid
flowchart LR
  subgraph SRC[src/ — núcleo hexagonal]
    direction TB
    IN[adapters/inbound<br/>REST · CLI · MCP]
    APP[application<br/>IncidentService · puertos]
    DOM[domain<br/>reglas puras]
    OUT[adapters/outbound<br/>repositorios · pgvector · agentes LangGraph]
    IN --> APP --> DOM
    OUT -. implementa puertos .-> APP
  end
  subgraph EVALS[evals/ — fuera del núcleo]
    SUITE[datasets · scorers · jueces · runners]
  end
  subgraph DEFAULT[Compose: perfil por defecto]
    API[(api)]
    DB[(db :5432<br/>base operativa)]
  end
  subgraph EVALPROFILE[Compose: perfil eval]
    DBE[(db-eval :5433<br/>pgvector *_eval)]
    MLF[(mlflow :5000<br/>tracking + UI)]
  end
  SUITE --> OUT
  SUITE --> DBE
  SUITE --> MLF
  API --> DB
  OUT -. operación normal .-> DB
```

---

## 4. Consecuencias y Trade-offs

- **Positivas**:
  - Comparación cuantitativa y reproducible entre baselines deterministas y agentes, con historial de corridas y trazas por caso en una UI local.
  - El núcleo hexagonal no cambia: la evaluación es un cliente más de los adaptadores de salida y Ruff impide que `mlflow` se filtre hacia el negocio.
  - Aislamiento físico de datos: una corrida puede truncar y resembrar `db-eval` sin riesgo para `db`.
  - Sin costos de licencia ni cuentas externas; los datos de incidentes no salen del equipo salvo las llamadas al LLM.
- **Negativas / Trade-offs**:
  - Nuevos servicios y volúmenes que mantener (`db-eval`, `mlflow`) y una dependencia pesada (`mlflow`) en el entorno de desarrollo.
  - Las corridas con juez consumen la cuota gratuita de Gemini (en el plan gratuito, del orden de decenas de solicitudes diarias para los modelos Flash), por lo que hay que dosificarlas y permitir corridas solo deterministas.
  - El juez LLM es probabilístico: sus métricas no son verdad absoluta y exigen calibración periódica contra veredictos humanos.
  - Acoplamiento a la API GenAI de MLflow 3, que aún evoluciona; un cambio de plataforma implicaría reescribir runners y scorers (no el núcleo).
