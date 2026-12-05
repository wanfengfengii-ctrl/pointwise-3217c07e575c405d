from dataclasses import asdict, dataclass
import sqlite3

from contracts import BusinessError, identifier, object_fields, positive_integer, text
from review.coverage import insert_named_coverage, validate_named_coverage
from review.playback import verify_playback_source


@dataclass(frozen=True)
class Observation:
    revision: int
    occurrence: str
    occurrence_order: int
    clip_id: str
    source: str
    heard_text: str


def initialize_observations(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS observations (
            occurrence_order INTEGER PRIMARY KEY,
            revision INTEGER NOT NULL,
            occurrence TEXT NOT NULL,
            clip_id TEXT NOT NULL,
            source TEXT NOT NULL,
            heard_text TEXT NOT NULL,
            UNIQUE (revision, occurrence),
            FOREIGN KEY (revision, clip_id) REFERENCES clips(revision, clip_id)
        )
    ''')


def register_observation(db: sqlite3.Connection, payload: dict) -> dict:
    request = object_fields(payload, "listen", "revision", "clip", "occurrence", "heard_text", "line_ids")
    revision = positive_integer(request["revision"], "revision")
    occurrence = identifier(request["occurrence"], "occurrence")
    heard_text = text(request["heard_text"], "heard_text")
    source = verify_playback_source(db, revision, request["clip"])
    coverage = validate_named_coverage(request["line_ids"], source.allowed_lines)

    if _find_row(db, revision, occurrence) is not None:
        raise BusinessError(409, "occurrence_exists", revision=revision, occurrence=occurrence)
    cursor = db.execute('''
        INSERT INTO observations (revision, occurrence, clip_id, source, heard_text)
        VALUES (?, ?, ?, ?, ?)
    ''', (revision, occurrence, source.clip_id, source.source, heard_text))
    insert_named_coverage(db, revision, occurrence, coverage)
    observation = Observation(revision, occurrence, cursor.lastrowid, source.clip_id, source.source, heard_text)
    return {**asdict(observation), "line_ids": list(coverage)}


def _find_row(db: sqlite3.Connection, revision: int, occurrence: str) -> sqlite3.Row | None:
    return db.execute('''
        SELECT * FROM observations WHERE revision = ? AND occurrence = ?
    ''', (revision, occurrence)).fetchone()


def require_observation(db: sqlite3.Connection, revision: int, occurrence: str) -> Observation:
    row = _find_row(db, revision, occurrence)
    if row is None:
        raise BusinessError(404, "observation_not_found", revision=revision, occurrence=occurrence)
    return Observation(**dict(row))


def observations_by_occurrence(db: sqlite3.Connection, revision: int) -> tuple[Observation, ...]:
    rows = db.execute('''
        SELECT observation.* FROM observations AS observation
        JOIN clips AS clip USING (revision, clip_id)
        WHERE observation.revision = ? AND clip.available = 1
        ORDER BY observation.occurrence_order
    ''', (revision,))
    return tuple(Observation(**dict(row)) for row in rows)
