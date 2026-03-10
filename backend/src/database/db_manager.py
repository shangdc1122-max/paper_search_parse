"""SQLite manager for storing scraped paper metadata."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Iterable, List, Optional

from loguru import logger


DB_SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    arxiv_id TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    authors TEXT NOT NULL,
    abstract TEXT NOT NULL,
    published_date TEXT,
    pdf_link TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


@contextmanager
def get_connection(db_path: str) -> Generator[sqlite3.Connection, None, None]:
    """Provide a SQLite connection with row factory enabled."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db(db_path: str) -> None:
    """Initialize database schema if not present."""
    with get_connection(db_path) as conn:
        conn.executescript(DB_SCHEMA)
        conn.commit()
        logger.info("Database initialized", db_path=db_path)


def insert_papers(db_path: str, records: Iterable[dict]) -> int:
    """Insert paper records; ignore duplicates by arxiv_id.

    Returns the count of successfully inserted rows.
    """
    sql = (
        "INSERT INTO papers (arxiv_id, title, authors, abstract, published_date, pdf_link) "
        "VALUES (:arxiv_id, :title, :authors, :abstract, :published_date, :pdf_link) "
        "ON CONFLICT(arxiv_id) DO NOTHING"
    )
    inserted = 0
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        for record in records:
            payload = {
                "arxiv_id": record.get("id"),
                "title": record.get("title", ""),
                "authors": ", ".join(record.get("authors", [])),
                "abstract": record.get("abstract", ""),
                "published_date": record.get("published_date"),
                "pdf_link": record.get("pdf_link", ""),
            }
            try:
                cursor.execute(sql, payload)
                inserted += cursor.rowcount
            except sqlite3.Error as exc:
                logger.warning("Failed to insert paper", arxiv_id=payload["arxiv_id"], error=str(exc))
        conn.commit()
    logger.info("Insert completed", inserted=inserted)
    return inserted


def fetch_latest_papers(db_path: str, limit: int = 20) -> List[dict]:
    """Fetch latest papers ordered by creation time descending."""
    query = "SELECT arxiv_id, title, authors, abstract, published_date, pdf_link FROM papers ORDER BY created_at DESC LIMIT ?"
    with get_connection(db_path) as conn:
        rows = conn.execute(query, (limit,)).fetchall()
    return [dict(row) for row in rows]


def fetch_paper(db_path: str, arxiv_id: str) -> Optional[dict]:
    """Fetch a single paper by arXiv identifier."""
    query = "SELECT arxiv_id, title, authors, abstract, published_date, pdf_link FROM papers WHERE arxiv_id = ?"
    with get_connection(db_path) as conn:
        row = conn.execute(query, (arxiv_id,)).fetchone()
    return dict(row) if row else None


__all__ = ["init_db", "insert_papers", "fetch_latest_papers", "fetch_paper", "get_connection"]
