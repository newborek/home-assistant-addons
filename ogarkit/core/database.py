import os
import sqlite3
from contextlib import contextmanager
from modules import MODULES

DB = os.environ.get("OGARKIT_DB", "/data/ogarkit.db")

@contextmanager
def connection():
    db = sqlite3.connect(DB, timeout=15)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            yield db
    finally:
        db.close()

def init():
    os.makedirs(os.path.dirname(os.path.abspath(DB)), exist_ok=True)
    with connection() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY)")
        db.execute("CREATE TABLE IF NOT EXISTS modules (slug TEXT PRIMARY KEY, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)))")
        db.execute("INSERT OR IGNORE INTO schema_version VALUES (1)")
        db.executemany("INSERT OR IGNORE INTO modules VALUES (?,?)",
                       [(slug, int(slug != 'dokumentator')) for slug in MODULES])
