from dataclasses import dataclass
import sqlite3


@dataclass(frozen=True)
class FormalClaim:
    revision: int
    line_id: str
    occurrence: str


def initialize_claims(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS formal_claims (
            revision INTEGER NOT NULL,
            line_id TEXT NOT NULL,
            occurrence TEXT NOT NULL,
            PRIMARY KEY (revision, line_id),
            UNIQUE (revision, occurrence),
            FOREIGN KEY (revision, occurrence, line_id)
                REFERENCES named_coverage(revision, occurrence, line_id)
        )
    ''')


def insert_formal_claim(db: sqlite3.Connection, claim: FormalClaim) -> None:
    db.execute('''
        INSERT INTO formal_claims (revision, line_id, occurrence) VALUES (?, ?, ?)
    ''', (claim.revision, claim.line_id, claim.occurrence))


def claimed_occurrences(db: sqlite3.Connection, revision: int) -> frozenset[str]:
    rows = db.execute("SELECT occurrence FROM formal_claims WHERE revision = ?", (revision,))
    return frozenset(row["occurrence"] for row in rows)


def issued_line_ids(db: sqlite3.Connection, revision: int) -> frozenset[str]:
    rows = db.execute("SELECT line_id FROM formal_claims WHERE revision = ?", (revision,))
    return frozenset(row["line_id"] for row in rows)
