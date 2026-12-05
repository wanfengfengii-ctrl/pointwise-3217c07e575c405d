from dataclasses import dataclass
import sqlite3


@dataclass(frozen=True)
class CorrectionReport:
    report_no: str
    request_no: str
    revision: int
    policy: str
    earlier_issue_no: str
    later_issue_no: str
    earlier_line_id: str
    later_line_id: str
    earlier_occurrence: str
    later_occurrence: str
    confirmation_order: int
    repair_request_no: str | None = None
    repair_receipt_no: str | None = None
    repaired_line_id: str | None = None
    repair_occurrence: str | None = None

    @property
    def concluded(self) -> bool:
        return self.repaired_line_id is not None

    @property
    def line_ids(self) -> tuple[str, str]:
        return (self.earlier_line_id, self.later_line_id)

    @property
    def issue_nos(self) -> tuple[str, str]:
        return (self.earlier_issue_no, self.later_issue_no)

    def original_occurrence(self, line_id: str) -> str:
        if line_id == self.earlier_line_id:
            return self.earlier_occurrence
        return self.later_occurrence


@dataclass(frozen=True)
class RepairRequest:
    request_no: str
    report_no: str
    line_id: str
    occurrence: str


REPORT_FIELDS = tuple(CorrectionReport.__dataclass_fields__)


def initialize_correction(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS correction_reports (
            report_no TEXT NOT NULL PRIMARY KEY,
            request_no TEXT NOT NULL UNIQUE,
            revision INTEGER NOT NULL REFERENCES revisions(revision),
            policy TEXT NOT NULL,
            earlier_issue_no TEXT NOT NULL,
            later_issue_no TEXT NOT NULL,
            earlier_line_id TEXT NOT NULL,
            later_line_id TEXT NOT NULL,
            earlier_occurrence TEXT NOT NULL,
            later_occurrence TEXT NOT NULL,
            confirmation_order INTEGER NOT NULL,
            repair_request_no TEXT,
            repair_receipt_no TEXT,
            repaired_line_id TEXT,
            repair_occurrence TEXT,
            UNIQUE (revision)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS correction_reservations (
            revision INTEGER NOT NULL,
            occurrence TEXT NOT NULL,
            report_no TEXT NOT NULL,
            PRIMARY KEY (revision, occurrence)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS repair_requests (
            request_no TEXT NOT NULL PRIMARY KEY,
            report_no TEXT NOT NULL,
            line_id TEXT NOT NULL,
            occurrence TEXT NOT NULL
        )
    ''')


def _read_report(row: sqlite3.Row) -> CorrectionReport:
    return CorrectionReport(*(row[field] for field in REPORT_FIELDS))


def insert_report(db: sqlite3.Connection, report: CorrectionReport) -> None:
    columns = ", ".join(REPORT_FIELDS)
    values = ", ".join(f":{field}" for field in REPORT_FIELDS)
    db.execute(f'''
        INSERT INTO correction_reports ({columns}) VALUES ({values})
    ''', {field: getattr(report, field) for field in REPORT_FIELDS})


def _row(db: sqlite3.Connection, where: str, value) -> sqlite3.Row | None:
    columns = ", ".join(REPORT_FIELDS)
    return db.execute(
        f"SELECT {columns} FROM correction_reports WHERE {where} = ?", (value,)
    ).fetchone()


def find_report_by_no(db: sqlite3.Connection, report_no: str) -> CorrectionReport | None:
    row = _row(db, "report_no", report_no)
    return None if row is None else _read_report(row)


def find_report_by_request(db: sqlite3.Connection, request_no: str) -> CorrectionReport | None:
    row = _row(db, "request_no", request_no)
    return None if row is None else _read_report(row)


def find_report_for_revision(db: sqlite3.Connection, revision: int) -> CorrectionReport | None:
    row = _row(db, "revision", revision)
    return None if row is None else _read_report(row)


def reserve_occurrences(db: sqlite3.Connection, report: CorrectionReport) -> None:
    db.executemany('''
        INSERT INTO correction_reservations (revision, occurrence, report_no)
        VALUES (?, ?, ?)
    ''', ((report.revision, occurrence, report.report_no)
          for occurrence in (report.earlier_occurrence, report.later_occurrence)))


def reserved_occurrences(db: sqlite3.Connection, revision: int) -> frozenset[str]:
    rows = db.execute(
        "SELECT occurrence FROM correction_reservations WHERE revision = ?", (revision,)
    )
    return frozenset(row["occurrence"] for row in rows)


def mark_repaired(db: sqlite3.Connection, report: CorrectionReport) -> None:
    db.execute('''
        UPDATE correction_reports
        SET repair_request_no = :repair_request_no,
            repair_receipt_no = :repair_receipt_no,
            repaired_line_id = :repaired_line_id,
            repair_occurrence = :repair_occurrence
        WHERE report_no = :report_no
    ''', {field: getattr(report, field) for field in (
        "report_no", "repair_request_no", "repair_receipt_no",
        "repaired_line_id", "repair_occurrence",
    )})


def find_repair_request(db: sqlite3.Connection, request_no: str) -> RepairRequest | None:
    row = db.execute(
        "SELECT request_no, report_no, line_id, occurrence FROM repair_requests WHERE request_no = ?",
        (request_no,),
    ).fetchone()
    if row is None:
        return None
    return RepairRequest(row["request_no"], row["report_no"], row["line_id"], row["occurrence"])


def record_repair_request(db: sqlite3.Connection, repair: RepairRequest) -> None:
    db.execute('''
        INSERT INTO repair_requests (request_no, report_no, line_id, occurrence)
        VALUES (?, ?, ?, ?)
    ''', (repair.request_no, repair.report_no, repair.line_id, repair.occurrence))
