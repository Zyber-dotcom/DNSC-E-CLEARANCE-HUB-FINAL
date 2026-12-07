"""Database helpers: open connections and create the tables."""
import sqlite3
from pathlib import Path

from . import config

SCHEMA_FILE = Path(__file__).resolve().parent / "schema.sql"


def get_connection(db_path=None):
    """Open a connection to the database (the Hub's own file unless a path is given)."""
    conn = sqlite3.connect(db_path or config.DATABASE_PATH)
    conn.row_factory = sqlite3.Row          # lets us read columns by name
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite ignores foreign keys unless told
    return conn


def init_db(db_path=None):
    """Create all tables from schema.sql. Safe to run more than once."""
    schema = SCHEMA_FILE.read_text(encoding="utf-8")
    conn = get_connection(db_path)
    try:
        conn.executescript(schema)
        conn.commit()
    finally:
        conn.close()