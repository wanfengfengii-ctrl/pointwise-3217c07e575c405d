from dataclasses import dataclass
import sqlite3

from contracts import BusinessError


@dataclass(frozen=True)
class FrozenRevision:
    revision: int
    title: str


def initialize_revisions(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS revisions (
            revision INTEGER PRIMARY KEY,
            title TEXT NOT NULL
        )
    ''')


def insert_frozen_revision(db: sqlite3.Connection, title: str) -> FrozenRevision:
    cursor = db.execute("INSERT INTO revisions (title) VALUES (?)", (title,))
    return FrozenRevision(cursor.lastrowid, title)


def require_frozen_revision(db: sqlite3.Connection, revision: int) -> FrozenRevision:
    row = db.execute(
        "SELECT revision, title FROM revisions WHERE revision = ?", (revision,)
    ).fetchone()
    if row is None:
        raise BusinessError(404, "revision_not_found", revision=revision)
    return FrozenRevision(row["revision"], row["title"])
