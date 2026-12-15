"""Adaptador secundario SQLite que implementa `IncidentRepositoryPort`.

Conserva la persistencia optimizada de la Semana 1 (`docs/adr/001-optimizacion-consulta-incidentes.md`):
1. Filtra en SQLite por estados activos (y componente, si se indica) con una sola
   consulta parametrizada, sin escanear toda la tabla en Python.
2. Sin consultas N+1: la política de SLA se resuelve con un `INNER JOIN sla_policies`
   en la misma sentencia (descarta severidades sin política).
3. Usa el índice compuesto `idx_incidents_component_status (component, status)`.
4. Detecta duplicados abiertos con `idx_incidents_dup_key (duplicate_group_key, status)` (Hito 003).

También expone el benchmark heredado:
`uv run python -m src.adapters.outbound.sqlite_repository --records 10000`.
"""

import argparse
from datetime import datetime, timedelta
import json
import sqlite3
import time
from typing import List, Optional

from src.domain.models import ACTIVE_STATUSES, OPEN_STATUSES, Incident, SeverityLevel
from src.domain.sla_calculator import SLA_POLICY_TABLE

# Semana 5 (V4, ruff S608): todas las consultas son literales estáticos; solo los valores van como
# parámetros. Las listas de estados viajan como un único parámetro JSON (`json_each`).


