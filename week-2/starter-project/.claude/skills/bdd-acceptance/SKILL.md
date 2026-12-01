---
name: bdd-acceptance
description: Cómo redactar escenarios BDD Given/When/Then en spec.md y convertirlos 1:1 en pruebas de aceptación pytest (TestClient y CliRunner) para IncidentOps. Úsala al escribir o revisar un spec.md, al generar tasks de pruebas o al crear archivos en tests/.
---

# Escenarios BDD y pruebas de aceptación

## 1. Redactar escenarios en `spec.md` (estilo Dan North)

- Un escenario = un comportamiento observable. Título corto en lenguaje de negocio.
- `Given` contexto, `When` una única acción del usuario, `Then` resultado observable; `And` para encadenar.
- Usa el vocabulario ubicuo del dominio: *incidente activo*, *severidad P0–P3*, *componente*, *incumplió su SLA*, *requiere escalamiento*, *equipo recomendado*, *clave de duplicado*.
- **Prohibido** en `spec.md`: nombres de clases o funciones Python, tablas o columnas SQL, librerías. Sí se permiten valores de contrato acordados (ruta HTTP, código de estado, nombre del subcomando, campos JSON) cuando la clarificación los fijó.
- Incluye siempre: camino feliz, filtro o variante, caso vacío o borde, entrada inválida y paridad en la terminal.
- Usa datos concretos y deterministas (identificadores, fechas, instante de referencia), nunca "ahora".

## 2. Mapear cada escenario a una prueba

- Archivo por especificación: `tests/test_spec_<NNN>_<tema>.py`.
- Una función por escenario: `test_bdd_escenario_<n>_<descripcion_corta>`; los comentarios `# Given`, `# When`, `# Then` reproducen el texto del escenario.
- REST: `fastapi.testclient.TestClient(create_app(IncidentService(repo)))`.
- CLI: `typer.testing.CliRunner().invoke(app, [...])`; verifica `exit_code` y `json.loads(result.stdout)`.
- Paridad: en el escenario de terminal compara el JSON de la CLI con el cuerpo de la respuesta REST.
- **Almacenamiento aislado**: cada prueba usa su propia base SQLite en `tmp_path` (fixtures en `tests/conftest.py`). Para la CLI, apunta `DATABASE_URL` a esa base con `monkeypatch.setenv`. Nunca compartas estado entre pruebas ni uses la base por defecto.
- Fija el instante de referencia (`reference_time`) para que los minutos de SLA sean exactos.

## 3. Verificar

`uv run pytest -v` debe mostrar cada `test_bdd_*` en `PASSED`. Si un escenario no tiene prueba, o una prueba no corresponde a ningún escenario, corrige el desajuste antes de cerrar el hito.
