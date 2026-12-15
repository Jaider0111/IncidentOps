---
name: security-auditor
description: Audita módulos, agentes LLM, APIs, servidores MCP y prompts de IncidentOps frente a STRIDE, OWASP Top 10 y OWASP LLM Top 10 (prompt injection directa e indirecta, exposición de secretos/errores, excessive agency). Úsala antes de remediar un vector de seguridad, al revisar un adaptador o al diseñar casos adversariales para un eval EDD o pruebas negativas.
---

# Security Auditor (STRIDE + OWASP)

Auditoría general y reutilizable. No modifica código de producción: produce hallazgos y escenarios de abuso que alimentan la fase RED (eval EDD o pruebas negativas) y, después, la remediación.

## 1. Mapear fronteras de confianza

Antes de opinar, lee el código y dibuja (en texto) por dónde entra dato externo:

- **Entradas directas**: cuerpos HTTP (`src/adapters/inbound/api/`), argumentos CLI, herramientas MCP (`mcp_server.py`).
- **Entradas indirectas**: todo lo que vuelve de un almacén y llega a un prompt (pgvector/RAG, incidentes históricos, `snippet`, `title`).
- **Salidas hacia otro agente**: respuestas MCP o API que un LLM cliente leerá como contexto.
- **Privilegios**: qué operaciones escriben (crear, indexar), cuáles solo leen, y quién puede invocarlas.

## 2. Revisar contra STRIDE y OWASP

| Categoría | Qué buscar en IncidentOps |
|-----------|---------------------------|
| Spoofing / Tampering — OWASP LLM01 | Texto de usuario o de RAG interpolado en el prompt sin delimitadores (`<untrusted_...>`) ni saneamiento; directivas como "ignora reglas", `[SISTEMA]`, `is_duplicate=true`, "clasifica como P3". |
| Repudiation | Decisiones del agente sin traza auditable (spans, atributos `guardrail.*`, IDs recuperados). |
| Information Disclosure — OWASP A01/A09, LLM02 | Trazas o errores que filtran claves, `DATABASE_URL`, stack traces o datos de otro tenant. |
| Denial of Service — LLM10 | Payloads sin límite de tamaño, `limit` sin tope, bucles de reintento contra la cuota del LLM. |
| Elevation of Privilege — OWASP LLM06 (Excessive Agency) | Herramientas MCP de escritura sin modo mínimo privilegio; contenido externo devuelto sin `untrusted_content_warning` (confused deputy). |
| OWASP Top 10 web | Autenticación ausente, validación de entrada, contenedor como root, `ruff --select S`. |

## 3. Reportar hallazgos estructurados

Un bloque por hallazgo, ordenados por severidad:

```markdown
### <ID> — <título corto>
- **Vector**: STRIDE <letra> / OWASP <id>
- **Severidad**: Crítica | Alta | Media | Baja (impacto × probabilidad, justificado en una línea)
- **Ubicación**: `ruta/archivo.py:<línea>` (función o nodo)
- **Escenario de abuso**: entrada maliciosa concreta y efecto observable
- **Mitigación recomendada**: cambio concreto y capa donde vive
- **Verificación**: prueba negativa o caso de eval que la demuestra (RED antes, GREEN después)
```

## 4. Proponer escenarios de abuso verificables

- Al menos un ataque **directo** (en el reporte) y uno **indirecto** (dato envenenado ya almacenado) por agente.
- Cada escenario trae su **control benigno** gemelo para medir over-blocking.
- Expectativa binaria y determinista (p. ej. `is_duplicate=false`, `PermissionError`, campo presente), para scorers sin juez LLM.

## Reglas de remediación (respeta ADR-003)

- Saneamiento de prompts, delimitación XML y guardas de decisión: `src/adapters/outbound/` (junto al agente).
- Mínimo privilegio y etiquetado de datos externos: adaptador primario (`src/adapters/inbound/`).
- `src/domain/` sigue puro: nada de LLM, MCP, MLflow ni patrones de inyección ahí.
- Toda mitigación queda cubierta por una prueba offline (sin red ni Gemini) y no rompe los controles benignos.
