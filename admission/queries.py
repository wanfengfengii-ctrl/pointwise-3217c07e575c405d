import sqlite3

from admission.commitments import Commitment, approved_commitments
from issue.claims import issued_line_ids


def pending_commitments(db: sqlite3.Connection, revision: int) -> tuple[Commitment, ...]:
    issued = issued_line_ids(db, revision)
    return tuple(commitment for commitment in approved_commitments(db, revision) if commitment.line_id not in issued)


def find_pending_commitment(
    db: sqlite3.Connection, revision: int, line_id: str
) -> Commitment | None:
    return next(
        (commitment for commitment in pending_commitments(db, revision) if commitment.line_id == line_id),
        None,
    )
