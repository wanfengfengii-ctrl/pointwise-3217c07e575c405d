from dataclasses import asdict, dataclass
import sqlite3


@dataclass(frozen=True)
class AdmissionDecision:
    request_no: str
    revision: int
    line_id: str
    approved: bool

    def payload(self) -> dict:
        result = asdict(self)
        if not self.approved:
            result["error"] = "no_independent_basis"
        return result


@dataclass(frozen=True)
class Commitment:
    revision: int
    line_id: str


def initialize_commitments(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS commitments (
            revision INTEGER NOT NULL,
            line_id TEXT NOT NULL,
            PRIMARY KEY (revision, line_id),
            FOREIGN KEY (revision, line_id) REFERENCES script_lines(revision, line_id)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS admission_decisions (
            request_no TEXT NOT NULL PRIMARY KEY,
            revision INTEGER NOT NULL,
            line_id TEXT NOT NULL,
            approved INTEGER NOT NULL CHECK (approved IN (0, 1)),
            FOREIGN KEY (revision, line_id) REFERENCES script_lines(revision, line_id)
        )
    ''')


def record_admission_decision(db: sqlite3.Connection, decision: AdmissionDecision) -> None:
    if decision.approved:
        db.execute('''
            INSERT INTO commitments (revision, line_id) VALUES (?, ?)
            ON CONFLICT (revision, line_id) DO NOTHING
        ''', (decision.revision, decision.line_id))
    db.execute('''
        INSERT INTO admission_decisions (request_no, revision, line_id, approved)
        VALUES (?, ?, ?, ?)
    ''', (decision.request_no, decision.revision, decision.line_id, decision.approved))


def find_admission_decision(db: sqlite3.Connection, request_no: str) -> AdmissionDecision | None:
    row = db.execute('''
        SELECT request_no, revision, line_id, approved FROM admission_decisions WHERE request_no = ?
    ''', (request_no,)).fetchone()
    if row is None:
        return None
    return AdmissionDecision(row["request_no"], row["revision"], row["line_id"], bool(row["approved"]))


def approved_commitments(db: sqlite3.Connection, revision: int) -> tuple[Commitment, ...]:
    rows = db.execute('''
        SELECT commitments.revision, commitments.line_id FROM commitments
        JOIN script_lines USING (revision, line_id)
        WHERE commitments.revision = ? ORDER BY script_lines.position
    ''', (revision,))
    return tuple(Commitment(row["revision"], row["line_id"]) for row in rows)
