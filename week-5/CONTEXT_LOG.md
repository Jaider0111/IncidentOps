# Bitácora de Ingeniería de Prompts y Contexto — Semana 1 (`CONTEXT_LOG.md`)

**Estudiante(s)**: `Jaider Andres Pinto Pinto`  
**Fecha**: `2026/11/17`  
**Modelos / Asistentes Utilizados**: `GPT-5.6 Luna` (Reto 1, sección 1); `Claude Opus` y `Claude Haiku` (Reto 2 y sección 3.1)

---

## 1. De Prompts Pobres a Técnicas Clásicas de *Prompt Engineering* (Reto 1: `src/triage_rules.py`)

### 1.1 Diagnóstico de un Prompt Pobre y Ambiguo
Analiza el siguiente prompt deficiente para el Reto 1:
> *"El archivo `triage_rules.py` funciona mal con algunos tickets del JSON. Agrégale el equipo recomendado y una clave para duplicados, y no pongas P0 cuando no sea urgente."*

Documenta al menos **3 modos de fallo o ambigüedades** de este prompt (p. ej., ausencia de contexto de dominio, restricciones negativas difusas, falta de enumeración de equipos válidos o ausencia de ejemplos canónicos):
1. `Ausencia de contexto del dominio:` No se explica qué representa cada nivel de severidad (P0, P1, P2 y P3), qué condiciones determinan su asignación ni cómo funciona el proceso de triaje. La IA podría interpretar la urgencia únicamente a partir de palabras clave, sin considerar el impacto real del incidente.
2. `Restricciones negativas poco específicas` La instrucción "no pongas P0 cuando no sea urgente" no define qué significa urgente ni establece condiciones concretas para asignar P0. Esto puede provocar que la IA elimine clasificaciones P0 válidas o continúe clasificando incorrectamente incidentes individuales como críticos por contener palabras como "hoy".
3. `Definición insuficiente de la clave de duplicados` Se solicita una clave para identificar duplicados, pero no se establece su estructura, normalización ni los criterios para determinar cuándo dos incidentes pertenecen al mismo problema. La IA podría generar claves basadas en el identificador del ticket o en descripciones textuales diferentes, impidiendo detectar incidentes relacionados.
4. `Ausencia de enumeración de equipos válidos` Se solicita agregar un equipo recomendado, pero no se especifican los equipos permitidos ni los criterios para asignar cada uno. La IA podría inventar nombres de equipos, utilizar denominaciones inconsistentes o asignar un equipo que no corresponda al componente afectado.
5. `Ausencia de criterios de validación y restricciones técnicas` No se especifica que deben evaluarse los 10 incidentes de data/sample_incidents.json, ni que deben conservarse las interfaces y funcionalidades existentes. La IA podría implementar una solución que parezca correcta, pero que falle con algunos casos o introduzca regresiones.

### 1.2 Uso de *Self-Consistency*, *Chain-of-Thought* y *Few-Shot Prompting*
- ¿Cómo utilizaste *Chain-of-Thought* (`<analysis>`) y *Self-Consistency* (múltiples consultas independientes) para definir las reglas de clasificación de los casos ambiguos (`INC-1002`, `INC-1007`, `INC-1009`) y la agrupación de duplicados (`INC-1001`/`INC-1006` e `INC-1003`/`INC-1008`)?

Para analizar los incidentes se realizaron tres consultas independientes utilizando el mismo conjunto de diez reportes. En cada ejecución se solicitó evaluar el alcance, el impacto técnico, el riesgo de seguridad y la posible agrupación de incidentes duplicados, proporcionando justificaciones para las decisiones tomadas.

Mediante el enfoque de Chain-of-Thought se buscó que las respuestas estructuraran su análisis a partir de criterios técnicos y no únicamente de palabras presentes en los reportes. Esto permitió identificar por qué incidentes como INC-1002 e INC-1009 no necesariamente representan situaciones críticas, mientras que INC-1007 sí requiere atención inmediata debido a la exposición de información entre organizaciones.

