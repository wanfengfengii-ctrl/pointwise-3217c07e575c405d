import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import sqlite3

from admission.commitments import initialize_commitments
from admission.requests import admit_line
from contracts import BusinessError
from correction.service import coalesce_report, get_correction_status, revalidate_line
from correction.store import initialize_correction
from draft.clips import initialize_clips
from draft.freeze import freeze_revision
from draft.lines import initialize_lines
from draft.revisions import initialize_revisions
from edition.manifest import initialize_manifests
from edition.readback import get_delivery
from edition.seal import seal_edition
from issue.acceptance import issue_line
from issue.claims import initialize_claims
from issue.lookup import get_receipt
from issue.receipts import initialize_receipts
from review.candidates import get_candidates
from review.coverage import initialize_coverage
from review.observations import initialize_observations, register_observation


INITIALIZERS = (
    initialize_revisions, initialize_lines, initialize_clips, initialize_observations,
    initialize_coverage, initialize_commitments, initialize_claims, initialize_receipts,
    initialize_correction, initialize_manifests,
)
OPERATIONS = {
    "freeze": (True, freeze_revision),
    "listen": (True, register_observation),
    "candidates": (False, get_candidates),
    "admit": (True, admit_line),
    "issue": (True, issue_line),
    "receipt": (False, get_receipt),
    "seal": (True, seal_edition),
    "delivery": (False, get_delivery),
    "coalesce": (True, coalesce_report),
    "correction-status": (False, get_correction_status),
    "revalidate": (True, revalidate_line),
}
MAX_BODY_BYTES = 1024 * 1024
logger = logging.getLogger(__name__)


def _connect(database) -> sqlite3.Connection:
    db = sqlite3.connect(database, timeout=5, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
    except Exception:
        db.close()
        raise
    return db


def initialize_database(database) -> None:
    with closing(_connect(database)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        for initialize in INITIALIZERS:
            initialize(db)


def dispatch_request(database, operation: str, payload: dict) -> tuple[int, dict]:
    route = OPERATIONS.get(operation)
    if route is None:
        return 404, {"error": "unknown_operation"}
    writes, handle = route
    try:
        with closing(_connect(database)) as db, db:
            db.execute("BEGIN IMMEDIATE" if writes else "BEGIN")
            result = handle(db, payload)
    except BusinessError as error:
        return error.status, error.payload()
    except sqlite3.Error as error:
        sqlite_status = getattr(error, "sqlite_errorcode", 0) & 255
        if sqlite_status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            return 503, {"error": "database_busy"}
        logger.exception("Storage failed during %s", operation)
        return 500, {"error": "database_error"}
    # A refusal by admission is itself a committed decision.
    if operation == "admit" and result["approved"] is False:
        return 409, result
    return 200, result


def _decode_object(pairs: list[tuple[str, object]]) -> dict:
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("Duplicate JSON member")
        value[key] = item
    return value


def _reject_constant(value: str):
    raise ValueError(f"Invalid JSON number: {value}")


class WorkroomRequestHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        operation = self.path[1:] if self.path.startswith("/") else ""
        if operation not in OPERATIONS:
            self.write_json(404, {"error": "unknown_operation"})
            return
        try:
            payload = self.read_json()
            status, result = self.handle_operation(operation, payload)
        except BusinessError as error:
            status, result = error.status, error.payload()
        self.write_json(status, result)

    def read_json(self) -> dict:
        if self.headers.get_content_type() != "application/json":
            raise BusinessError(415, "unsupported_media_type")
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or self.headers.get("Transfer-Encoding"):
            raise BusinessError(400, "invalid_content_length")
        try:
            length = int(lengths[0])
        except ValueError as exc:
            raise BusinessError(400, "invalid_content_length") from exc
        if length < 0:
            raise BusinessError(400, "invalid_content_length")
        if length > MAX_BODY_BYTES:
            raise BusinessError(413, "body_too_large")
        self.connection.settimeout(15)
        try:
            body = self.rfile.read(length)
        except TimeoutError as exc:
            raise BusinessError(400, "incomplete_body") from exc
        if len(body) != length:
            raise BusinessError(400, "incomplete_body")
        try:
            payload = json.loads(body.decode("utf-8"), object_pairs_hook=_decode_object, parse_constant=_reject_constant)
        except (ValueError, RecursionError) as exc:
            raise BusinessError(400, "invalid_json") from exc
        if not isinstance(payload, dict):
            raise BusinessError(400, "invalid_json_object")
        return payload

    def handle_operation(self, operation: str, payload: dict) -> tuple[int, dict]:
        return dispatch_request(self.server.database, operation, payload)

    def write_json(self, status: int, payload: dict) -> None:
        encoded = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True


class WorkroomHTTPServer(ThreadingHTTPServer):
    def __init__(self, database, port: int, handler=WorkroomRequestHandler):
        initialize_database(database)
        self.database = database
        super().__init__(("127.0.0.1", port), handler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Qingxi spoken edition workroom")
    parser.add_argument("--database", default="workroom.sqlite3")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    with WorkroomHTTPServer(args.database, args.port) as server:
        print(f"Workroom listening at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
