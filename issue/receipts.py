from dataclasses import asdict, dataclass
import sqlite3

from issue.claims import FormalClaim
from review.observations import Observation


@dataclass(frozen=True)
class FirstReceipt:
    revision: int
    line_id: str
    request_no: str
    receipt_no: str
    occurrence: str
    occurrence_order: int
    clip_id: str
    source: str


def initialize_receipts(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS first_receipts (
            request_no TEXT NOT NULL PRIMARY KEY,
            receipt_no TEXT NOT NULL UNIQUE,
            revision INTEGER NOT NULL,
            line_id TEXT NOT NULL,
            occurrence TEXT NOT NULL,
            occurrence_order INTEGER NOT NULL,
            clip_id TEXT NOT NULL,
            source TEXT NOT NULL,
            UNIQUE (revision, line_id),
            FOREIGN KEY (revision, line_id) REFERENCES formal_claims(revision, line_id)
        )
    ''')


def insert_first_receipt(
    db: sqlite3.Connection, request_no: str, claim: FormalClaim, observation: Observation
) -> FirstReceipt:
    if (claim.revision, claim.occurrence) != (observation.revision, observation.occurrence):
        raise ValueError("The receipt source must be the formally claimed observation")
    receipt = FirstReceipt(
        claim.revision, claim.line_id, request_no, f"first:{request_no}",
        observation.occurrence, observation.occurrence_order, observation.clip_id, observation.source,
    )
    db.execute('''
        INSERT INTO first_receipts (
            revision, line_id, request_no, receipt_no, occurrence, occurrence_order, clip_id, source
        ) VALUES (
            :revision, :line_id, :request_no, :receipt_no, :occurrence, :occurrence_order, :clip_id, :source
        )
    ''', asdict(receipt))
    return receipt


def find_receipt_by_number(db: sqlite3.Connection, request_no: str) -> FirstReceipt | None:
    row = db.execute("SELECT * FROM first_receipts WHERE request_no = ?", (request_no,)).fetchone()
    return None if row is None else FirstReceipt(**dict(row))


def receipts_for_revision(db: sqlite3.Connection, revision: int) -> tuple[FirstReceipt, ...]:
    rows = db.execute("SELECT * FROM first_receipts WHERE revision = ? ORDER BY rowid", (revision,))
    return tuple(FirstReceipt(**dict(row)) for row in rows)
