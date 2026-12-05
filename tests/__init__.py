"""HTTP fixtures shared by the workday regressions."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from edition.service import WorkroomHTTPServer, WorkroomRequestHandler


class QuietHandler(WorkroomRequestHandler):
    def log_message(self, format, *args):
        pass


class LiveWorkroom:
    def __init__(self, database, handler):
        self.server = WorkroomHTTPServer(database, 0, handler)
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.closed = False

    def close(self):
        if not self.closed:
            self.server.shutdown()
            self.thread.join(timeout=5)
            self.server.server_close()
            self.closed = True

    def call(self, path, payload):
        request = Request(
            f"http://127.0.0.1:{self.server.server_port}/{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            response = build_opener(ProxyHandler({})).open(request, timeout=12)
        except HTTPError as error:
            response = error
        with response:
            return response.code, json.load(response)


class WorkroomTestCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.database = Path(directory) / "workroom.sqlite3"
        self.open_server()

    def open_server(self, handler=QuietHandler):
        if hasattr(self, "live"):
            self.live.close()
        self.live = LiveWorkroom(self.database, handler)
        self.addCleanup(self.live.close)

    def call(self, operation, **payload):
        return self.live.call(operation, payload)

    def ok(self, operation, **payload):
        status, result = self.call(operation, **payload)
        self.assertEqual(status, 200, result)
        return result

    def rejected(self, operation, status, error, **payload):
        observed_status, result = self.call(operation, **payload)
        self.assertEqual(observed_status, status, result)
        self.assertEqual(result["error"], error)
        return result

    def freeze(self, *, tag="morning", line_ids=("z", "a"), required=None):
        if required is None:
            required = line_ids
        return self.ok(
            "freeze", title=tag,
            lines=[
                {"line_id": line_id, "position": index, "text": f"{tag} {line_id}", "required": line_id in required}
                for index, line_id in enumerate(line_ids, start=1)
            ],
            clips=[{"clip_id": "walk", "source": f"take/{tag}", "available": True, "line_ids": list(line_ids)}],
        )

    def listen(self, draft, occurrence, *line_ids, heard_text="听到了口述内容"):
        return self.ok(
            "listen", revision=draft["revision"], clip=draft["clips"][0], occurrence=occurrence,
            heard_text=heard_text, line_ids=list(line_ids),
        )

    def approve(self, draft, line_id, request_no):
        result = self.ok("admit", revision=draft["revision"], line_id=line_id, request_no=request_no)
        self.assertEqual(result, {
            "revision": draft["revision"], "line_id": line_id, "request_no": request_no, "approved": True,
        })
        return result

    def issue(self, draft, line_id, request_no):
        receipt = self.ok("issue", revision=draft["revision"], line_id=line_id, request_no=request_no)
        self.assertEqual((receipt["revision"], receipt["line_id"], receipt["request_no"]),
                         (draft["revision"], line_id, request_no))
        self.assertTrue(receipt["receipt_no"])
        return receipt
