# ADR-003: Adopción de Arquitectura Hexagonal (Puertos y Adaptadores) para IncidentOps

- **Estado**: Aceptado
- **Fecha**: 2026-12-01
- **Autor(es)**: Jaider Andres Pinto Pinto

---

## 1. Contexto y Problema

Hasta la Semana 1, IncidentOps era un conjunto de módulos planos en `src/` (reglas de triaje, cálculo de SLA y un repositorio SQLite) ejecutados como scripts. El `docs/ROADMAP.md` exige ahora exponer las mismas reglas por **varias interfaces** (API web y terminal en H001–H002, y previsiblemente un servidor MCP para agentes) y **cambiar de motor de persistencia** más adelante (H004: base relacional dedicada en contenedores).

Hay que decidir la estructura de dependencias del sistema. La decisión es difícil de revertir porque fija qué capa conoce a cuál: si las reglas de negocio quedan acopladas a un framework web o a un driver de BD, cada nueva interfaz o motor obliga a duplicarlas o reescribirlas.

Restricciones vigentes: las reglas de triaje y SLA deben seguir siendo deterministas y verificables sin red ni base de datos; Python ≥ 3.10 con `uv`; SQLite3 estándar sin ORMs pesados (ADR-001).

---

## 2. Opciones Consideradas

1. **Opción A — Arquitectura en capas tradicional acoplada a FastAPI/SQLite**: rutas FastAPI que llaman a servicios que usan directamente `sqlite3`; modelos Pydantic compartidos en todas las capas.
   - *Ventajas*: menos archivos y menos indirección; arranque rápido para un único cliente web.
   - *Desventajas*: las reglas de negocio importan FastAPI/Pydantic/`sqlite3`; la CLI y un futuro MCP tendrían que reimplementar validaciones o importar el framework web; cambiar de motor (H004) toca servicios y reglas; las pruebas del dominio necesitan HTTP o BD.
2. **Opción B — Arquitectura Hexagonal (Puertos y Adaptadores)**: núcleo puro en `src/domain/`; casos de uso compartidos (`IncidentService`) y puertos secundarios definidos con `typing.Protocol` en `src/application/`; adaptadores primarios (REST, CLI, futuro MCP) en `src/adapters/inbound/` y secundarios (SQLite hoy, otro motor mañana) en `src/adapters/outbound/`.
   - *Ventajas*: una sola implementación de cada regla para todas las interfaces; el motor de BD se intercambia implementando el puerto; el dominio se prueba sin infraestructura; las fronteras se pueden verificar estáticamente.
   - *Desventajas*: más módulos e indirección; hay que mapear entre esquemas de transporte y entidades de dominio; exige disciplina (o herramientas) para no romper las fronteras.

---

## 3. Decisión Arquitectónica

Se adopta la **Opción B — Arquitectura Hexagonal**. El roadmap ya anticipa al menos tres adaptadores primarios y dos motores de persistencia; con la Opción A cada uno multiplicaría el costo de cambio, mientras que con la Opción B solo se agregan adaptadores. Las dependencias apuntan siempre hacia el núcleo:

```mermaid
flowchart LR
    subgraph inbound["src/adapters/inbound (primarios)"]
        REST["API REST (FastAPI)"]
        CLI["CLI (Typer)"]
        MCP["MCP (futuro)"]
    end
    subgraph application["src/application"]
        SVC["IncidentService (casos de uso)"]
        PORT["IncidentRepositoryPort (Protocol)"]
    end
    subgraph domain["src/domain (núcleo puro)"]
        DOM["modelos, triaje, SLA"]
    end
    subgraph outbound["src/adapters/outbound (secundarios)"]
        SQLITE["Repositorio SQLite"]
        OTHER["Otro motor (requiere ADR)"]
    end
    REST --> SVC
    CLI --> SVC
    MCP -.-> SVC
    SVC --> DOM
    SVC --> PORT
    SQLITE -. implementa .-> PORT
    OTHER -. implementa .-> PORT
    SQLITE --> DOM
```

---

## 4. Consecuencias y Trade-offs

- **Positivas**: paridad garantizada entre REST y CLI porque ambos invocan el mismo caso de uso; el dominio no depende de frameworks y se prueba en milisegundos; la migración de motor de H004 se limita a un nuevo adaptador secundario más su propio ADR; las fronteras son verificables con análisis estático (Ruff `TID251`/`TID252`).
- **Negativas / Trade-offs**: más archivos y mapeos entre esquemas Pydantic y entidades `dataclass`; el equipo debe respetar reglas de importación por capa (mitigado con configuración jerárquica de Ruff); los módulos heredados de la Semana 1 cambian de ruta (`src.<módulo>` → `src.domain.<módulo>`), lo que rompe los comandos antiguos.
