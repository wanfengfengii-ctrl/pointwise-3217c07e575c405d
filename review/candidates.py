from dataclasses import asdict, dataclass
import sqlite3

from contracts import identifier, object_fields, positive_integer
from draft.lines import require_line
from draft.revisions import require_frozen_revision
from review.coverage import occurrences_covering_line
from review.observations import observations_by_occurrence


@dataclass(frozen=True)
class Candidate:
    revision: int
    occurrence: str
    occurrence_order: int
    clip_id: str
    source: str
    heard_text: str


def list_candidates(db: sqlite3.Connection, revision: int, line_id: str) -> tuple[Candidate, ...]:
    require_frozen_revision(db, revision)
    require_line(db, revision, line_id)
    covered = occurrences_covering_line(db, revision, line_id)
    if not covered:
        return ()
    return tuple(
        Candidate(**asdict(observation))
        for observation in observations_by_occurrence(db, revision)
        if observation.occurrence in covered
    )


def get_candidates(db: sqlite3.Connection, payload: dict) -> dict:
    request = object_fields(payload, "candidates", "revision", "line_id")
    revision = positive_integer(request["revision"], "revision")
    line_id = identifier(request["line_id"], "line_id")
    return {
        "revision": revision,
        "line_id": line_id,
        "candidates": [asdict(candidate) for candidate in list_candidates(db, revision, line_id)],
    }
