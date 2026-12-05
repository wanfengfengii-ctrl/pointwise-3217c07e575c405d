from dataclasses import asdict
import sqlite3

from contracts import BusinessError, identifier, object_fields
from issue.receipts import FirstReceipt, find_receipt_by_number, receipts_for_revision


def get_receipt(db: sqlite3.Connection, payload: dict) -> dict:
    request = object_fields(payload, "receipt", "request_no")
    request_no = identifier(request["request_no"], "request_no")
    result = find_receipt_by_number(db, request_no)
    if result is None:
        raise BusinessError(404, "receipt_not_found", request_no=request_no)
    return asdict(result)


def list_formal_receipts(db: sqlite3.Connection, revision: int) -> tuple[FirstReceipt, ...]:
    return receipts_for_revision(db, revision)