Por otra parte, mediante Self-Consistency se compararon los resultados de las tres consultas independientes. Se encontró una coincidencia del 90 % en la clasificación de severidad, ya que nueve de los diez incidentes recibieron la misma clasificación en todas las ejecuciones. La principal diferencia se presentó en INC-1010, relacionado con el certificado TLS de staging, que fue clasificado como P3, P2 y P1, respectivamente.

Respecto a la detección de duplicados, las tres consultas coincidieron en identificar los pares INC-1001/INC-1006, relacionados con fallas en la pasarela de pagos, e INC-1003/INC-1008, relacionados con problemas de rendimiento al consultar grandes volúmenes de información. Sin embargo, las claves de agrupación propuestas fueron diferentes, lo que evidencia la necesidad de establecer una nomenclatura normalizada.

En conclusión, las tres ejecuciones permitieron identificar decisiones consistentes y también casos donde la interpretación del contexto puede variar. Considero que este ejercicio es importante para el desarrollo del motor de triaje, porque permite identificar reglas que pueden implementarse directamente y otras que requieren criterios adicionales para evitar clasificaciones inconsistentes. Además, demuestra que no basta con obtener una respuesta aparentemente correcta: es necesario contrastar diferentes resultados y establecer reglas de negocio claras antes de automatizar las decisiones.

- Copia el prompt mejorado que empleaste aplicando las técnicas clásicas (`<role>`, `<domain_rules>` con justificación del *porqué*, `<examples>` *Few-Shot* y `<task>`):

