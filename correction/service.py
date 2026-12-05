import sqlite3

from contracts import BusinessError, array, identifier, object_fields, positive_integer
from correction.policy import RETAIN_EARLIER, current_policy
from correction.store import (
    CorrectionReport,
    RepairRequest,
    find_repair_request,
    find_report_by_no,
    find_report_by_request,
    find_report_for_revision,
    insert_report,
    record_repair_request,
    mark_repaired,
    reserve_occurrences,
    reserved_occurrences,
)
from draft.lines import lines_in_script_order, require_line
from draft.revisions import require_frozen_revision
from issue.claims import claimed_occurrences
from issue.receipts import FirstReceipt, find_receipt_by_number
from review.observations import require_observation
from review.coverage import occurrences_covering_line


def _basis_from_observation(occurrence_order: int, clip_id: str, source: str, occurrence: str) -> dict:
    return {
        "occurrence": occurrence,
        "occurrence_order": occurrence_order,
        "clip_id": clip_id,
        "source": source,
    }


def _basis_from_receipt(receipt: FirstReceipt) -> dict:
    return _basis_from_observation(
        receipt.occurrence_order, receipt.clip_id, receipt.source, receipt.occurrence
    )
def _basis_from_repair(db: sqlite3.Connection, report: CorrectionReport) -> dict:
    observation = require_observation(db, report.revision, report.repair_occurrence)
    return _basis_from_observation(
        observation.occurrence_order, observation.clip_id, observation.source, observation.occurrence
    )


def _receipt_for_line(db: sqlite3.Connection, revision: int, line_id: str) -> FirstReceipt | None:
    row = db.execute(
        "SELECT * FROM first_receipts WHERE revision = ? AND line_id = ?",
        (revision, line_id),
    ).fetchone()
    return None if row is None else FirstReceipt(**dict(row))


def coalesce_report(db: sqlite3.Connection, payload: dict) -> dict:
    request = object_fields(payload, "coalesce", "revision", "request_no", "issue_nos")
    revision = positive_integer(request["revision"], "revision")
    request_no = identifier(request["request_no"], "request_no")
    raw_issues = array(request["issue_nos"], "issue_nos")
    if len(raw_issues) != 2:
        raise BusinessError(400, "invalid_input", field="issue_nos")
    issue_nos = tuple(identifier(item, "issue_nos") for item in raw_issues)
    if len(set(issue_nos)) != 2:
        raise BusinessError(400, "duplicate_identifier", field="issue_nos")

    previous = find_report_by_request(db, request_no)
    if previous is not None:
        if previous.revision != revision or set(previous.issue_nos) != set(issue_nos):
            raise BusinessError(409, "request_conflict", request_no=request_no)
        return {"revision": previous.revision, "report_no": previous.report_no,
                "policy": previous.policy}

    require_frozen_revision(db, revision)

    receipts = []
    for issue_no in issue_nos:
        receipt = find_receipt_by_number(db, issue_no)
        if receipt is None:
            raise BusinessError(404, "receipt_not_found", request_no=issue_no)
        if receipt.revision != revision:
            raise BusinessError(409, "receipt_conflict", request_no=issue_no, revision=revision)
        if receipt.line_id in {item.line_id for item in receipts}:
            raise BusinessError(409, "already_coalesced", revision=revision)
        receipts.append(receipt)

    if find_report_for_revision(db, revision) is not None:
        raise BusinessError(409, "correction_exists", revision=revision)

    lines = {line.line_id: line for line in lines_in_script_order(db, revision)}
    for receipt in receipts:
        line = lines.get(receipt.line_id)
        if line is None:
            raise BusinessError(404, "line_not_found", revision=revision, line_id=receipt.line_id)
        if not line.required:
            raise BusinessError(409, "not_required_line", revision=revision, line_id=receipt.line_id)

    ordered = sorted(receipts, key=lambda item: lines[item.line_id].position)
    earlier, later = ordered
    confirmation_order = db.execute(
        "SELECT COALESCE(MAX(occurrence_order), 0) FROM observations"
    ).fetchone()[0]
    report = CorrectionReport(
        report_no=f"report:{request_no}",
        request_no=request_no,
        revision=revision,
        policy=current_policy(),
        earlier_issue_no=earlier.request_no,
        later_issue_no=later.request_no,
        earlier_line_id=earlier.line_id,
        later_line_id=later.line_id,
        earlier_occurrence=earlier.occurrence,
        later_occurrence=later.occurrence,
        confirmation_order=confirmation_order,
    )
    insert_report(db, report)
    reserve_occurrences(db, report)
    return {"revision": revision, "report_no": report.report_no, "policy": report.policy}


