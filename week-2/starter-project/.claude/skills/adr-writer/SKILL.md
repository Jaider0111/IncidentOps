---
name: adr-writer
description: Redacta un ADR nuevo de IncidentOps en docs/adr/ con la plantilla MADR estricta (docs/adr/000-template.md). Úsala cuando haya que registrar una decisión arquitectónica estructural (motor de BD, runtime, topología, capas, framework), antes de enmendar la Constitución o de especificar un hito que dependa de esa decisión.
---

# Redactar un ADR (MADR estricto)

Un ADR registra **una** decisión estructural, cara de revertir, y por qué se tomó. No es una spec ni un plan.

## Pasos

1. **Lee antes de escribir**: `docs/adr/000-template.md`, los ADR existentes en `docs/adr/` (para numerar y detectar a cuál reemplaza), `.specify/memory/constitution.md` y `docs/ROADMAP.md`.
2. **Confirma que merece ADR**: si la decisión se revierte cambiando un archivo o una tarde de trabajo, no es un ADR (va en `plan.md`). Si hay más de una decisión, escribe un ADR por cada una.
3. **Numera y nombra**: siguiente número libre con 3 dígitos y título en kebab-case: `docs/adr/NNN-titulo-corto.md`.
4. **Copia la plantilla** y llena las cuatro secciones en orden, sin agregar otras.
5. **Revisa con la lista de control** de abajo y corrige antes de entregar.
6. **Señala el siguiente paso**: si la decisión cambia un principio o el stack, indica que hay que correr `/speckit-constitution` antes de `/speckit-specify`.

## Reglas de contenido

- **Metadatos**: solo `Estado` (Propuesto | Aceptado | Reemplazado por ADR-XXX), `Fecha` (YYYY-MM-DD), `Autor(es)` y `Reemplaza a` (ADR y si es parcial o total, nombrando la restricción concreta). Nunca *Componentes Afectados*: las rutas de archivos envejecen y rompen el ADR.
- **Contexto**: el problema de negocio o técnico, las fuerzas en tensión y las restricciones vigentes (cita los ADR y principios de la Constitución que aplican).
- **Opciones**: al menos 2 opciones **reales** que alguien defendería en una reunión, cada una con ventajas y desventajas honestas. Sin opciones de relleno ("no hacer nada" solo si de verdad es viable).
- **Decisión**: la opción elegida y el **porqué** en términos de las fuerzas del contexto. Mermaid es opcional y solo estructural: capas, fronteras o topología de componentes/contenedores. Nunca flujos `if/else` ni secuencias de algoritmo.
- **Consecuencias**: positivas y negativas/trade-offs reales, incluido el costo operativo que se asume.

## Prohibido

- Copiar escenarios BDD, requisitos funcionales o criterios de aceptación de `spec.md`.
- Listar archivos, tareas, comandos o pasos de `plan.md`/`tasks.md`.
- Reescribir un ADR aceptado: son append-only. Para cambiarlo, escribe uno nuevo con `Reemplaza a` y actualiza solo el `Estado` del anterior si el reemplazo es total.

## Lista de control

- [ ] Una sola decisión, estructural y difícil de revertir.
- [ ] Metadatos completos y sin *Componentes Afectados*.
- [ ] ≥ 2 opciones reales con ventajas y desventajas.
- [ ] El porqué se apoya en el contexto, no en preferencias.
- [ ] Mermaid ausente o solo estructural.
- [ ] Sin contenido de `spec.md`, `plan.md` ni `tasks.md`.
- [ ] `Reemplaza a` nombra el ADR y la restricción concreta, si aplica.