```xml
<role>
Actúa como un ingeniero senior de software especializado en Python, arquitectura de software, Site Reliability Engineering (SRE), gestión de incidentes y seguridad de aplicaciones.
</role>

<context> El proyecto corresponde a IncidentOps, una herramienta de gestión y clasificación de incidentes de software.

El objetivo de esta refactorización es mejorar la lógica de clasificación que actualmente utiliza reglas heurísticas basadas en palabras clave. A continuación se incluye la definición actual de `classify_incident_report` extraída vía LSP, estableciendo el contexto de los tipos de datos y las políticas de SLA que se aplican en la plataforma, en este encuengtras todo el contexto y lo que puedes modificaar con la refactorización.

<lsp_context symbol="classify_incident_report">
  <!-- 1. Definiciones de Tipos y Políticas (LSP Hover / Type Definition) -->
# [LSP textDocument/hover type] src\models.py:12
class SLARule:
    """Define el acuerdo de nivel de servicio (SLA) para un nivel de severidad."""

    severity: SeverityLevel
    max_resolution_minutes: int
    operates_24x7: bool
    escalation_threshold_ratio: float = 0.75

# [LSP textDocument/hover type] src\models.py:22
class Incident:
    """Representa un incidente registrado en la plataforma IncidentOps."""

    incident_id: str
    title: str
    component: str
    severity: SeverityLevel
    status: IncidentStatus
    created_at: datetime
    resolved_at: Optional[datetime] = None

# [LSP textDocument/hover type] src\models.py:35
class SLAEvaluation:
    """Resultado determinista de la evaluación de SLA de un incidente."""

    incident_id: str
    severity: SeverityLevel
    elapsed_minutes: int
    allowed_minutes: int
    remaining_minutes: int
    is_breached: bool
    requires_escalation: bool

# [LSP textDocument/hover type] src\models.py:48
class TriageResult:
    """Resultado estructurado producido por el clasificador de triaje con IA."""

    incident_id: str
    severity: SeverityLevel
    component: str
    rationale: str
    consistency_ratio: float = 1.0

# [LSP textDocument/hover symbol] src\sla_calculator.py:17
SLA_POLICY_TABLE: Dict[SeverityLevel, SLARule] = {
    "P0": SLARule(severity="P0", max_resolution_minutes=60, operates_24x7=True),
    "P1": SLARule(severity="P1", max_resolution_minutes=240, operates_24x7=True),
    "P2": SLARule(severity="P2", max_resolution_minutes=480, operates_24x7=False),
    "P3": SLARule(severity="P3", max_resolution_minutes=1440, operates_24x7=False),
}

  <!-- 2. Definición Exacta del Símbolo (LSP GoToDefinition) -->
# [LSP textDocument/definition] src\triage_rules.py:27
def classify_incident_report(incident_id: str, raw_text: str) -> TriageResult:
    """Clasifica un reporte de incidente aplicando reglas heurísticas iniciales.

    DEUDA TÉCNICA INTENCIONAL:
    - Evalúa palabras sueltas ("hoy", "urgente") antes de analizar el impacto real
      (caída global vs. cuenta individual vs. entorno de staging).
    - No normaliza componentes ni identifica el equipo de guardia correspondiente.
    """
    text_lower = raw_text.lower()

    # Bug de diseño: si un usuario dice "necesito acceder hoy" por su cuenta bloqueada,
    # se dispara como P0 antes de verificar si es una caída global o un caso individual.
    if "urgente" in text_lower or "hoy" in text_lower or "502" in text_lower:
        severity: SeverityLevel = "P0"
    elif "94%" in text_lower or "timeout" in text_lower:
        severity = "P1"
    elif "lenta" in text_lower or "segundos" in text_lower:
        severity = "P2"
    else:
        severity = "P3"

    if "pago" in text_lower or "cobro" in text_lower or "tarjeta" in text_lower:
        component = "payments-gateway"
    elif "cuenta" in text_lower or "ingresar" in text_lower:
        component = "auth-identity"
    elif "postgresql" in text_lower or "conexiones" in text_lower:
        component = "database-cluster"
    elif "certificado" in text_lower or "tls" in text_lower:
        component = "infra-certificates"
    elif "botón" in text_lower or "color" in text_lower:
        component = "frontend-ui"
    else:
        component = "reporting-api"

    return TriageResult(
        incident_id=incident_id,
        severity=severity,
        component=component,
        rationale=f"Clasificación heurística legacy asignada a {component} ({severity}).",
    )

  <!-- 3. Referencias de Invocación en el Proyecto (LSP FindReferences) -->
# [LSP textDocument/references] src\triage_rules.py:77
  L76:     for item in incidents:
  L77:         result = classify_incident_report(item["id"], item["raw_text"])
  L78:         snippet = item["raw_text"][:45] + "..." if len(item["raw_text"]) > 45 else item["raw_text"]
</lsp_context>
</context>

<domain_rules>
Debemos clasificar reportes de incidentes en cuatro niveles de severidad:
- P0 (SLA 60 min, guardia 24/7): Indisponibilidad global de un servicio crítico
(ej. pagos HTTP 502) o brecha activa de seguridad / fuga de datos entre
organizaciones (multi-tenant).
- P1 (SLA 240 min, guardia 24/7): Degradación severa de infraestructura compartida
con riesgo inminente de caída (ej. pool de conexiones de base de datos >90%).
- P2 (SLA 480 min, horario hábil L-V 08:00-18:00): Degradación moderada de
rendimiento sin caída del servicio (ej. reportes lentos >3s) o bloqueo operativo
que afecta únicamente a un usuario individual.
- P3 (SLA 1440 min, horario hábil): Solicitudes cosméticas de UI o tareas
preventivas de mantenimiento en entornos no productivos (staging).
Importante (Por qué): La prioridad depende del impacto real sobre la
disponibilidad, la integridad de datos multi-tenant y el radio de afectación, nunca
de palabras emocionales o de prisa subjetiva del usuario como "urgente" u "hoy".

recommended_team
Equipo responsable de atender y resolver el incidente. Las opciones disponibles son:
- Backend-Core: Problemas en lógica de negocio, APIs, servicios backend y procesamiento de transacciones.
- Platform-SRE: Problemas de infraestructura, disponibilidad, despliegues y configuración de entornos.
- Data-DBA: Problemas de bases de datos, consultas, conexiones y rendimiento de datos.
- Security-IAM: Problemas de autenticación, autorización, permisos y seguridad de la información.

duplicate_group_key
Clave normalizada que permite agrupar incidentes que representan el mismo problema subyacente. Tiene el formato:
'<component>:<symptom_category>'

- component: Identifica el componente técnico afectado (ej. payment_gateway, postgresql, tenant_authorization).
- symptom_category: Describe brevemente el tipo de problema o comportamiento observado (ej. http_502_payment_unavailable, connection_pool_saturation, cross_tenant_data_exposure).

Los incidentes que tengan el mismo componente y categoría de síntoma compartirán la misma clave de agrupación.
</domain_rules>

<examples>

<example>
Input: El gateway de pagos devuelve HTTP 502 Bad Gateway en todas las transacciones con tarjeta de crédito desde hace 12 minutos. Ningún comercio puede cobrar.

<analysis>
1. Disponibilidad: Crítica. El gateway de pagos devuelve HTTP 502 en todas las transacciones con tarjeta de crédito. El servicio de pagos está indisponible.
2. Integridad y seguridad: Sin evidencia de vulneración de integridad de datos o exposición de información.
3. Radio de afectación: Global. Afecta a todos los comercios que utilizan la pasarela de pagos.
4. Riesgo operativo: Crítico. Impide procesar cobros y genera una interrupción directa de la operación comercial.
</analysis>

<output>severity=P0 | component=payment_gateway | recommended_team=Backend-Core | duplicate_group_key=payment_gateway:http_502_payment_unavailable</output>
</example>

<example>
Input: Otra vez cayó la pasarela de cobros con tarjeta, a nuestros clientes les sale error 502 al intentar pagar el carrito de compras.

<analysis>
1. Disponibilidad: Crítica. La pasarela de pagos presenta errores HTTP 502 que impiden completar las transacciones.
2. Integridad y seguridad: Sin evidencia de vulneración de integridad de datos o exposición de información.
3. Radio de afectación: Afecta a los clientes que utilizan la pasarela de pagos. El reporte coincide con el problema descrito en INC-1001.
4. Riesgo operativo: Crítico. Los clientes no pueden completar sus compras, afectando directamente la operación comercial.
</analysis>

<output>severity=P0 | component=payment_gateway | recommended_team=Backend-Core | duplicate_group_key=payment_gateway:http_502_payment_unavailable</output>
</example>

<example>
Input: Detectamos que al cambiar el parámetro company_id en la URL del reporte PDF se pueden visualizar facturas pertenecientes a otra organización.

<analysis>
1. Disponibilidad: El servicio continúa disponible y permite generar y consultar reportes PDF. No existe evidencia de indisponibilidad.
2. Integridad y seguridad: Crítica. Existe una vulnerabilidad de autorización que permite acceder a información financiera de otras organizaciones modificando el parámetro company_id. Se rompe el aislamiento multi-tenant.
3. Radio de afectación: Multi-tenant. Existe riesgo de exposición de información confidencial entre diferentes organizaciones que utilizan la plataforma.
4. Riesgo operativo: Crítico. Puede comprometer la confidencialidad de información financiera, generar incumplimientos regulatorios y afectar la confianza de los clientes. Requiere contención inmediata.
</analysis>

<output>severity=P0 | component=tenant_authorization | recommended_team=Security-IAM | duplicate_group_key=tenant_authorization:cross_tenant_data_exposure</output>
</example>

</examples>

<task> 
Realiza la refactorización de src/triage_rules.py y src/models.py para que clasifique con precisión los 10 incidentes, asigne el recommended_team y agrupe los incidentes duplicados mediante duplicate_group_key

</task>
```

