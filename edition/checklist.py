from dataclasses import dataclass
import sqlite3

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


def check_edition_requirements(db: sqlite3.Connection, revision: int) -> EditionChecklist:
    require_frozen_revision(db, revision)
    lines = lines_in_script_order(db, revision)
    receipts = list_formal_receipts(db, revision)
    issued = {receipt.line_id for receipt in receipts}
    missing = tuple(line.line_id for line in lines if line.required and line.line_id not in issued)
    return EditionChecklist(revision, lines, missing, receipts)
