import os
from tests import WorkroomTestCase
from correction.policy import POLICY_ENV

A, B, C, D = "A", "B", "C", "D"


class CorrectionTests(WorkroomTestCase):
    def set_policy(self, policy):
        previous = os.environ.get(POLICY_ENV)
        os.environ[POLICY_ENV] = policy

        def restore():
            if previous is None:
                os.environ.pop(POLICY_ENV, None)
            else:
                os.environ[POLICY_ENV] = previous

        self.addCleanup(restore)

    def seed_pair(self):
        """Old book with required A, B first issued from one original listening p/q."""
        draft = self.ok(
            "freeze", title="青溪试读册",
            lines=[{"line_id": line_id, "position": position, "text": body, "required": position <= 2}
                   for position, (line_id, body) in enumerate(
                       [(A, "请从木门进。"), (B, "沿石阶向左。"),
                        (C, "台边有扶手。"), (D, "墙旁有座位。")], start=1)],
            clips=[{"clip_id": "original", "source": "试读册/原片", "available": True, "line_ids": [A, B]},
                   {"clip_id": "supplement", "source": "试读册/补听", "available": True,
                    "line_ids": [A, B, C, D]}],
        )
        revision = draft["revision"]
        self.ok("listen", revision=revision, clip=draft["clips"][0], occurrence="p",
                heard_text="请从木门进。", line_ids=[A])
        self.ok("listen", revision=revision, clip=draft["clips"][0], occurrence="q",
                heard_text="沿石阶向左。", line_ids=[B])
        for line_id in (A, B):
            self.approve(draft, line_id, f"admit-{line_id}")
        receipts = {line_id: self.issue(draft, line_id, f"issue-{line_id}") for line_id in (A, B)}
        self.ok("seal", revision=revision, delivery_no="first-book")
        # Pre-confirmation unused listening covering B.
        self.ok("listen", revision=revision, clip=draft["clips"][1], occurrence="u",
                heard_text="沿石阶向左。", line_ids=[B])
        return {"draft": draft, "revision": revision, "receipts": receipts,
                "supplement": draft["clips"][1]}

    def coalesce(self, scene, request_no="report-1"):
        return self.ok("coalesce", revision=scene["revision"], request_no=request_no,
                       issue_nos=["issue-B", "issue-A"])

    def test_coalesce_announces_policy_and_validates(self):
        self.set_policy("retain_earlier")
        scene = self.seed_pair()
        # Format errors.
        self.rejected("coalesce", 400, "invalid_input", revision=scene["revision"],
                      request_no="report-3", issue_nos=["issue-A"])
        self.rejected("coalesce", 400, "duplicate_identifier", revision=scene["revision"],
                      request_no="report-4", issue_nos=["issue-A", "issue-A"])
        self.rejected("coalesce", 400, "invalid_input", revision=scene["revision"],
                      request_no="report-5", issue_nos="issue-A")
        # Unknown references.
        self.rejected("coalesce", 404, "receipt_not_found", revision=scene["revision"],
                      request_no="report-6", issue_nos=["issue-A", "issue-Z"])
        self.rejected("coalesce", 404, "revision_not_found", revision=scene["revision"] + 1,
                      request_no="report-7", issue_nos=["issue-A", "issue-B"])
        self.rejected("correction-status", 404, "report_not_found", report_no="report:nope")
        report = self.coalesce(scene)
        self.assertEqual(report["revision"], scene["revision"])
        self.assertEqual(report["policy"], "retain_earlier")
        self.assertTrue(report["report_no"])
        # Same request replays the first response.
        self.assertEqual(self.coalesce(scene), report)
        # Changed parameters conflict.
        self.rejected("coalesce", 409, "request_conflict", revision=scene["revision"],
                      request_no="report-1", issue_nos=["issue-A", "admit-A"])
        # A second report for the same revision conflicts.
        self.rejected("coalesce", 409, "correction_exists", revision=scene["revision"],
                      request_no="report-2", issue_nos=["issue-A", "issue-B"])

    def test_retain_earlier_marks_later_line_and_repairs_only_it(self):
        self.set_policy("retain_earlier")
        scene = self.seed_pair()
        report = self.coalesce(scene)
        status = self.ok("correction-status", report_no=report["report_no"])
        self.assertIsNone(status["repair_receipt_no"])
        self.assertEqual(status["policy"], "retain_earlier")
        self.assertEqual([(row["line_id"], row["status"]) for row in status["lines"]],
                         [(A, "active"), (B, "needs_basis")])
        self.assertEqual(status["lines"][0]["effective_basis"]["occurrence"], "p")
        self.assertEqual(status["lines"][1]["issue_no"], "issue-B")
        self.assertIsNone(status["lines"][1]["effective_basis"])
        # New seal refuses, listing only the later line by script order.
        refusal = self.rejected("seal", 409, "edition_incomplete",
                                revision=scene["revision"], delivery_no="second-book")
        self.assertEqual(refusal["missing"], [B])
        # A pre-confirmation listening cannot repair even though unused.
        self.rejected("revalidate", 409, "occurrence_predates_confirmation",
                      report_no=report["report_no"], request_no="repair-u",
                      line_id=B, occurrence="u")
        # The retained earlier line cannot be repaired.
        self.ok("listen", revision=scene["revision"], clip=scene["supplement"], occurrence="r",
                heard_text="请从木门进。", line_ids=[A])
        self.rejected("revalidate", 409, "policy_retains_earlier",
                      report_no=report["report_no"], request_no="repair-A",
                      line_id=A, occurrence="r")
        # Repair the later line.
        self.ok("listen", revision=scene["revision"], clip=scene["supplement"], occurrence="v",
                heard_text="沿石阶向左。", line_ids=[B])
        repaired = self.ok("revalidate", report_no=report["report_no"], request_no="repair-B",
                           line_id=B, occurrence="v")
        self.assertIn("repair:", repaired["repair_receipt_no"])
        self.assertEqual([(row["line_id"], row["status"]) for row in repaired["lines"]],
                         [(A, "active"), (B, "active")])
        self.assertEqual([row["effective_basis"]["occurrence"] for row in repaired["lines"]],
                         ["p", "v"])
        book = self.ok("seal", revision=scene["revision"], delivery_no="second-book")
        self.assertEqual([entry["line_id"] for entry in book["entries"]], [A, B])
        self.assertEqual([entry["receipt"] for entry in book["entries"]],
                         [scene["receipts"][A], scene["receipts"][B]])
        self.assertEqual([entry["correction"]["effective_basis"]["occurrence"]
                          for entry in book["entries"]], ["p", "v"])
        self.assertEqual({entry["correction"]["report_no"] for entry in book["entries"]},
                         {report["report_no"]})
        self.assertEqual({entry["correction"]["repair_receipt_no"] for entry in book["entries"]},
                         {repaired["repair_receipt_no"]})
        # Replays keep their original numbers.
        self.assertEqual(self.ok("delivery", delivery_no="first-book"),
                         self.ok("seal", revision=scene["revision"], delivery_no="first-book"))
        self.assertEqual(self.ok("delivery", delivery_no="first-book")["entries"][1]["receipt"],
                         scene["receipts"][B])
        for line_id in (A, B):
            self.assertEqual(self.ok("receipt", request_no=f"issue-{line_id}"), scene["receipts"][line_id])
        self.assertEqual(self.ok("correction-status", report_no=report["report_no"]), repaired)

    def test_resolve_pair_two_pending_then_repair(self):
        self.set_policy("resolve_pair")
        scene = self.seed_pair()
        report = self.coalesce(scene)
        status = self.ok("correction-status", report_no=report["report_no"])
        self.assertEqual([row["status"] for row in status["lines"]],
                         ["needs_basis", "needs_basis"])
        refusal = self.rejected("seal", 409, "edition_incomplete",
                                revision=scene["revision"], delivery_no="second-book")
        self.assertEqual(refusal["missing"], [A, B])
        self.rejected("revalidate", 409, "occurrence_predates_confirmation",
                      report_no=report["report_no"], request_no="repair-u",
                      line_id=B, occurrence="u")
        self.rejected("revalidate", 409, "line_not_in_report", report_no=report["report_no"],
                      request_no="repair-C", line_id=C, occurrence="r")
        self.ok("listen", revision=scene["revision"], clip=scene["supplement"], occurrence="r",
                heard_text="请从木门进。", line_ids=[A])
        repaired = self.ok("revalidate", report_no=report["report_no"], request_no="repair-1",
                           line_id=A, occurrence="r")
        self.assertEqual([row["status"] for row in repaired["lines"]], ["active", "active"])
        self.assertEqual([row["effective_basis"]["occurrence"] for row in repaired["lines"]],
                         ["r", "q"])
        self.assertEqual([row["effective_basis"]["source"] for row in repaired["lines"]],
                         ["试读册/补听", "试读册/原片"])
        # Same number same params replays; changed params conflict.
        self.assertEqual(self.ok("revalidate", report_no=report["report_no"], request_no="repair-1",
                                 line_id=A, occurrence="r"), repaired)
        self.rejected("revalidate", 409, "request_conflict", report_no=report["report_no"],
                      request_no="repair-1", line_id=B, occurrence="r")
        # Only one repair may conclude.
        self.rejected("revalidate", 409, "correction_concluded", report_no=report["report_no"],
                      request_no="repair-2", line_id=B, occurrence="r")
        self.rejected("revalidate", 409, "correction_concluded", report_no=report["report_no"],
                      request_no="repair-3", line_id=C, occurrence="r")
        book = self.ok("seal", revision=scene["revision"], delivery_no="second-book")
        self.assertEqual([entry["correction"]["effective_basis"]["occurrence"]
                          for entry in book["entries"]], ["r", "q"])

    def test_old_book_replays_while_pending_and_after_restart(self):
        self.set_policy("resolve_pair")
        scene = self.seed_pair()
        old_book = self.ok("delivery", delivery_no="first-book")
        report = self.coalesce(scene)
        # The already-sealed old book still replays unchanged, and so does its seal.
        self.assertEqual(self.ok("seal", revision=scene["revision"], delivery_no="first-book"),
                         old_book)
        departure = self.rejected("seal", 409, "edition_incomplete",
                                  revision=scene["revision"], delivery_no="third-book")
        self.assertEqual(departure["missing"], [A, B])
        # Replace and repair, then restart and re-read everything by original number.
        self.ok("listen", revision=scene["revision"], clip=scene["supplement"], occurrence="r",
                heard_text="请从木门进。", line_ids=[A])
        repaired = self.ok("revalidate", report_no=report["report_no"], request_no="repair-1",
                           line_id=A, occurrence="r")
        second_book = self.ok("seal", revision=scene["revision"], delivery_no="second-book")
        self.open_server()
        self.assertEqual(self.ok("delivery", delivery_no="first-book"), old_book)
        self.assertEqual(self.ok("delivery", delivery_no="second-book"), second_book)
        self.assertEqual(self.ok("correction-status", report_no=report["report_no"]), repaired)
        self.assertEqual(self.ok("coalesce", revision=scene["revision"], request_no="report-1",
                                 issue_nos=["issue-B", "issue-A"]), report)
        for line_id in (A, B):
            self.assertEqual(self.ok("receipt", request_no=f"issue-{line_id}"),
                             scene["receipts"][line_id])
        self.assertEqual(self.ok("seal", revision=scene["revision"], delivery_no="first-book"),
                         old_book)
        self.assertEqual([entry["correction"]["effective_basis"]["occurrence"]
                          for entry in second_book["entries"]], ["r", "q"])

    def test_coalesce_rejects_non_required_and_foreign_receipts(self):
        self.set_policy("resolve_pair")
        scene = self.seed_pair()
        # Optional C is admitted and issued to obtain a non-required receipt.
        self.ok("listen", revision=scene["revision"], clip=scene["supplement"], occurrence="c-basis",
                heard_text="台边有扶手。", line_ids=[C])
        self.approve(scene["draft"], C, "admit-C")
        self.issue(scene["draft"], C, "issue-C")
        self.rejected("coalesce", 409, "not_required_line", revision=scene["revision"],
                      request_no="report-C", issue_nos=["issue-C", "issue-A"])
        # A receipt belonging to another revision cannot be coalesced here.
        other = self.freeze(tag="other", line_ids=("X", "Y"))
        self.listen(other, "heard", "X")
        self.approve(other, "X", "other-admit-X")
        foreign = self.issue(other, "X", "other-issue-X")
        self.rejected("coalesce", 409, "receipt_conflict", revision=scene["revision"],
                      request_no="report-foreign", issue_nos=["issue-A", foreign["request_no"]])

    def test_revalidate_validation_errors(self):
        self.set_policy("resolve_pair")
        scene = self.seed_pair()
        report = self.coalesce(scene)
        self.rejected("revalidate", 404, "report_not_found", report_no="report:nope",
                      request_no="repair-x", line_id=A, occurrence="r")
        self.rejected("revalidate", 404, "observation_not_found", report_no=report["report_no"],
                      request_no="repair-x", line_id=A, occurrence="missing")
        # Occurrence outside the line's named coverage.
        self.ok("listen", revision=scene["revision"], clip=scene["supplement"], occurrence="only-c",
                heard_text="台边有扶手。", line_ids=[C])
        self.rejected("revalidate", 409, "occurrence_does_not_cover_line",
                      report_no=report["report_no"], request_no="repair-x",
                      line_id=A, occurrence="only-c")
        self.rejected("revalidate", 400, "invalid_input", report_no=report["report_no"],
                      request_no="repair-x", line_id=A, occurrence=123)

    def test_repair_keeps_other_pending_lines_and_reserves_occurrence(self):
        self.set_policy("resolve_pair")
        scene = self.seed_pair()
        report = self.coalesce(scene)
        self.ok("listen", revision=scene["revision"], clip=scene["supplement"], occurrence="s",
                heard_text="补听。", line_ids=[B, C, D])
        self.approve(scene["draft"], C, "admit-C")
        # s backs pending C; using it to repair B would break C.
        self.rejected("revalidate", 409, "repair_breaks_pending_basis",
                      report_no=report["report_no"], request_no="repair-B",
                      line_id=B, occurrence="s")
        # A refused number may be retried after a replacement basis arrives.
        self.ok("listen", revision=scene["revision"], clip=scene["supplement"], occurrence="t",
                heard_text="补听二。", line_ids=[C])
        repaired = self.ok("revalidate", report_no=report["report_no"], request_no="repair-B",
                           line_id=B, occurrence="s")
        self.assertEqual([row["effective_basis"]["occurrence"] for row in repaired["lines"]],
                         ["p", "s"])
        # The repair occupies s; D (only covered by s) cannot gain admission.
        self.rejected("admit", 409, "no_independent_basis", revision=scene["revision"],
                      line_id=D, request_no="admit-D")
        # C still signs from t, the independent remainder.
        self.assertEqual(self.issue(scene["draft"], C, "issue-C")["occurrence"], "t")
        book = self.ok("seal", revision=scene["revision"], delivery_no="second-book")
        self.assertEqual([(entry["line_id"], entry["receipt"]["occurrence"],
                           entry.get("correction", {}).get("effective_basis", {}).get("occurrence"))
                          for entry in book["entries"]],
                         [(A, "p", "p"), (B, "q", "s"), (C, "t", None)])
