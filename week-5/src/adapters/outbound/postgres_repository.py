"""Adaptador secundario PostgreSQL que implementa `IncidentRepositoryPort` (ADR-004).

- Driver `psycopg` (v3) sin ORM: SQL escrito a mano, parametrizado con `%s`, filas como
  diccionarios (`dict_row`) y `INSERT ... ON CONFLICT DO UPDATE` para el upsert.
- Mismas tablas e índices que el adaptador SQLite; fechas en TEXT ISO 8601 (hora local de
  Operaciones) para que ambos motores devuelvan los mismos instantes.
- Conexión perezosa: el servicio arranca aunque la base no esté lista; ante un error de
  conexión se descarta y se reintenta en la siguiente llamada (`/health` pasa de 503 a 200 solo).
"""

from datetime import datetime
import threading
from typing import Any, List, Optional, Sequence

import psycopg
from psycopg.rows import dict_row

from src.domain.models import ACTIVE_STATUSES, OPEN_STATUSES, Incident
from src.domain.sla_calculator import SLA_POLICY_TABLE

CONNECT_TIMEOUT_SECONDS = 3

# Semana 5 (V4, ruff S608): consultas literales estáticas; los valores van siempre como parámetros.

_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS sla_policies (
        severity TEXT PRIMARY KEY,
        max_resolution_minutes INTEGER NOT NULL,
        operates_24x7 BOOLEAN NOT NULL
    )
    """,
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
    """,
    "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS recommended_team TEXT",
    "CREATE INDEX IF NOT EXISTS idx_incidents_component_status ON incidents (component, status)",
    "CREATE INDEX IF NOT EXISTS idx_incidents_dup_key ON incidents (duplicate_group_key, status)",
)


class PostgresIncidentRepository:
    """Persistencia de incidentes en PostgreSQL con `psycopg`, sin ORM."""

    def __init__(self, dsn: str, connect_timeout: int = CONNECT_TIMEOUT_SECONDS) -> None:
        self._dsn = dsn
        self._connect_timeout = connect_timeout
        self._conn: Optional[psycopg.Connection] = None
        self._lock = threading.Lock()

    # --- Conexión ----------------------------------------------------------------

    def _connection(self) -> psycopg.Connection:
        with self._lock:
            if self._conn is None or self._conn.closed:
                conn = psycopg.connect(
                    self._dsn,
                    autocommit=True,
                    row_factory=dict_row,
                    connect_timeout=self._connect_timeout,
                )
                self._init_schema(conn)
                self._conn = conn
            return self._conn

    def _discard_connection(self) -> None:
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.close()
                finally:
                    self._conn = None

    def _execute(self, sql: str, params: Sequence[Any] = ()) -> psycopg.Cursor:
        try:
            return self._connection().execute(sql, params)
        except psycopg.OperationalError:
            self._discard_connection()
            raise

    @staticmethod
    def _init_schema(conn: psycopg.Connection) -> None:
        with conn.transaction():
            for statement in _SCHEMA_STATEMENTS:
                conn.execute(statement)
            for rule in SLA_POLICY_TABLE.values():
                conn.execute(
                    """
                    INSERT INTO sla_policies (severity, max_resolution_minutes, operates_24x7)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (severity) DO UPDATE SET
                        max_resolution_minutes = EXCLUDED.max_resolution_minutes,
                        operates_24x7 = EXCLUDED.operates_24x7
                    """,
                    (rule.severity, rule.max_resolution_minutes, rule.operates_24x7),
                )

    @staticmethod
    def _to_incident(row: dict) -> Incident:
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
        self._execute(
            """
            INSERT INTO incidents
            (incident_id, title, component, severity, status, created_at, resolved_at,
             duplicate_group_key, recommended_team)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (incident_id) DO UPDATE SET
                title = EXCLUDED.title,
                component = EXCLUDED.component,
                severity = EXCLUDED.severity,
                status = EXCLUDED.status,
                created_at = EXCLUDED.created_at,
                resolved_at = EXCLUDED.resolved_at,
                duplicate_group_key = EXCLUDED.duplicate_group_key,
                recommended_team = EXCLUDED.recommended_team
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

    def get_incident(self, incident_id: str) -> Optional[Incident]:
        row = self._execute(
            """
            SELECT i.incident_id, i.title, i.component, i.severity, i.status,
                   i.created_at, i.resolved_at, i.duplicate_group_key, i.recommended_team
            FROM incidents i
            WHERE i.incident_id = %s
            """,
            (incident_id,),
        ).fetchone()
        return self._to_incident(row) if row else None

    def find_open_duplicates(
        self, duplicate_group_key: str, exclude_incident_id: Optional[str] = None
    ) -> List[Incident]:
        rows = self._execute(
            """
            SELECT i.incident_id, i.title, i.component, i.severity, i.status,
                   i.created_at, i.resolved_at, i.duplicate_group_key, i.recommended_team
            FROM incidents i
            WHERE i.duplicate_group_key = %s
              AND i.status = ANY(%s)
              AND i.incident_id <> %s
            ORDER BY i.created_at, i.incident_id
            """,
            (duplicate_group_key, list(OPEN_STATUSES), exclude_incident_id or ""),
        ).fetchall()
        return [self._to_incident(row) for row in rows]

    def list_active_incidents(self, component_filter: Optional[str] = None) -> List[Incident]:
        rows = self._execute(
            """
            SELECT i.incident_id, i.title, i.component, i.severity, i.status,
                   i.created_at, i.resolved_at, i.duplicate_group_key, i.recommended_team
            FROM incidents i
            INNER JOIN sla_policies p ON p.severity = i.severity
            WHERE i.status = ANY(%s)
              AND (%s::text IS NULL OR i.component = %s)
            ORDER BY i.created_at, i.incident_id
            """,
            (list(ACTIVE_STATUSES), component_filter, component_filter),
        ).fetchall()
        return [self._to_incident(row) for row in rows]

    def check_health(self) -> bool:
        try:
            row = self._execute("SELECT 1 AS ok").fetchone()
            return row is not None and row["ok"] == 1
        except psycopg.Error:
            self._discard_connection()
            return False