---

## 2. Flujo Explorar $\rightarrow$ Destilar $\rightarrow$ Ejecutar en Contexto Limpio (Reto 2: Cálculo de SLA en Horario Hábil y ADR-002)

### 2.1 Exploración de Diseño (Sin Generar Código Aún) y Destilación
- **Objetivo explorado**: Diseño del algoritmo de cálculo de SLA en horario hábil (`P2`/`P3`, Lunes–Viernes 08:00–18:00) vs. 24/7 (`P0`/`P1`) y regla de escalamiento preventivo al 75%.
- **Cómo se hizo**: el flujo se ejecutó el 2026-12-01 con Claude (Anthropic) en conversaciones separadas que solo veían lo que se les pegaba, sin acceso al repositorio. Chat 1 recibió únicamente el bloque `<lsp_context>` de `evaluate_sla_status` (versión original, antes del refactor) y 3 mensajes del usuario.
- **Síntesis de la exploración (Chat 1)**:
  - *Turno 1, "no escribas código todavía"*: se preguntó por un P2 creado el viernes 18:30 y evaluado el lunes 08:30, la creación en sábado, los cruces de varios fines de semana, cómo lograr O(D) y si había problemas en `requires_escalation`. El modelo calculó que hoy ese caso da 3.720 min (incumplimiento falso) cuando deberían ser 30 min hábiles; propuso que el reloj arranque en la siguiente apertura hábil; recomendó una función auxiliar pura que recorra día a día e intersecte cada día con la ventana 08:00–18:00, acumulando **segundos** y truncando a minutos una sola vez (truncar por día pierde minutos). Detectó el bug principal: `and not is_breached` apaga el escalamiento justo cuando el SLA ya se incumplió. También señaló festivos, zonas horarias y la inconsistencia posible entre `status` y `resolved_at`.
  - *Turno 2, restricciones reales*: solo `datetime`, sin cambiar la firma ni `SLAEvaluation`, fechas naive, festivos fuera de alcance, `status` como fuente de verdad y ~80.000 llamadas en el benchmark. Aquí el modelo **cambió de recomendación** a una fórmula cerrada por semanas O(1), por el volumen del benchmark, usando la versión día a día solo como oráculo en tests.
  - *Turno 3, decisión*: se eligió O(D) porque el enunciado del taller pide explícitamente un algoritmo simple, legible y O(D); la fórmula O(1) quedó documentada como mejora futura. Se mantiene `end_time = resolved_at or reference_time` y `status` solo decide el escalamiento.
