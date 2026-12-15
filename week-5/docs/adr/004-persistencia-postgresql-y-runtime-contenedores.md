# ADR-004: Persistencia dual SQLite/PostgreSQL sin ORM y runtime en contenedores con Docker Compose

- **Estado**: Aceptado
- **Fecha**: 2026-12-01
- **Autor(es)**: Jaider Andrés Pinto Pinto
- **Reemplaza a**: ADR-001, parcialmente: la restricción "utilizar exclusivamente `sqlite3` de la biblioteca estándar; no incorporar ORM ni dependencias externas". Se mantiene la prohibición de ORM y los principios de consulta de ADR-001 (filtrado en SQL, consultas parametrizadas, sin N+1, índices compuestos).

---

## 1. Contexto y Problema

El Hito H004 de `docs/ROADMAP.md` pide ejecutar IncidentOps de forma reproducible en contenedores, con una base de datos relacional **dedicada** en producción y un chequeo real de conectividad. Hoy la persistencia es SQLite embebido en el mismo proceso (ADR-001): un archivo local o una base en memoria.

SQLite embebido no encaja con ese objetivo. El archivo vive dentro del contenedor de la aplicación, de modo que reiniciar, escalar a más de una réplica o reemplazar la imagen pone en riesgo los datos o exige volúmenes compartidos con bloqueos de escritura. Tampoco existe una "conectividad" que vigilar: si el proceso vive, la base vive.

Fuerzas y restricciones vigentes:

- La Arquitectura Hexagonal (ADR-003) ya aísla la persistencia detrás de `IncidentRepositoryPort` y la selecciona con `DATABASE_URL`; la Constitución exige un ADR previo para cambiar o añadir motor.
- Las pruebas de aceptación deben seguir siendo rápidas y ejecutarse sin daemon Docker ni red (Constitución §V).
- El cálculo de SLA depende de fechas locales sin zona y de comparaciones exactas; ambos motores deben devolver los mismos instantes.
- Se mantiene la prohibición de ORMs pesados.

La decisión es difícil de revertir porque fija el motor de producción, la dependencia de un driver externo y la topología de despliegue sobre la que se construirán los siguientes hitos.

---

## 2. Opciones Consideradas

1. **Opción A — Seguir solo con SQLite, con el archivo en un volumen del contenedor**:
   - *Ventajas*: cero dependencias nuevas; un solo contenedor; sin red entre servicios; el código y ADR-001 no cambian.
   - *Desventajas*: no es una base dedicada (la base comparte ciclo de vida con la aplicación); una sola instancia de escritura; volúmenes compartidos entre réplicas corrompen o bloquean el archivo; no hay conectividad real que verificar, así que el chequeo de salud no aporta información operativa.
2. **Opción B — Persistencia dual SQLite/PostgreSQL con driver `psycopg` sin ORM, elegida por `DATABASE_URL`, y topología de dos contenedores con Docker Compose (`api` + `db` `postgres:16-alpine`)**:
   - *Ventajas*: base relacional dedicada con su propio ciclo de vida, volumen persistente y healthcheck; transacciones y concurrencia reales; SQLite queda para desarrollo y pruebas sin contenedores; el adaptador nuevo es otro implementador del puerto existente y el núcleo no cambia; sin ORM se conserva el control del SQL que pedía ADR-001.
   - *Desventajas*: una dependencia binaria nueva (`psycopg[binary]`); hay que mantener dos dialectos SQL en paralelo (`?` vs `%s`, `INSERT OR REPLACE` vs `ON CONFLICT`); la paridad entre motores debe vigilarse con pruebas; operar Compose exige Docker en las máquinas que lo ejecuten.
3. **Opción C — PostgreSQL con un ORM (SQLAlchemy) para abstraer ambos dialectos**:
   - *Ventajas*: un solo modelo para ambos motores; migraciones con herramientas maduras (Alembic).
   - *Desventajas*: contradice la prohibición de ORMs de la Constitución y ADR-001; duplica el modelo de dominio en clases mapeadas; oculta el SQL cuyas optimizaciones (índices, sin N+1) se decidieron explícitamente.

---

## 3. Decisión Arquitectónica

Se adopta la **Opción B**. Es la única que cumple el objetivo de una base dedicada con conectividad verificable sin romper la prohibición de ORM ni la velocidad de las pruebas locales. La Arquitectura Hexagonal convierte el cambio en un adaptador secundario más, seleccionado en un único punto (`DATABASE_URL`: `postgresql://…` → PostgreSQL; `sqlite:///…` o ausencia → SQLite, por defecto en memoria).

Para que los dos motores sean intercambiables sin ambigüedad temporal, las fechas se guardan en ambos como **texto ISO 8601** en hora local de Operaciones, en lugar de usar `TIMESTAMP`/`TIMESTAMPTZ` en PostgreSQL. Así el orden lexicográfico coincide con el cronológico y el dominio recibe el mismo `datetime` naive desde cualquier motor.

```mermaid
flowchart LR
    subgraph compose["Docker Compose"]
        subgraph api["contenedor api (python:3.12-slim + uv)"]
            IN["Adaptadores primarios REST / CLI"] --> CORE["IncidentService + dominio"]
            CORE --> PORT["IncidentRepositoryPort"]
            PG["Adaptador PostgreSQL (psycopg)"] -. implementa .-> PORT
            SQ["Adaptador SQLite (desarrollo y pruebas)"] -. implementa .-> PORT
        end
        db[("contenedor db postgres:16-alpine + volumen")]
        PG -- "DATABASE_URL postgresql://…@db" --> db
    end
```

---

## 4. Consecuencias y Trade-offs

- **Positivas**: la base de producción sobrevive a reinicios y reemplazos de la imagen de la aplicación; el chequeo de salud mide una conexión real; el despliegue es reproducible con un solo comando; el dominio, la aplicación y los adaptadores primarios no cambian; las pruebas siguen corriendo en milisegundos sobre SQLite.
- **Negativas / Trade-offs**: se asume un driver binario externo y dos implementaciones SQL que deben mantenerse equivalentes (mitigado con una prueba de contrato del puerto para ambos motores); guardar fechas como texto renuncia a las funciones de fecha nativas de PostgreSQL; las pruebas automáticas no ejercitan PostgreSQL real salvo que haya un servidor disponible, así que la paridad completa se valida en el entorno con contenedores.
