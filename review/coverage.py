import sqlite3

from contracts import BusinessError, unique_identifiers


def initialize_coverage(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS named_coverage (
            revision INTEGER NOT NULL,
            occurrence TEXT NOT NULL,
            line_id TEXT NOT NULL,
            PRIMARY KEY (revision, occurrence, line_id),
            FOREIGN KEY (revision, occurrence) REFERENCES observations(revision, occurrence),
            FOREIGN KEY (revision, line_id) REFERENCES script_lines(revision, line_id)
        )
    ''')
    db.execute('''
        CREATE INDEX IF NOT EXISTS named_coverage_by_line
        ON named_coverage (revision, line_id, occurrence)
    ''')


def validate_named_coverage(raw_lines, allowed_lines: tuple[str, ...]) -> tuple[str, ...]:
    actual = unique_identifiers(raw_lines, "line_ids", nonempty=True)
    allowed = set(allowed_lines)
    outside = [line_id for line_id in actual if line_id not in allowed]
    if outside:
        raise BusinessError(400, "coverage_outside_clip", line_ids=outside)
    return actual


def insert_named_coverage(
    db: sqlite3.Connection, revision: int, occurrence: str, line_ids: tuple[str, ...]
) -> None:
    db.executemany('''
        INSERT INTO named_coverage (revision, occurrence, line_id) VALUES (?, ?, ?)
    ''', ((revision, occurrence, line_id) for line_id in line_ids))


def occurrences_covering_line(db: sqlite3.Connection, revision: int, line_id: str) -> frozenset[str]:
    rows = db.execute('''
        SELECT occurrence FROM named_coverage WHERE revision = ? AND line_id = ?
    ''', (revision, line_id))
    return frozenset(row["occurrence"] for row in rows)
