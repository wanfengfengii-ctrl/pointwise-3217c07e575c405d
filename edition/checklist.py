from dataclasses import dataclass
import sqlite3

from correction.service import effective_basis, status_payload
from correction.store import CorrectionReport, find_report_for_revision
from draft.lines import ScriptLine, lines_in_script_order
from draft.revisions import require_frozen_revision
from issue.lookup import list_formal_receipts
from issue.receipts import FirstReceipt


@dataclass(frozen=True)
class EditionChecklist:
    revision: int
    lines: tuple[ScriptLine, ...]
    missing: tuple[str, ...]
    receipts: tuple[FirstReceipt, ...]
    correction: dict | None = None


def check_edition_requirements(db: sqlite3.Connection, revision: int) -> EditionChecklist:
    require_frozen_revision(db, revision)
    lines = lines_in_script_order(db, revision)
    receipts = list_formal_receipts(db, revision)
    issued = {receipt.line_id for receipt in receipts}
    report = find_report_for_revision(db, revision)
    missing = []
    for line in lines:
        if not line.required:
            continue
        if line.line_id not in issued:
            missing.append(line.line_id)
        elif report is not None and effective_basis(db, report, line.line_id) is None:
            missing.append(line.line_id)
    correction = None if report is None else status_payload(db, report)
    return EditionChecklist(revision, lines, tuple(missing), receipts, correction)
