from dataclasses import dataclass
import sqlite3

from contracts import BusinessError, identifier, object_fields, positive_integer
from issue.receipts import FirstReceipt, find_receipt_by_number


@dataclass(frozen=True)
class IssueRequest:
    revision: int
    line_id: str
    request_no: str

    @classmethod
    def from_payload(cls, payload: dict) -> 'IssueRequest':
        request = object_fields(payload, "issue", "revision", "line_id", "request_no")
        return cls(
            positive_integer(request["revision"], "revision"),
            identifier(request["line_id"], "line_id"),
            identifier(request["request_no"], "request_no"),
        )


def resolve_issue_replay(db: sqlite3.Connection, request: IssueRequest) -> FirstReceipt | None:
    receipt = find_receipt_by_number(db, request.request_no)
    if receipt is not None and (receipt.revision, receipt.line_id) != (request.revision, request.line_id):
        raise BusinessError(409, "request_conflict", request_no=request.request_no)
    return receipt
