"""Índice semántico de incidentes sobre PostgreSQL + pgvector con embeddings de Gemini (Semana 3)."""

from typing import Any, Callable, List, Optional, Sequence

import psycopg
from pgvector.psycopg import register_vector

from src.domain.models import OPEN_STATUSES, Incident, SimilarIncidentMatch

EMBEDDING_DIM = 768


def gemini_embedder(model: str = "gemini-embedding-001") -> Callable[[str], Sequence[float]]:
    """Devuelve una función texto→vector con GoogleGenerativeAIEmbeddings (import perezoso)."""
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    client = GoogleGenerativeAIEmbeddings(model=model, output_dimensionality=EMBEDDING_DIM)
    return client.embed_query


class PgVectorIncidentSemanticStore:
    """Implementa `IncidentSemanticSearchPort` con distancia coseno de pgvector."""

    def __init__(self, database_url: str, embed: Callable[[str], Sequence[float]]) -> None:
        self._url = database_url
        self._embed = embed
        with self._connect() as conn:
            conn.execute(
                f"""CREATE TABLE IF NOT EXISTS incident_embeddings (
                    incident_id TEXT PRIMARY KEY, title TEXT NOT NULL, component TEXT NOT NULL,
                    status TEXT NOT NULL, snippet TEXT NOT NULL, embedding vector({EMBEDDING_DIM}) NOT NULL)"""
            )

    def _connect(self) -> Any:
        conn = psycopg.connect(self._url, autocommit=True)
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        register_vector(conn)
        return conn

    def index_incident(self, incident: Incident, raw_text: str) -> None:
        import numpy as np

        vector = np.array(self._embed(f"{incident.title}\n{raw_text}"), dtype=np.float32)
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO incident_embeddings VALUES (%s,%s,%s,%s,%s,%s)
                ON CONFLICT (incident_id) DO UPDATE SET status = EXCLUDED.status,
                embedding = EXCLUDED.embedding, snippet = EXCLUDED.snippet""",
                (incident.incident_id, incident.title, incident.component, incident.status,
                 raw_text[:200], vector),
            )

    def search_similar(
        self,
        query: str,
        limit: int = 5,
        only_open: bool = True,
        exclude_incident_id: Optional[str] = None,
        min_similarity: float = 0.0,
    ) -> List[SimilarIncidentMatch]:
        import numpy as np

        vector = np.array(self._embed(query), dtype=np.float32)
        statuses = list(OPEN_STATUSES) if only_open else ["OPEN", "IN_PROGRESS", "ESCALATION_REQUIRED", "RESOLVED"]
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT incident_id, title, component, status, 1 - (embedding <=> %s) AS sim, snippet
                FROM incident_embeddings WHERE status = ANY(%s) AND incident_id <> %s
                ORDER BY embedding <=> %s LIMIT %s""",
                (vector, statuses, exclude_incident_id or "", vector, limit),
            ).fetchall()
        return [
            SimilarIncidentMatch(r[0], r[1], r[2], r[3], round(float(r[4]), 4), r[5])
            for r in rows
            if float(r[4]) >= min_similarity
        ]
