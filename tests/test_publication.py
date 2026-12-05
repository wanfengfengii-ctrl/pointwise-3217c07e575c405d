from concurrent.futures import ThreadPoolExecutor
from http.client import RemoteDisconnected
from queue import Queue
import socket
from threading import Event

from tests import QuietHandler, WorkroomTestCase


class PublicationTests(WorkroomTestCase):
    def test_v3_reverse_issue_with_independent_occurrences(self):
        draft = self.freeze()
        rev = draft["revision"]
        self.listen(draft, "first", "z")
        self.listen(draft, "second", "a")
        self.rejected("issue", 409, "not_admitted", revision=rev, line_id="a", request_no="i-a")
        self.rejected("receipt", 404, "receipt_not_found", request_no="i-a")
        self.approve(draft, "z", "a-z")
        self.approve(draft, "a", "a-a")
        second = self.issue(draft, "a", "i-a")
        first = self.issue(draft, "z", "i-z")
        self.assertEqual((first["occurrence"], second["occurrence"]), ("first", "second"))
        self.assertNotEqual(first["receipt_no"], second["receipt_no"])
        self.assertEqual(self.ok("receipt", request_no="i-z"), first)
        self.assertEqual(self.ok("receipt", request_no="i-a"), second)
        self.rejected("issue", 409, "already_issued", revision=rev, line_id="a", request_no="other")
        self.rejected("receipt", 404, "receipt_not_found", request_no="other")

    def test_v4_shortage_and_request_identity(self):
        draft = self.freeze()
        rev = draft["revision"]
        self.listen(draft, "alpha", "z", "a")
        approval = self.approve(draft, "z", "a-z")
        self.assertEqual(self.approve(draft, "z", "a-z"), approval)
        self.approve(draft, "z", "another-a-z")
        self.rejected("admit", 409, "request_conflict", revision=rev, line_id="a", request_no="a-z")
        refusal = self.rejected("admit", 409, "no_independent_basis", revision=rev, line_id="a", request_no="a-a")
        self.assertEqual(refusal["approved"], False)
        self.rejected("issue", 409, "not_admitted", revision=rev, line_id="a", request_no="i-a")
        first = self.issue(draft, "z", "i-z")
        self.assertEqual(first["occurrence"], "alpha")
        self.listen(draft, "beta", "a")
        self.assertEqual(self.call("admit", revision=rev, line_id="a", request_no="a-a"), (409, refusal))
        self.approve(draft, "a", "a-a-retry")
        self.assertEqual(self.issue(draft, "a", "i-a")["occurrence"], "beta")

    def test_v4_formal_use_blocks_later_admission(self):
        draft = self.freeze(required=("z",))
        rev = draft["revision"]
        self.listen(draft, "alpha", "z", "a")
        self.approve(draft, "z", "a-z")
        first = self.issue(draft, "z", "i-z")
        self.assertEqual(first["occurrence"], "alpha")
        self.open_server()
        self.listen(draft, "beta", "z")
        self.assertEqual([row["occurrence"] for row in self.ok("candidates", revision=rev, line_id="a")["candidates"]],
                         ["alpha"])
        self.rejected("admit", 409, "no_independent_basis", revision=rev, line_id="a", request_no="a-a")
        self.assertEqual(self.issue(draft, "z", "i-z"), first)
        entries = self.ok("seal", revision=rev, delivery_no="desk")["entries"]
        self.assertEqual([(item["line_id"], item["receipt"]) for item in entries], [("z", first)])

    def _approve_shared_pair(self):
        draft = self.freeze()
        self.listen(draft, "alpha", "z", "a")
        self.listen(draft, "beta", "z")
        self.approve(draft, "z", "a-z")
        self.approve(draft, "a", "a-a")
        return draft

    def _assert_shared_pair(self, draft, order):
        receipts = {line_id: self.issue(draft, line_id, f"i-{line_id}") for line_id in order}
        self.assertEqual({line_id: receipt["occurrence"] for line_id, receipt in receipts.items()},
                         {"z": "beta", "a": "alpha"})
        for line_id, receipt in receipts.items():
            self.assertEqual(self.ok("receipt", request_no=f"i-{line_id}"), receipt)
        manifest = self.ok("seal", revision=draft["revision"], delivery_no="desk")
        self.assertEqual([row["receipt"] for row in manifest["entries"]], [receipts["z"], receipts["a"]])

    def test_v5_issue_preserves_others(self):
        self._assert_shared_pair(self._approve_shared_pair(), ("z", "a"))

    def test_v5_reverse_signing(self):
        self._assert_shared_pair(self._approve_shared_pair(), ("a", "z"))

    def test_v5_add_candidate_after_first_approval(self):
        draft = self.freeze()
        self.listen(draft, "alpha", "z", "a")
        self.approve(draft, "z", "a-z")
        self.listen(draft, "beta", "z")
        self.approve(draft, "a", "a-a")
        self._assert_shared_pair(draft, ("z", "a"))

    def test_v5_augmenting_chain_and_shortage(self):
        for include_third_observation in (True, False):
            with self.subTest(include_third_observation=include_third_observation):
                prefix = "full" if include_third_observation else "short"
                draft = self.freeze(tag=prefix, line_ids=("A", "B", "C"))
                self.listen(draft, "alpha", "A", "C")
                self.listen(draft, "beta", "A", "B")
                if include_third_observation:
                    self.listen(draft, "gamma", "B")
                self.approve(draft, "A", f"{prefix}-admit-A")
                self.approve(draft, "B", f"{prefix}-admit-B")
                if include_third_observation:
                    self.approve(draft, "C", f"{prefix}-admit-C")
                    expected = {"A": "beta", "B": "gamma", "C": "alpha"}
                else:
                    self.rejected("admit", 409, "no_independent_basis", revision=draft["revision"],
                                  line_id="C", request_no=f"{prefix}-admit-C")
                    expected = {"A": "alpha", "B": "beta"}
                actual = {line_id: self.issue(draft, line_id, f"{prefix}-issue-{line_id}")["occurrence"]
                          for line_id in expected}
                self.assertEqual(actual, expected)

    def test_v5_admission_commits_while_issue_waits_to_begin(self):
        draft = self.freeze()
        rev = draft["revision"]
        self.listen(draft, "alpha", "z", "a")
        self.listen(draft, "beta", "z")
        self.approve(draft, "z", "a-z")
        waiting = Event()
        release = Event()

        class WaitingIssueHandler(QuietHandler):
            def handle_operation(self, operation, payload):
                if operation == "issue" and payload["request_no"] == "i-z":
                    waiting.set()
                    if not release.wait(8):
                        raise TimeoutError("Issue request was never released")
                return super().handle_operation(operation, payload)

        self.open_server(WaitingIssueHandler)
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(self.call, "issue", revision=rev, line_id="z", request_no="i-z")
            try:
                self.assertTrue(waiting.wait(5))
                self.approve(draft, "a", "a-a")
                self.rejected("receipt", 404, "receipt_not_found", request_no="i-z")
            finally:
                release.set()
            status, receipt = first.result(timeout=10)
        self.assertEqual(status, 200, receipt)
        self.assertEqual(receipt["occurrence"], "beta")
        second = self.issue(draft, "a", "i-a")
        self.assertEqual(second["occurrence"], "alpha")
        manifest = self.ok("seal", revision=rev, delivery_no="desk")
        self.assertEqual([entry["receipt"] for entry in manifest["entries"]], [receipt, second])

    def test_v6_committed_issue_without_reply_replays_after_restart(self):
        draft = self.freeze(required=("z",))
        rev = draft["revision"]
        self.listen(draft, "alpha", "z", "a")
        self.approve(draft, "z", "a-z")
        observed = Queue()
        release_reply = Event()

        class DiscardIssueReplyHandler(QuietHandler):
            def write_json(self, status, payload):
                if self.path == "/issue" and status == 200 and payload["request_no"] == "i-z":
                    observed.put(payload)
                    if not release_reply.wait(8):
                        raise TimeoutError("Committed response was never released")
                    self.close_connection = True
                    self.connection.shutdown(socket.SHUT_RDWR)
                    return
                super().write_json(status, payload)

        self.open_server(DiscardIssueReplyHandler)
        with ThreadPoolExecutor(max_workers=1) as pool:
            request = pool.submit(self.call, "issue", revision=rev, line_id="z", request_no="i-z")
            try:
                original = observed.get(timeout=5)
                self.assertEqual(original["occurrence"], "alpha")
                self.listen(draft, "beta", "z")
                self.rejected("admit", 409, "no_independent_basis", revision=rev, line_id="a", request_no="a-a")
            finally:
                release_reply.set()
            with self.assertRaises(RemoteDisconnected):
                request.result(timeout=10)

        self.open_server()
        self.assertEqual(self.ok("receipt", request_no="i-z"), original)
        self.assertEqual(self.issue(draft, "z", "i-z"), original)
        self.rejected("issue", 409, "request_conflict", revision=rev, line_id="a", request_no="i-z")
        self.assertEqual(self.ok("receipt", request_no="i-z"), original)
        manifest = self.ok("seal", revision=rev, delivery_no="desk")
        self.assertEqual([(entry["line_id"], entry["receipt"]) for entry in manifest["entries"]], [("z", original)])

    def test_v6_repeat_initialization_preserves_user_data(self):
        draft = self.freeze(tag="user-entered", line_ids=("custom",))
        rev = draft["revision"]
        self.assertEqual(rev, 1)
        observed = self.listen(draft, "custom-listen", "custom")
        self.approve(draft, "custom", "custom-admit")
        receipt = self.issue(draft, "custom", "custom-issue")
        for _ in range(2):
            self.open_server()
            candidates = self.ok("candidates", revision=rev, line_id="custom")["candidates"]
            self.assertEqual(candidates, [{key: value for key, value in observed.items() if key != "line_ids"}])
            self.assertEqual(self.ok("receipt", request_no="custom-issue"), receipt)
            self.rejected("candidates", 404, "revision_not_found", revision=2, line_id="z")
        self.assertEqual(self.freeze(tag="next")["revision"], 2)
