from tests import WorkroomTestCase


class HandoffTests(WorkroomTestCase):
    def test_v7_pending_not_issued_and_complete_after_missing(self):
        draft = self.freeze()
        rev = draft["revision"]
        self.listen(draft, "first", "z")
        self.listen(draft, "second", "a")
        self.approve(draft, "z", "a-z")
        self.approve(draft, "a", "a-a")
        initial = self.rejected("seal", 409, "edition_incomplete", revision=rev, delivery_no="desk")
        self.assertEqual(initial["missing"], ["z", "a"])
        first = self.issue(draft, "z", "i-z")
        missing = self.rejected("seal", 409, "edition_incomplete", revision=rev, delivery_no="desk")
        self.assertEqual(missing["missing"], ["a"])
        self.rejected("delivery", 404, "delivery_not_found", delivery_no="desk")
        self.rejected("receipt", 404, "receipt_not_found", request_no="i-a")
        last = self.issue(draft, "a", "i-a")
        manifest = self.ok("seal", revision=rev, delivery_no="desk")
        self.assertEqual([item["receipt"] for item in manifest["entries"]], [first, last])
        self.assertEqual(self.ok("delivery", delivery_no="desk"), manifest)

    def test_v8_reverse_issue_order_and_historical_provenance(self):
        old = self.freeze(tag="old", line_ids=("z", "a"))
        self.listen(old, "heard-z", "z")
        self.listen(old, "heard-a", "a")
        self.approve(old, "z", "old-a-z")
        self.approve(old, "a", "old-a-a")
        old_a = self.issue(old, "a", "old-i-a")
        old_z = self.issue(old, "z", "old-i-z")
        first = self.ok("seal", revision=old["revision"], delivery_no="old-delivery")
        self.assertEqual(first, {"revision": old["revision"], "delivery_no": "old-delivery", "entries": [
            {"position": 1, "line_id": "z", "text": "old z", "receipt": old_z},
            {"position": 2, "line_id": "a", "text": "old a", "receipt": old_a},
        ]})
        self.assertEqual([entry["receipt"]["source"] for entry in first["entries"]], ["take/old", "take/old"])
        self.open_server()
        new = self.freeze(tag="new", line_ids=("a", "z"))
        self.listen(new, "heard-z", "z")
        self.listen(new, "new-heard-a", "a")
        self.approve(new, "z", "new-a-z")
        self.approve(new, "a", "new-a-a")
        new_z = self.issue(new, "z", "new-i-z")
        new_a = self.issue(new, "a", "new-i-a")
        second = self.ok("seal", revision=new["revision"], delivery_no="new-delivery")
        self.assertEqual(second, {"revision": new["revision"], "delivery_no": "new-delivery", "entries": [
            {"position": 1, "line_id": "a", "text": "new a", "receipt": new_a},
            {"position": 2, "line_id": "z", "text": "new z", "receipt": new_z},
        ]})
        self.assertEqual([entry["receipt"]["source"] for entry in second["entries"]], ["take/new", "take/new"])
        self.assertEqual(self.ok("delivery", delivery_no="old-delivery"), first)
        self.assertEqual(self.ok("delivery", delivery_no="new-delivery"), second)
        self.assertEqual(self.ok("receipt", request_no="old-i-z"), old_z)
        self.assertEqual(self.ok("seal", revision=old["revision"], delivery_no="old-delivery"), first)
        self.rejected("seal", 409, "delivery_conflict", revision=new["revision"], delivery_no="old-delivery")
        self.assertEqual(self.ok("delivery", delivery_no="old-delivery"), first)

    def test_later_optional_issue_leaves_sealed_copy_fixed(self):
        draft = self.freeze(required=("z",))
        rev = draft["revision"]
        self.listen(draft, "first", "z")
        self.listen(draft, "second", "a")
        self.approve(draft, "z", "a-z")
        first = self.issue(draft, "z", "i-z")
        early = self.ok("seal", revision=rev, delivery_no="first-desk")
        self.assertEqual([entry["receipt"] for entry in early["entries"]], [first])
        self.approve(draft, "a", "a-a")
        last = self.issue(draft, "a", "i-a")
        late = self.ok("seal", revision=rev, delivery_no="next-desk")
        self.assertEqual([entry["receipt"] for entry in late["entries"]], [first, last])
        self.assertEqual(self.ok("delivery", delivery_no="first-desk"), early)