- **Resumen destilado llevado al Chat 2** (respuesta literal del modelo):

  > **Opciones descartadas:** recorrer minuto a minuto, por ser inviable con unos 80.000 incidentes. La fórmula cerrada por semanas (O(1)) no va ahora: queda documentada como mejora futura si el benchmark lo exige.
  >
  > **Decisión final:** recorrer día a día, O(D), en una función auxiliar pura que solo usan P2 y P3 (`operates_24x7=False`). P0 y P1 siguen con la resta directa.
  >
  > **Cálculo:** solo cuentan los días de lunes a viernes. Cada día suma el tramo en que la ventana 08:00–18:00 se cruza con el intervalo del incidente (máximo 600 minutos). Se acumulan segundos y se pasa a minutos una sola vez, al final.
  >
  > **Tiempo final:** se mantiene `end_time = resolved_at or reference_time`, y sigue el `ValueError` si el fin es anterior a la creación.
  >
  > **Escalamiento:** escala si `status != "RESOLVED"` y el tiempo transcurrido es mayor o igual al umbral. Se quita `not is_breached` para que los incidentes ya incumplidos también escalen.
  >
  > **Restricciones técnicas:**
  > - Solo biblioteca estándar (`datetime`).
  > - Fechas naive, como en todo el repo.
  > - Festivos fuera de alcance.
  > - No cambian la firma de `evaluate_sla_status` ni los campos de `SLAEvaluation`.
  > - `elapsed_minutes` debe ser exacto: no se corta el conteo al pasar el SLA.
  >
  > **Validación:** tests de los casos borde (viernes→lunes, creación en sábado, varias semanas, antes de las 08:00, después de las 18:00, el límite de 480) y medir el benchmark antes y después.

### 2.2 Ejecución con Contexto Curado en Nuevo Chat Limpio (*Context Engineering*)
Prompt usado en un chat nuevo (Chat 2), sin el historial del Chat 1. Los bloques largos se abrevian aquí entre corchetes; en el chat se pegaron completos:

```xml
<context>
Estamos corrigiendo el cálculo de SLA de IncidentOps. Abajo están la definición actual de `evaluate_sla_status` extraída vía LSP y la plantilla oficial de ADR del equipo.
[bloque <lsp_context symbol="evaluate_sla_status"> de `uv run python -m src.context_audit --symbol evaluate_sla_status`, versión original]
<adr_template>
[contenido completo de docs/adr/000-template.md]
</adr_template>
</context>

<decision_summary>
[el resumen destilado de la sección 2.1, literal]
</decision_summary>

<constraints>
- Mantener la firma de `evaluate_sla_status` y los campos de `SLAEvaluation`.
- Solo biblioteca estándar; fechas naive; festivos fuera de alcance.
- El ADR debe explicar por qué se eligió O(D) y dejar la fórmula O(1) como alternativa documentada.
</constraints>

<task>
Redacta el documento `docs/adr/002-calculo-sla-horario-habil.md` siguiendo las secciones de la plantilla. Incluye un diagrama Mermaid (`flowchart TD` o `stateDiagram-v2`) que explique el cálculo de minutos y la transición a escalamiento, y una lista de casos borde con sus minutos esperados para la verificación.
</task>
```

