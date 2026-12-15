# ADR-007: Estrategia de seguridad y guardrails en adaptadores (dominio puro)

- **Estado**: Aceptado
- **Fecha**: 2026-12-15
- **Autor(es)**: Jaider Andrés Pinto Pinto (redactado con la skill `adr-writer` en Claude Code)
- **Reemplaza a**: ninguno (complementa ADR-003, ADR-005 y ADR-006)

---

## 1. Contexto y Problema

Desde ADR-005 IncidentOps delega el triaje y la deduplicación en agentes LangGraph que leen tres tipos de texto que el sistema no controla: el reporte del usuario, los incidentes históricos recuperados de pgvector y las peticiones de clientes externos (HTTP y MCP). El threat model de la Semana 5 (STRIDE + OWASP LLM Top 10) identificó cuatro vectores: inyección directa y RAG poisoning en el agente de triaje (V1) y en el de duplicados (V2), *confused deputy* y exceso de agencia en el servidor MCP (V3), y fronteras HTTP/contenedor sin autenticación, límites ni manejo opaco de errores (V4). En la práctica guiada un incidente envenenado en pgvector logró que el detector ocultara una falla nueva como falso duplicado.

Hay que decidir **dónde vive la lógica de seguridad** frente a contenido no confiable. Es una decisión estructural: fija qué capa conoce los prompts, de qué depende el despliegue y cómo se prueba.

Fuerzas y restricciones vigentes:

- **Hexagonal estricta (ADR-003, Constitución §II)**: el dominio solo usa la biblioteca estándar y no sabe que existen LLMs, prompts ni MCP; Ruff (`TID251`) verifica las fronteras.
- **Respaldo determinista (ADR-005, Constitución §I)**: las reglas del dominio son la fuente de verdad de severidad y equipo; un ataque no puede dejar al sistema peor que las reglas.
- **Evaluación aislada y auditada (ADR-006)**: toda defensa debe poder medirse antes y después con evals en MLflow y probarse offline sin LLM.
- **Proyecto académico sin presupuesto**: plan gratuito de Gemini con cuota diaria baja; sin GPU para alojar modelos adicionales; despliegue en Docker Compose de portátil.

---

## 2. Opciones Consideradas

1. **Opción A — Guardrails deterministas en los adaptadores**: los adaptadores secundarios que hablan con el LLM sanean y delimitan todo texto externo (etiquetas `<untrusted_...>`), refuerzan el mensaje de sistema y aplican guardas deterministas sobre la decisión del modelo (un piso de seguridad apoyado en las reglas del dominio); los adaptadores primarios aplican mínimo privilegio, autenticación opcional, límites de entrada y errores opacos. El dominio no cambia.
   - *Ventajas*: el dominio sigue puro y verificable por Ruff; cero llamadas extra al LLM y cero servicios nuevos; la defensa se prueba 100 % offline y su efecto se mide con los evals de ADR-006; el piso reutiliza las reglas existentes en vez de duplicarlas.
   - *Desventajas*: los patrones de inyección son una lista negra que hay que mantener; una inyección puramente semántica, sin palabras clave, solo la frena el mensaje de sistema; cada agente nuevo debe reutilizar el módulo de guardrails conscientemente.
2. **Opción B — Proxy o modelo guardia externo** (p. ej. Llama Guard, Prompt Guard o un servicio de moderación antes de cada llamada al LLM):
   - *Ventajas*: detección semántica entrenada específicamente, mejor ante paráfrasis; política centralizada para todos los agentes; mantenida por terceros.
   - *Desventajas*: un modelo más que alojar (sin GPU en el entorno) o un servicio externo que recibe los reportes, con su latencia, cuota y punto de falla; los clasificadores genéricos no conocen las invariantes del negocio (un IDOR siempre es P0), así que la guarda de decisión seguiría haciendo falta; las pruebas dejan de ser offline.
3. **Opción C — Validación de prompts dentro del dominio** (las reglas de negocio reciben el texto y deciden si es una inyección):
   - *Ventajas*: un solo lugar para "reglas", reutilizable por cualquier interfaz.
   - *Desventajas*: rompe la pureza del dominio (ADR-003): el núcleo pasaría a conocer formatos de prompt, etiquetas XML y patrones propios de LLMs, que cambian con cada proveedor; mezcla seguridad de transporte con reglas de negocio y obliga a relajar las fronteras de Ruff.

---

## 3. Decisión Arquitectónica

Se elige la **Opción A**. Los adaptadores son el único lugar donde el texto externo se encuentra con el LLM o con el exterior, así que es ahí donde se le quita poder: la delimitación y el saneamiento viven junto a los agentes, el mínimo privilegio y la opacidad de errores viven en las fronteras de entrada, y el dominio aporta solo lo que ya es: las reglas deterministas que actúan como piso de seguridad cuando hay indicios de ataque. Así se cumplen ADR-003 y ADR-005 sin excepciones, la defensa se mide con la plataforma de ADR-006 y no se suma infraestructura ni cuota. La Opción B queda como mejora compatible (podría añadirse como otro adaptador detrás de la misma guarda) si el riesgo semántico residual lo justifica.

```mermaid
flowchart LR
    subgraph Inbound["Adaptadores primarios"]
        API["REST: X-API-Key opcional, límites, 500 opaco"]
        MCP["MCP: solo lectura opcional, untrusted_content_warning"]
    end
    subgraph App["Aplicación"]
        SVC["IncidentService + puertos"]
    end
    subgraph Domain["Dominio puro (stdlib)"]
        RULES["Reglas de triaje y SLA"]
    end
    subgraph Outbound["Adaptadores secundarios"]
        GR["Guardrails: saneo, <untrusted_...>, guardas de decisión"]
        AG["Agentes LangGraph"]
        OBS["Trazas opt-in"]
    end
    API --> SVC
    MCP --> SVC
    SVC --> RULES
    SVC --> AG
    AG --> GR
    GR -. piso de seguridad .-> RULES
    AG --> OBS
```

---

## 4. Consecuencias y Trade-offs

- **Positivas**:
  - El dominio no cambia y Ruff sigue garantizando que nunca importe LLMs, MCP ni MLflow.
  - Toda defensa tiene una prueba negativa offline y una métrica antes/después en MLflow; las decisiones de los guardrails quedan en la traza (anti-Repudiation).
  - Un ataque exitoso contra el modelo no puede dejar un incidente crítico por debajo de lo que dirían las reglas deterministas.
  - Sin dependencias, servicios ni llamadas adicionales al LLM.
- **Negativas / Trade-offs**:
  - Lista de patrones a mantener y riesgo residual ante inyecciones semánticas sin palabras clave.
  - Postura conservadora: un reporte con directivas nunca se marca duplicado y un indicio de ataque eleva al piso de las reglas, lo que puede abrir algún ticket extra o sobre-escalar un caso; se acepta porque ocultar una falla crítica es peor.
  - La autenticación por clave compartida es mínima (sin usuarios ni rotación automática); una identidad completa requeriría otro ADR.
  - Cada agente o frontera nueva debe adoptar explícitamente el módulo de guardrails y sus pruebas negativas.
