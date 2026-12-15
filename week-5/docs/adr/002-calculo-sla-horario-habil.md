# ADR-002: Cálculo de SLA en horario hábil y escalamiento preventivo

- **Estado**: Aceptado
- **Fecha**: 2026-12-01
- **Autor(es)**: Jaider Andres Pinto Pinto
- **Componentes Afectados**: [`src/sla_calculator.py`]

---

## 1. Contexto y Problema

`evaluate_sla_status(incident, reference_time)` calculaba `elapsed_minutes` restando marcas de tiempo en calendario continuo para todas las severidades. Según `SLA_POLICY_TABLE`, solo `P0` y `P1` (`operates_24x7=True`) corren 24/7. `P2` (480 min) y `P3` (1440 min) tienen `operates_24x7=False` y solo deben descontar minutos de lunes a viernes entre 08:00 y 18:00 (máximo 600 minutos hábiles por día).

El error es grande: un `P2` creado el viernes a las 17:00 y evaluado el lunes a las 09:00 sumaba 3,840 minutos y aparecía como incumplido, cuando solo transcurrieron 120 minutos hábiles.

Además, `requires_escalation` se apagaba en cuanto `is_breached=True`. Un incidente que ya incumplió su SLA dejaba de pedir escalamiento, justo cuando más lo necesita.

Casos borde identificados en la exploración:

- Creación fuera de horario (viernes 18:30) y evaluación antes de abrir la ventana del día hábil siguiente (lunes 08:30): solo cuentan 30 minutos.
- Creación en sábado o domingo: el reloj empieza el lunes a las 08:00.
- Intervalos que cruzan uno o varios fines de semana.
- Umbral de escalamiento exacto (75%): 360 de 480 minutos para `P2`, 180 de 240 para `P1`.

**Restricciones técnicas:**

- Solo biblioteca estándar (`datetime`); sin librerías de calendarios ni dependencias nuevas.
- No cambiar la firma de `evaluate_sla_status` ni la estructura de `SLAEvaluation`, que también usa `incident_repository.py`.
- Algoritmo simple y legible, de costo O(D), donde D es el número de días entre creación y evaluación.
- Fechas ingenuas (sin zona horaria), igual que el resto del repositorio. No se modelan festivos.

---

## 2. Opciones Consideradas

1. **Opción A — Recorrer minuto a minuto**:
   - *Ventajas*: trivial de entender y de verificar.
   - *Desventajas*: O(minutos). Un `P3` abierto un mes recorre unas 43,000 iteraciones por evaluación; inaceptable en el resumen que evalúa decenas de miles de incidentes.
2. **Opción B — Recorrer día a día e intersectar con la ventana hábil (seleccionada)**:
   - *Ventajas*: O(D) con una iteración por día calendario. Cada día suma la intersección entre `[created_at, end_time]` y `[08:00, 18:00]` si es lunes a viernes. Resuelve todos los casos borde sin ramas especiales.
   - *Desventajas*: más lento que una fórmula cerrada en intervalos muy largos.
3. **Opción C — Fórmula cerrada por semanas completas**:
   - *Ventajas*: O(1): semanas completas × 3,000 minutos más el ajuste de los extremos.
   - *Desventajas*: muchas ramas para los días parciales del inicio y del final; más difícil de leer y fácil de equivocar. Se descarta mientras O(D) sea suficiente.

También se descarta usar una librería de calendarios laborales (dependencia externa no autorizada) y mantener la exclusión de `is_breached` en el escalamiento.

---

## 3. Decisión Arquitectónica

Se adopta la **Opción B**. `evaluate_sla_status` elige la forma de contar según la regla de la severidad:

- `operates_24x7=True` → `_calendar_minutes(created_at, end_time)`: minutos completos de calendario continuo.
- `operates_24x7=False` → `_business_minutes(created_at, end_time)`: para cada día entre ambas fechas, si es lunes a viernes, suma `max(0, min(end, 18:00) - max(start, 08:00))`.

`end_time` sigue siendo `resolved_at` si existe y, si no, `reference_time`. Las demás reglas se mantienen: `remaining_minutes = allowed - elapsed` e `is_breached = elapsed > allowed`.

La regla de escalamiento pasa a ser:

```python
requires_escalation = status != "RESOLVED" and (
    is_breached or elapsed_minutes >= int(allowed * escalation_threshold_ratio)
)
```

### Cálculo de minutos transcurridos

```mermaid
flowchart TD
    A["evaluate_sla_status(incident, reference_time)"] --> B["rule = SLA_POLICY_TABLE[severity]"]
    B --> C["end_time = resolved_at o reference_time"]
    C --> D{"end_time < created_at?"}
    D -- "Sí" --> E["ValueError"]
    D -- "No" --> F{"rule.operates_24x7?"}
    F -- "Sí (P0, P1)" --> G["elapsed = minutos de calendario"]
    F -- "No (P2, P3)" --> H["day = fecha de created_at"]
    H --> I{"day <= fecha de end_time?"}
    I -- "No" --> N["elapsed = total // 60"]
    I -- "Sí" --> J{"day es lunes a viernes?"}
    J -- "No" --> M["day = day + 1"]
    J -- "Sí" --> K["Intersectar [created_at, end_time] con [08:00, 18:00] de day"]
    K --> L["total += segundos de la intersección"]
    L --> M
    M --> I
    G --> O["remaining, is_breached"]
    N --> O
    O --> P["Evaluar escalamiento"]
```

### Transición a escalamiento

```mermaid
stateDiagram-v2
    [*] --> EnPlazo
    EnPlazo --> Escalamiento: elapsed >= 75% del SLA
    EnPlazo --> Incumplido: elapsed > SLA
    Escalamiento --> Incumplido: elapsed > SLA
    EnPlazo --> Resuelto: status = RESOLVED
    Escalamiento --> Resuelto: status = RESOLVED
    Incumplido --> Resuelto: status = RESOLVED
    note right of Incumplido
        requires_escalation sigue en True
        mientras no se resuelva
    end note
    Resuelto --> [*]
```

---

## 4. Consecuencias e Impacto

- **Positivas**:
  - `P2` y `P3` dejan de marcarse como incumplidos por noches y fines de semana; el ejemplo del viernes 17:00 al lunes 09:00 pasa de 3,840 a 120 minutos.
  - Un incidente incumplido y sin resolver mantiene `requires_escalation=True`.
  - Sin dependencias nuevas y sin cambios en la firma ni en `SLAEvaluation`.
- **Negativas / Trade-offs**:
  - El costo por evaluación crece con los días abiertos. En el benchmark de 1,000,000 de registros (80,000 activos), el promedio de `get_active_incidents_summary` subió de unos 460 ms a unos 955 ms por consulta en el entorno de prueba. Sigue siendo unas 3 veces más rápido que antes del ADR-001 (unos 3,020 ms). Si se vuelve un problema, la Opción C es la siguiente mejora.
  - No contempla festivos ni zonas horarias; ambos quedan fuera de alcance.
  - Se trabaja con minutos completos (`// 60`), igual que antes.
- **Verificación**:
  1. `uv run python -m src.sla_calculator` ejecuta 9 casos borde y termina con error si alguno falla: cruce de fin de semana (120), creación fuera de horario (30), creación en sábado (120), `P3` de varios días (1,380), semana completa (3,600, incumplido), `P0` 24/7 (3,840), umbral exacto del 75% en `P2` (360) y justo debajo (359), y umbral de `P1` (180).
  2. `uv run python -m src.incident_repository --records 1000000` sigue encontrando 80,000 incidentes activos.