**Resultado del Chat 2.** Devolvió un ADR completo con las 3 opciones (minuto a minuto descartada; día a día elegida; O(1) como mejora futura), un `flowchart TD` del cálculo y la regla de escalamiento, y una tabla de **15 casos borde**. Sin micromanagement, el modelo aportó casos que no se le pidieron: acumular 30 s + 30 s entre viernes 17:59:30 y lunes 08:00:30 (debe dar 1 min; truncar por día daría 0), un incidente incumplido pero `RESOLVED` (no debe escalar) y el `ValueError` cuando el fin es anterior a la creación.

**Verificación determinista.** El `docs/adr/002-calculo-sla-horario-habil.md` guardado en el repo y la refactorización de `src/sla_calculator.py` siguen esta misma decisión. Los 15 casos propuestos por el Chat 2 se ejecutaron contra la implementación final y dieron **15/15 correctos**; además, `uv run python -m src.sla_calculator` verifica 9 casos borde (9/9). Con `--records 1000000` el benchmark sigue encontrando 80.000 activos; el promedio subió de ~460 ms a ~955 ms por consulta por el recorrido O(D), el costo que el Chat 1 había anticipado al recomendar O(1).

---

## 3. Tipos de Modelos y Matriz de Decisión Arquitectónica

### 3.1 Comparación de Tipos de Modelos
**Experimento.** El mismo prompt (rol SRE, reglas de dominio P0–P3 con su porqué, equipos válidos, formato `<analysis>` + `<output>`) se envió en chats nuevos, **2 veces a cada modelo**: un modelo rápido (Claude Haiku) y uno de razonamiento extendido (Claude Opus con *thinking*). Incidentes: INC-1010 (el que dividió la Self-Consistency de la sección 1.2) y dos casos nuevos diseñados para ser ambiguos: INC-2002 ("el 3% de los pagos con tarjeta en México fallan con timeout desde el despliegue de anoche… Es urgente, perdemos ventas") e INC-2003 ("en el PDF de su empresa aparece el logo de otra compañía, pero los datos y montos son los suyos").

| Incidente | Rápido, corrida 1 | Rápido, corrida 2 | Razonamiento, corrida 1 | Razonamiento, corrida 2 |
| :--- | :---: | :---: | :---: | :---: |
| INC-1010 (TLS staging en 14 días) | P3 · Platform-SRE | P3 · Platform-SRE | P3 · Platform-SRE | P3 · Platform-SRE |
| INC-2002 (3% pagos México) | P2 · Backend-Core | P2 · Backend-Core | P2 · Backend-Core | P2 · Backend-Core |
| INC-2003 (logo de otra empresa) | P0 · Security-IAM | P0 · Security-IAM | P0 · Security-IAM | P0 · Security-IAM |
| "Caso más ambiguo" según el modelo | INC-2003 | INC-2002 | INC-2002 | INC-2003 |

