from dataclasses import asdict
import sqlite3

from admission.eligibility import find_fulfillable_assignment
from admission.queries import pending_commitments
from contracts import BusinessError
from draft.lines import require_line
from draft.revisions import require_frozen_revision
from issue.claims import FormalClaim, insert_formal_claim, issued_line_ids
from issue.receipts import insert_first_receipt
from issue.request_log import IssueRequest, resolve_issue_replay
from review.observations import require_observation


def issue_line(db: sqlite3.Connection, payload: dict) -> dict:
    request = IssueRequest.from_payload(payload)
    replay = resolve_issue_replay(db, request)
    if replay is not None:
        return asdict(replay)

    revision, line_id = request.revision, request.line_id
    require_frozen_revision(db, revision)
    require_line(db, revision, line_id)
    if line_id in issued_line_ids(db, revision):
        raise BusinessError(409, "already_issued", revision=revision, line_id=line_id)
    pending = [commitment.line_id for commitment in pending_commitments(db, revision)]
    if line_id not in pending:
        raise BusinessError(409, "not_admitted", revision=revision, line_id=line_id)

    assignment = find_fulfillable_assignment(db, revision, pending)
    if assignment is None:
        raise BusinessError(409, "no_fulfillable_basis", revision=revision, line_id=line_id)
    observation = require_observation(db, revision, assignment[line_id])
    claim = FormalClaim(revision, line_id, observation.occurrence)
    insert_formal_claim(db, claim)
    return asdict(insert_first_receipt(db, request.request_no, claim, observation))
