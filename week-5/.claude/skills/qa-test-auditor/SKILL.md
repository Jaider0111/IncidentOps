---
name: qa-test-auditor
description: Diseña y audita pruebas de IncidentOps con TDD guiado por contratos y detecta pruebas engañosas (reward hacking) antes de aceptar cobertura. Úsala al escribir o revisar pruebas en tests/, al subir cobertura de src/domain/ y src/application/, o cuando una IA generó la suite.
---

# QA Test Auditor (TDD por contratos + anti reward hacking)

La cobertura dice qué líneas se ejecutaron, no qué reglas se verificaron. Esta skill exige ambas cosas.

## 1. TDD guiado por contratos (fase RED primero)

1. Lee el contrato antes que la implementación: `specs/<NNN>-*/spec.md`, `contracts/`, ADRs (ADR-002 para SLA) y docstrings públicos.
2. Escribe los casos borde a partir del contrato, con el valor esperado calculado a mano y comentado (p. ej. "vie 17:00 → lun 09:00 en horario hábil = 60 + 60 = 120 min").
3. Ejecuta y confirma que fallan por la razón correcta (o que pasan porque el comportamiento ya existe y la prueba lo fija). Solo después toca `src/`.
4. Una prueba por regla de negocio; nombres que describan la regla (`test_p2_does_not_count_weekend_minutes`).

## 2. Auditoría obligatoria contra 4 señales de prueba engañosa

Revisa cada prueba nueva o generada y corrige las que caigan en alguna:

| Señal | Ejemplo engañoso | Corrección |
|-------|------------------|------------|
| (a) Aserción vacía o trivial | `assert res is not None`, `assert isinstance(res, dict)` | Afirma el valor exacto que exige el contrato (`elapsed_minutes == 120`, `severity == "P0"`). |
| (b) Mock que reemplaza la lógica bajo prueba | parchear `evaluate_sla_status` en la prueba del SLA | Dobles solo en las fronteras (repositorio, LLM, red); el dominio corre real. |
| (c) Sin casos límite ni inválidos | solo el camino feliz | Umbral exacto (75 %, 60 vs. 61 min), entrada vacía, fecha anterior, zona horaria, severidad inválida. |
| (d) Sobrevive a una condición invertida | la prueba pasa aunque cambies `>` por `>=` o P0 por P1 | Incluye el par de valores a ambos lados del umbral; pregúntate "¿qué mutación dejaría esta prueba en verde?". |

Para (d), haz al menos una mutación manual de verificación (invierte una condición, corre la prueba, debe fallar, revierte).

## 3. Cobertura real ≥ 80 % sobre el núcleo

```bash
uv run pytest -v --cov=src/domain --cov=src/application --cov-report=term-missing --cov-fail-under=80
```

- Lee la columna `Missing`: cada línea descubierta es una regla sin prueba o código muerto; decide cuál y justifícalo.
- No infles: nada de pruebas que solo importan módulos, ni `# pragma: no cover` para esconder ramas de negocio.
- Dominio y aplicación se prueban sin red, sin Docker y sin Gemini (dobles de `tests/fakes_week3.py`).

## 4. Reporte

Al terminar, lista: reglas cubiertas por prueba, señales (a)–(d) encontradas y corregidas, mutación de verificación hecha y el porcentaje final por archivo.