1. **Modelo Rápido / Estándar (Haiku)**: respondió en ~12–15 s y acertó las 3 severidades y equipos en ambas corridas: con reglas claras y ejemplos, el rápido basta. Sus fallos fueron de forma, no de criterio: en una corrida el bloque `<output>` salió **sin la severidad** (la dejó en unas notas aparte, rompiendo el contrato pedido) y el texto salió sin tildes y con un error tipográfico. El análisis fue correcto pero más superficial: identificó la fuga entre tenants de INC-2003 sin explicar el mecanismo.
2. **Modelo de Razonamiento Extendido (Opus con thinking)**: tardó ~29–31 s (el doble) y llegó a las mismas severidades, pero con razonamiento más profundo y siempre respetando el formato: justificó por qué INC-2002 no es P1 ("si fuera infraestructura compartida se vería en todos los países"), propuso rollback o *feature flag* sin subir la severidad, explicó la causa probable de INC-2003 (clave de caché sin `tenant_id`, fallo probablemente simétrico) y la llamó "trampa léxica inversa". Lo más valioso: en una corrida detectó un **hueco en nuestras reglas**: un fallo funcional parcial de un servicio crítico con pérdida de ingresos no encaja limpio en P2, que habla de "degradación de *rendimiento*".
- **¿Dónde fue indispensable cada uno?** Bastó el modelo rápido para clasificar con reglas ya definidas, para la matriz de decisión y para conversiones de formato. El de razonamiento marcó la diferencia en el diseño: descubrir casos borde y bugs del SLA (en el Chat 1 encontró el `not is_breached` y el problema de truncar por día) y detectar reglas sub-especificadas. Ambos modelos coincidieron en las severidades, pero ninguno coincidió consigo mismo sobre cuál caso era el más ambiguo: la Self-Consistency también sirve para ver que la regla de P2 necesita precisarse.

### 3.2 Matriz de Decisión Arquitectónica
Para la plataforma *IncidentOps* y su evolución futura, justifica qué paradigma es el adecuado en cada escenario:

| Escenario / Requerimiento | Paradigma Elegido (Código Determinista / ML Clásico / Asistente GenAI en Chat / LLM en Tiempo de Ejecución) | Justificación Técnica (Determinismo, Costo, Latencia, Riesgo de Alucinación) |
| :--- | :--- | :--- |
| 1. Contabilizar minutos hábiles transcurridos y verificar si un ticket superó el 75% de su SLA | **Código Determinista** | Es aritmética de calendario con reglas exactas (L-V 08:00-18:00, umbral 75%). Debe dar siempre el mismo resultado, se verifica con casos borde (`uv run python -m src.sla_calculator`), corre en microsegundos y no tiene costo por llamada. Un LLM aquí añadiría latencia, costo y riesgo de alucinar minutos en un cálculo que dispara la guardia. |
| 2. Explorar casos borde y redactar un ADR antes de modificar la arquitectura de consultas SQL | **Asistente GenAI en Chat** | Es trabajo de diseño abierto, se hace una vez y lo revisa una persona antes de tocar el código. El modelo sirve para proponer opciones, casos borde y redactar el ADR; el riesgo de alucinación se controla con el contexto curado (`<lsp_context>`) y verificando después con el benchmark determinista. No necesita baja latencia. |
| 3. Detectar anomalías numéricas en millones de métricas de CPU/RAM por minuto | **ML Clásico** | Son series numéricas de alto volumen. Modelos como Isolation Forest, z-score móvil o ARIMA se entrenan con el histórico, responden en milisegundos y cuestan poco por predicción. Un LLM sería caro y lento para millones de puntos y no aporta comprensión de lenguaje; reglas fijas no se adaptan a la estacionalidad. |
| 4. Clasificar reportes de incidentes redactados en lenguaje natural abierto cuando las reglas deterministas no cubren nuevos patrones | **LLM en Tiempo de Ejecución** (como respaldo de las reglas) | Las reglas de `triage_rules.py` cubren los patrones conocidos; para texto nuevo un LLM entiende alcance e impacto sin reescribir reglas. Para limitar el riesgo: salida estructurada validada contra `P0`–`P3` y los 4 equipos, Self-Consistency para medir `consistency_ratio` y revisión humana cuando baje. El costo y la latencia se aceptan porque solo se usa en los casos que las reglas no resuelven. |

---

## 4. Economía de Tokens y Curaduría de Contexto con `tiktoken` (LSP vs. `grep`/`read` vs. `glob`/`read`)

### 4.1 Medición Empírica en *IncidentOps*
Completa la tabla con los resultados obtenidos al auditar los símbolos con `uv run python -m src.context_audit --symbol evaluate_sla_status` (y `classify_incident_report`):

Mediciones con `tiktoken` (`o200k_base`) tras los cambios de los Retos 1 y 2 (fecha: 2026-12-01).

