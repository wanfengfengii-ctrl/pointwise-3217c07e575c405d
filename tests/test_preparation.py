from tests import WorkroomTestCase


class PreparationTests(WorkroomTestCase):
    def test_v1_same_text_distinct_occurrences(self):
        draft = self.freeze()
        rev = draft["revision"]
        first = self.listen(draft, "second-label", "z", "a")
        second = self.listen(draft, "first-label", "z", "a")
        self.assertLess(first["occurrence_order"], second["occurrence_order"])
        for line in ("z", "a"):
            candidates = self.ok("candidates", revision=rev, line_id=line)["candidates"]
            self.assertEqual([row["occurrence"] for row in candidates], ["second-label", "first-label"])
            self.assertEqual([row["source"] for row in candidates], ["take/morning", "take/morning"])
            self.assertEqual([row["clip_id"] for row in candidates], ["walk", "walk"])
            self.assertEqual([row["heard_text"] for row in candidates], [first["heard_text"], first["heard_text"]])
            self.assertEqual([row["revision"] for row in candidates], [rev, rev])
        self.rejected("listen", 409, "occurrence_exists", revision=rev, clip=draft["clips"][0],
                      occurrence="second-label", heard_text="重复编号", line_ids=["a"])
        self.assertEqual(len(self.ok("candidates", revision=rev, line_id="z")["candidates"]), 2)

    def test_v1_invalid_manifest_leaves_no_partial_revision(self):
        prior = self.freeze()["revision"]
        line = {"line_id": "live", "position": 1, "text": "路口", "required": True}
        clip = {"clip_id": "walk", "source": "take/new", "available": True, "line_ids": ["gone"]}
        self.rejected("freeze", 400, "invalid_line_order", title="坏顺序",
                      lines=[{**line, "position": 2}], clips=[])
        self.rejected("freeze", 400, "dangling_clip_line", title="坏引用", lines=[line], clips=[clip])
        self.rejected("candidates", 404, "revision_not_found", revision=prior + 1, line_id="live")
        clean = self.ok("freeze", title="修正稿", lines=[line], clips=[{**clip, "line_ids": ["live"]}])
        self.assertEqual(clean["revision"], prior + 1)
        self.assertEqual(self.ok("candidates", revision=clean["revision"], line_id="live")["candidates"], [])

    def test_v1_named_coverage_and_coverage_limit(self):
        line_ids = ("z", "a", "outside")
        draft = self.ok(
            "freeze", title="实际覆盖",
            lines=[{"line_id": line, "position": index, "text": line, "required": True}
                   for index, line in enumerate(line_ids, start=1)],
            clips=[{"clip_id": "walk", "source": "take/named", "available": True, "line_ids": ["z", "a"]},
                   {"clip_id": "silent", "source": "take/silent", "available": False, "line_ids": ["a"]}],
        )
        rev = draft["revision"]
        self.listen(draft, "only-z", "z")
        first = self.ok("candidates", revision=rev, line_id="z")["candidates"]
        self.assertEqual([row["occurrence"] for row in first], ["only-z"])
        self.assertEqual(self.ok("candidates", revision=rev, line_id="a")["candidates"], [])
        self.rejected("listen", 400, "coverage_outside_clip", revision=rev, clip=draft["clips"][0],
                      occurrence="rejected", heard_text="片外", line_ids=["z", "outside"])
        self.rejected("listen", 400, "clip_unavailable", revision=rev, clip=draft["clips"][1],
                      occurrence="unavailable", heard_text="缺片", line_ids=["a"])
        self.assertEqual(self.ok("candidates", revision=rev, line_id="z")["candidates"], first)
        self.assertEqual(self.ok("candidates", revision=rev, line_id="a")["candidates"], [])
        self.assertEqual(self.ok("candidates", revision=rev, line_id="outside")["candidates"], [])

    def test_v1_candidate_errors_and_empty_result(self):
        rev = self.freeze()["revision"]
        self.rejected("candidates", 404, "revision_not_found", revision=rev + 1, line_id="z")
        self.rejected("candidates", 404, "line_not_found", revision=rev, line_id="unknown")
        self.assertEqual(self.ok("candidates", revision=rev, line_id="a"), {
            "revision": rev, "line_id": "a", "candidates": [],
        })

    def test_v2_wrong_revision_with_same_clip_label(self):
        old = self.freeze(tag="old")
        new = self.freeze(tag="new")
        self.listen(old, "heard", "z")
        self.assertEqual(old["clips"][0]["clip_id"], new["clips"][0]["clip_id"])
        self.rejected("listen", 400, "clip_wrong_revision", revision=new["revision"],
                      clip=old["clips"][0], occurrence="heard", heard_text="旧稿", line_ids=["z"])
        self.assertEqual(self.ok("candidates", revision=new["revision"], line_id="z")["candidates"], [])
        self.listen(new, "heard", "z")
        old_row, = self.ok("candidates", revision=old["revision"], line_id="z")["candidates"]
        new_row, = self.ok("candidates", revision=new["revision"], line_id="z")["candidates"]
        self.assertEqual((old_row["revision"], old_row["source"]), (old["revision"], "take/old"))
        self.assertEqual((new_row["revision"], new_row["source"]), (new["revision"], "take/new"))