class SQLiteIncidentRepository:
    """Gestiona la persistencia de incidentes y políticas de SLA en SQLite."""

    def __init__(self, db_path: str = ":memory:") -> None:
        # `check_same_thread=False`: FastAPI puede atender en hilos distintos al que creó la conexión.
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        cursor = self.conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS sla_policies (
                severity TEXT PRIMARY KEY,
                max_resolution_minutes INTEGER NOT NULL,
                operates_24x7 INTEGER NOT NULL
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS incidents (
                incident_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                component TEXT NOT NULL,
                severity TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                resolved_at TEXT,
                duplicate_group_key TEXT,
                recommended_team TEXT
            )
            """
        )
        # Migración ligera: bases creadas en el Hito 002 no tienen `recommended_team`.
        columns = {row["name"] for row in cursor.execute("PRAGMA table_info(incidents)")}
        if "recommended_team" not in columns:
            cursor.execute("ALTER TABLE incidents ADD COLUMN recommended_team TEXT")
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_incidents_component_status
            ON incidents (component, status)
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_incidents_dup_key
            ON incidents (duplicate_group_key, status)
            """
        )
        for rule in SLA_POLICY_TABLE.values():
            cursor.execute(
                """
                INSERT OR REPLACE INTO sla_policies (severity, max_resolution_minutes, operates_24x7)
                VALUES (?, ?, ?)
                """,
                (rule.severity, rule.max_resolution_minutes, 1 if rule.operates_24x7 else 0),
            )
        self.conn.commit()

    @staticmethod
    def _to_incident(row: sqlite3.Row) -> Incident:
        return Incident(
            incident_id=row["incident_id"],
            title=row["title"],
            component=row["component"],
            severity=row["severity"],
            status=row["status"],
            created_at=datetime.fromisoformat(row["created_at"]),
            resolved_at=(
                datetime.fromisoformat(row["resolved_at"]) if row["resolved_at"] else None
            ),
            duplicate_group_key=row["duplicate_group_key"],
            recommended_team=row["recommended_team"],
        )

    # --- IncidentRepositoryPort -------------------------------------------------

    def save_incident(self, incident: Incident) -> None:
        self.conn.execute(
            """
            INSERT OR REPLACE INTO incidents
            (incident_id, title, component, severity, status, created_at, resolved_at,
             duplicate_group_key, recommended_team)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                incident.incident_id,
                incident.title,
                incident.component,
                incident.severity,
                incident.status,
                incident.created_at.isoformat(),
                incident.resolved_at.isoformat() if incident.resolved_at else None,
                incident.duplicate_group_key,
                incident.recommended_team,
            ),
        )
        self.conn.commit()

    def get_incident(self, incident_id: str) -> Optional[Incident]:
        row = self.conn.execute(
            """
            SELECT i.incident_id, i.title, i.component, i.severity, i.status,
                   i.created_at, i.resolved_at, i.duplicate_group_key, i.recommended_team
            FROM incidents i
            WHERE i.incident_id = ?
            """,
            (incident_id,),
        ).fetchone()
        return self._to_incident(row) if row else None

    def find_open_duplicates(
        self, duplicate_group_key: str, exclude_incident_id: Optional[str] = None
    ) -> List[Incident]:
        rows = self.conn.execute(
            """
            SELECT i.incident_id, i.title, i.component, i.severity, i.status,
                   i.created_at, i.resolved_at, i.duplicate_group_key, i.recommended_team
            FROM incidents i
            WHERE i.duplicate_group_key = ?
              AND i.status IN (SELECT value FROM json_each(?))
              AND i.incident_id <> ?
            ORDER BY i.created_at, i.incident_id
            """,
            (duplicate_group_key, json.dumps(list(OPEN_STATUSES)), exclude_incident_id or ""),
        ).fetchall()
        return [self._to_incident(row) for row in rows]

    def list_active_incidents(self, component_filter: Optional[str] = None) -> List[Incident]:
        rows = self.conn.execute(
            """
            SELECT i.incident_id, i.title, i.component, i.severity, i.status,
                   i.created_at, i.resolved_at, i.duplicate_group_key, i.recommended_team
            FROM incidents i
            INNER JOIN sla_policies p ON p.severity = i.severity
            WHERE i.status IN (SELECT value FROM json_each(?))
              AND (? IS NULL OR i.component = ?)
            ORDER BY i.created_at, i.incident_id
            """,
            (json.dumps(list(ACTIVE_STATUSES)), component_filter, component_filter),
        ).fetchall()
        return [self._to_incident(row) for row in rows]

    def check_health(self) -> bool:
        try:
            return self.conn.execute("SELECT 1").fetchone()[0] == 1
        except sqlite3.Error:
            return False

    # --- Utilidades de benchmark (Semana 1) -------------------------------------

    def seed_synthetic_incidents(self, total_records: int = 10000) -> None:
        """Puebla la base de datos con registros sintéticos para pruebas de rendimiento."""
        components = [
            "payments-gateway",
            "auth-identity",
            "database-cluster",
            "reporting-api",
            "frontend-ui",
        ]
        severities: List[SeverityLevel] = ["P0", "P1", "P2", "P3"]
        statuses = ["RESOLVED", "RESOLVED", "RESOLVED", "OPEN", "IN_PROGRESS"]
        base_time = datetime(2026, 11, 1, 8, 0, 0)

        rows = []
        for idx in range(1, total_records + 1):
            sev = severities[idx % len(severities)]
            status = statuses[(idx * 3 + idx // 5) % len(statuses)]
            comp = components[idx % len(components)]
            created = base_time + timedelta(minutes=((idx - 1) % 10000 + 1) * 2)
            resolved = (created + timedelta(minutes=45)).isoformat() if status == "RESOLVED" else None
            rows.append(
                (
                    f"INC-{idx:05d}",
                    f"Reporte sintético #{idx} en {comp}",
                    comp,
                    sev,
                    status,
                    created.isoformat(),
                    resolved,
                )
            )

        self.conn.executemany(
            """
            INSERT OR REPLACE INTO incidents
            (incident_id, title, component, severity, status, created_at, resolved_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        self.conn.commit()


def _run_benchmark() -> None:
    parser = argparse.ArgumentParser(description="Benchmark de consultas en SQLiteIncidentRepository")
    parser.add_argument("--records", type=int, default=10000, help="Cantidad de registros a sembrar")
    parser.add_argument(
        "--iterations", type=int, default=20, help="Número de consultas consecutivas a medir"
    )
    args = parser.parse_args()

    repo = SQLiteIncidentRepository()
    print(f"Sembrando {args.records} incidentes en SQLite en memoria...")
    repo.seed_synthetic_incidents(total_records=args.records)

    start = time.perf_counter()
    found_count = 0
    for _ in range(args.iterations):
        found_count = len(repo.list_active_incidents(component_filter="payments-gateway"))
    elapsed_ms = (time.perf_counter() - start) * 1000

    print("=== Resultado del Benchmark (consulta optimizada, ADR-001) ===")
    print(f"Incidentes activos encontrados para 'payments-gateway': {found_count}")
    print(f"Tiempo total ({args.iterations} ejecuciones sobre {args.records} filas): {elapsed_ms:.2f} ms")
    print(f"Promedio por consulta: {elapsed_ms / args.iterations:.2f} ms")
    print(
        "Consulta: una sola sentencia parametrizada filtrada por componente y estado, "
        "con INNER JOIN a `sla_policies` y sin consultas N+1."
    )


if __name__ == "__main__":
    _run_benchmark()