def effective_basis(db: sqlite3.Connection, report: CorrectionReport, line_id: str) -> dict | None:
    receipt = _receipt_for_line(db, report.revision, line_id)
    if report.concluded:
        if line_id == report.repaired_line_id:
            return _basis_from_repair(db, report)
        return _basis_from_receipt(receipt)
    if report.policy == RETAIN_EARLIER and line_id == report.earlier_line_id:
        return _basis_from_receipt(receipt)
    return None


def _line_status(db: sqlite3.Connection, report: CorrectionReport, line_id: str) -> dict:
    receipt = _receipt_for_line(db, report.revision, line_id)
    basis = effective_basis(db, report, line_id)
    status = "active" if basis is not None else "needs_basis"
    return {"line_id": line_id, "issue_no": receipt.request_no, "status": status,
            "effective_basis": basis}


def status_payload(db: sqlite3.Connection, report: CorrectionReport) -> dict:
    lines = []
    for line_id in report.line_ids:
        lines.append(_line_status(db, report, line_id))
    return {
        "revision": report.revision,
        "report_no": report.report_no,
        "policy": report.policy,
        "repair_receipt_no": report.repair_receipt_no,
        "lines": lines,
    }


def get_correction_status(db: sqlite3.Connection, payload: dict) -> dict:
    request = object_fields(payload, "correction-status", "report_no")
    report_no = identifier(request["report_no"], "report_no")
    report = find_report_by_no(db, report_no)
    if report is None:
        raise BusinessError(404, "report_not_found", report_no=report_no)
    return status_payload(db, report)


def revalidate_line(db: sqlite3.Connection, payload: dict) -> dict:
    request = object_fields(payload, "revalidate", "report_no", "request_no", "line_id", "occurrence")
    report_no = identifier(request["report_no"], "report_no")
    request_no = identifier(request["request_no"], "request_no")
    line_id = identifier(request["line_id"], "line_id")
    occurrence = identifier(request["occurrence"], "occurrence")

    previous = find_repair_request(db, request_no)
    report = find_report_by_no(db, report_no)
    if report is None:
        raise BusinessError(404, "report_not_found", report_no=report_no)
    if previous is not None:
        if (previous.report_no, previous.line_id, previous.occurrence) != (
            report_no, line_id, occurrence
        ):
            raise BusinessError(409, "request_conflict", request_no=request_no)
        return status_payload(db, report)

    if report.concluded:
        raise BusinessError(409, "correction_concluded", report_no=report_no)
    require_frozen_revision(db, report.revision)
    line = require_line(db, report.revision, line_id)
    if line_id not in report.line_ids:
        raise BusinessError(409, "line_not_in_report", revision=report.revision, line_id=line_id)
    if report.policy == RETAIN_EARLIER and line_id == report.earlier_line_id:
        raise BusinessError(409, "policy_retains_earlier", report_no=report_no)

    observation = require_observation(db, report.revision, occurrence)
    if occurrence not in occurrences_covering_line(db, report.revision, line_id):
        raise BusinessError(409, "occurrence_does_not_cover_line",
                            revision=report.revision, occurrence=occurrence, line_id=line_id)
    if observation.occurrence_order <= report.confirmation_order:
        raise BusinessError(409, "occurrence_predates_confirmation",
                            revision=report.revision, occurrence=occurrence)
    if occurrence in claimed_occurrences(db, report.revision):
        raise BusinessError(409, "occurrence_occupied", revision=report.revision, occurrence=occurrence)
    if occurrence in reserved_occurrences(db, report.revision):
        raise BusinessError(409, "occurrence_occupied", revision=report.revision, occurrence=occurrence)

    # The repair may not deprive other approved-but-unissued lines of their
    # independent bases: every pending commitment must still be assignable.
    from admission.eligibility import find_fulfillable_assignment
    from admission.queries import pending_commitments
    pending = [commitment.line_id for commitment in pending_commitments(db, report.revision)]
    used = claimed_occurrences(db, report.revision) | reserved_occurrences(db, report.revision) | {occurrence}
    if pending and find_fulfillable_assignment(db, report.revision, pending, used) is None:
        raise BusinessError(409, "repair_breaks_pending_basis", report_no=report_no)

    db.execute('''
        UPDATE formal_claims SET occurrence = ? WHERE revision = ? AND line_id = ?
    ''', (occurrence, report.revision, line_id))
    concluded = CorrectionReport(
        **{**report.__dict__,
           "repair_request_no": request_no,
           "repair_receipt_no": f"repair:{request_no}",
           "repaired_line_id": line_id,
           "repair_occurrence": occurrence},
    )
    record_repair_request(db, RepairRequest(request_no, report_no, line_id, occurrence))
    mark_repaired(db, concluded)
    return status_payload(db, concluded)
