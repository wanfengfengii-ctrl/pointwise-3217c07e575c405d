import sqlite3

from admission.commitments import AdmissionDecision, find_admission_decision, record_admission_decision
from admission.eligibility import find_fulfillable_assignment
from admission.queries import find_pending_commitment, pending_commitments
from contracts import BusinessError, identifier, object_fields, positive_integer
from draft.lines import require_line
from draft.revisions import require_frozen_revision
from issue.claims import issued_line_ids


def admit_line(db: sqlite3.Connection, payload: dict) -> dict:
    request = object_fields(payload, "admit", "revision", "line_id", "request_no")
    revision = positive_integer(request["revision"], "revision")
    line_id = identifier(request["line_id"], "line_id")
    request_no = identifier(request["request_no"], "request_no")
    previous = find_admission_decision(db, request_no)
    if previous is not None:
        if (revision, line_id) != (previous.revision, previous.line_id):
            raise BusinessError(409, "request_conflict", request_no=request_no)
        return previous.payload()

    require_frozen_revision(db, revision)
    require_line(db, revision, line_id)
    existing = find_pending_commitment(db, revision, line_id)
    approved = existing is not None or line_id in issued_line_ids(db, revision)
    if not approved:
        pending = [commitment.line_id for commitment in pending_commitments(db, revision)]
        approved = find_fulfillable_assignment(db, revision, [*pending, line_id]) is not None

    decision = AdmissionDecision(request_no, revision, line_id, approved)
    record_admission_decision(db, decision)
    return decision.payload()