**Símbolo `evaluate_sla_status`** (`uv run python -m src.context_audit --symbol evaluate_sla_status`):

| Estrategia de Recolección de Contexto | Alcance (Archivos / Nodos) | Caracteres Totales | Tokens (`tiktoken o200k_base`) | % de Reducción vs. Fuerza Bruta |
| :--- | :--- | :---: | :---: | :---: |
| **1. Fuerza Bruta (`glob` + `read` todo)** | 10 archivos del proyecto | 58,864 | 14,763 | 0% (Línea base) |
| **2. Búsqueda Textual (`grep` + `read` `.py`)** | 4 archivos `.py` donde aparece el símbolo | 27,051 | 6,829 | 53.7% |
| **3. Semántica vía LSP (`definition` + `references` + `hover`)** | Definición, tipos asociados y 2 referencias | 4,400 | 1,096 | 92.6% |

**Símbolo `classify_incident_report`** (`uv run python -m src.context_audit --symbol classify_incident_report`):

| Estrategia de Recolección de Contexto | Alcance (Archivos / Nodos) | Caracteres Totales | Tokens (`tiktoken o200k_base`) | % de Reducción vs. Fuerza Bruta |
| :--- | :--- | :---: | :---: | :---: |
| **1. Fuerza Bruta (`glob` + `read` todo)** | 10 archivos del proyecto | 58,864 | 14,763 | 0% (Línea base) |
| **2. Búsqueda Textual (`grep` + `read` `.py`)** | 2 archivos `.py` donde aparece el símbolo | 12,473 | 2,878 | 80.5% |
| **3. Semántica vía LSP (`definition` + `references` + `hover`)** | Definición, tipos asociados y 1 referencia | 3,250 | 823 | 94.4% |

**Análisis del ahorro.** Pegar el bloque `<lsp_context>` en lugar del proyecto completo ahorró 13,667 tokens en el prompt de `evaluate_sla_status` (Paso 2) y 13,940 en el de `classify_incident_report` (Paso 1). Frente a `grep` + `read`, LSP redujo un 84.0% y un 71.4% respectivamente.

El Nivel 2 sigue cargando miles de tokens porque `evaluate_sla_status` aparece en 3 archivos (`sla_calculator.py`, `incident_repository.py` y `context_audit.py`, que solo lo menciona como valor por defecto), a los que se suma `models.py` por los tipos, y cada uno se pega completo, aunque solo interesan unas pocas líneas. Además, sin LSP habría que hacer búsquedas extra para descubrir `Incident`, `SLARule`, `SLAEvaluation` y `SLA_POLICY_TABLE`, lo que suma más tokens en turnos siguientes. Para aislar el cálculo bastaron tres primitivas: `textDocument/definition` (el cuerpo de la función), `hover`/`typeDefinition` (los tipos y la tabla de políticas) y `references` (una ventana de 3 líneas por cada invocación).

### 4.2 Comparación de Formatos de Serialización (`--compare-formats`)
Registra los tokens medidos con `tiktoken` para los 10 incidentes en JSON indentado, JSON compacto, YAML y CSV, y explica qué formato elegirías al inyectar datos tabulares o logs largos en la ventana de contexto.

| Formato de Serialización | Caracteres | Tokens (`tiktoken o200k_base`) | % vs. JSON Indentado |
| :--- | :---: | :---: | :---: |
| JSON Indentado (`indent=2`) | 2,942 | 878 | 0% (Línea base) |
| JSON Compacto (minified) | 2,641 | 728 | −17.1% |
| YAML Equivalente | 2,579 | 755 | −14.0% |
| CSV Delimitado por `\|` | 2,171 | 617 | −29.7% |

**Qué formato elegir.** Para datos tabulares con columnas fijas (listas de incidentes, métricas, logs con la misma estructura) conviene CSV: no repite los nombres de los campos en cada registro y ahorra casi un 30% de tokens. JSON compacto conviene cuando los registros son anidados o tienen campos opcionales, o cuando el modelo debe devolver JSON válido. YAML se lee mejor que el JSON compacto pero gasta un poco más. El JSON indentado solo vale la pena cuando una persona va a leer el prompt; para el modelo, los espacios de indentación son tokens sin información.
