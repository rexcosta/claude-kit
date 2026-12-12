"""Tests of review_put.py: the steps and the replies of Claude go from a JSON file into the review file.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import copy
import os
import tempfile
import unittest

import fixture
import review_answers
import review_file
import review_page
from review_file import ReviewError
from review_put import put_replies, put_steps, read_json


class TestPutSteps(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.shas = fixture.make_repo(os.path.realpath(self._tmp.name))
        self.repo = self.shas["repo"]
        self.folder = review_file.start(self.repo, branch="feature", name="fixture")
        self.review = review_file.load(self.folder)
        self.files = review_file.section_files(self.review, self.repo)

    def section(self, sid):
        return next(s for s in self.review["sections"] if s["id"] == sid)

    def test_the_steps_of_two_sections(self):
        new = {"c1": [{"file": "app.py", "parts": ["p1"], "text": "Make f1 return 100."},
                      {"file": "app.py", "parts": ["p2"], "text": "Add extra()."}],
               "c4": [{"file": "app.py", "parts": ["p1"], "text": "Make f13 return 130."}]}
        errors, lines = put_steps(self.review, self.files, new)
        self.assertEqual((errors, lines), ([], ["c1: 2 steps", "c4: 1 step", "No steps: c2, c3."]))
        self.assertEqual(self.section("c1")["steps"], new["c1"])
        self.assertEqual(self.section("c4")["steps"], new["c4"])
        self.assertEqual(self.section("c1")["next"], 1)  # build gives the IDs
        self.assertIsNot(self.section("c1")["steps"][0], new["c1"][0])

    def test_the_last_line_and_the_warnings(self):
        review = copy.deepcopy(self.review)
        fixture.cut(review)
        new = {"c2": [{"file": "test_app.py", "parts": ["p1"], "text": "All the tests."},
                      {"file": "page.html", "parts": ["p1"], "text": "The script tag."}]}
        errors, lines = put_steps(review, self.files, new)
        self.assertEqual((errors, lines), ([], ["c2: 2 steps", "warning: c2.step1: changes 60 lines (more than 40)",
                                                "All the sections have steps."]))

    def test_errors_change_nothing(self):
        fixture.cut(self.review)
        before = copy.deepcopy(self.review)
        cases = [
            ({"c9": []}, ["c9: not a section of the review"]),
            ({"c1": {"file": "app.py"}}, ["c1: the steps are not a list"]),
            ({"c1": ["p1"]}, ["c1.step1: not an object"]),
            ({"c1": [{"file": "app.py", "parts": ["p1", "p2"], "text": "All.", "lines": 4}]},
             ['c1.step1: "lines" is not a field of a step (use file, parts, and text)']),
            ({"c1": [{"file": "app.py", "parts": "p1", "text": "x"}]}, ["c1.step1: the parts are not a list"]),
            ({"c1": [{"file": "app.py", "parts": ["p1"], "text": "Only the first part."}]},
             ["c1: p2 of app.py is in no step"]),
            ({"c2": [{"file": "test_app.py", "parts": ["p1:1-30"], "text": "x"},
                     {"file": "test_app.py", "parts": ["p1:31-59"], "text": "x"},
                     {"file": "page.html", "parts": ["p1"], "text": "x"}]},
             ["c2: added lines 60-60 of p1 of test_app.py are in no step"]),
            ({"c1": [{"file": "app.py", "parts": ["p1", "p2"], "text": ""}]}, ["c1.step1: no text"]),
            ({"c1": [{"id": "c1.s7", "file": "app.py", "parts": ["p1", "p2"], "text": "x"}]},
             ["c1.s7: the number is not lower than next (3)"]),
            ({"c1": []}, ["c1: no steps"]),
        ]
        for new, expected in cases:
            with self.subTest(expected[0]):
                errors, lines = put_steps(self.review, self.files, new)
                self.assertEqual((errors, lines), (expected, []))
                self.assertEqual(self.review, before)
        for new in ([], {}, "c1"):
            with self.subTest(new=new), self.assertRaisesRegex(ReviewError, "The file must be an object"):
                put_steps(self.review, self.files, new)

    def test_the_errors_of_other_sections_do_not_stop_the_steps(self):
        self.section("c1")["steps"] = [{"file": "app.py", "parts": ["p1"], "text": "Only the first part."}]
        errors, lines = put_steps(self.review, self.files, {"c4": [{"file": "app.py", "parts": ["p1"], "text": "x"}]})
        self.assertEqual((errors, lines), ([], ["c4: 1 step", "No steps: c2, c3."]))

    def test_a_step_with_the_same_code_keeps_its_id(self):
        fixture.cut(self.review)  # c2: c2.s1 (p1:1-30), c2.s2 (p1:31-60) of test_app.py, c2.s3 (page.html p1); next is 4
        new = {"c2": [{"file": "page.html", "parts": ["p1"], "text": "A better text."},
                      {"file": "test_app.py", "parts": ["p1:1-10"], "text": "The first tests."},
                      {"file": "test_app.py", "parts": ["p1:11-30"], "text": "More tests."},
                      {"file": "test_app.py", "parts": ["p1:31-60"], "text": "The last tests."}]}
        errors, lines = put_steps(self.review, self.files, new)
        self.assertEqual(errors, [])
        self.assertEqual([step.get("id") for step in self.section("c2")["steps"]], ["c2.s3", None, None, "c2.s2"])
        self.assertEqual(self.section("c2")["steps"][0]["text"], "A better text.")
        self.assertEqual(review_file.assign_ids(self.review), ["c2.s4", "c2.s5"])  # an ID is not used again

    def test_an_id_in_the_file_stays(self):
        fixture.cut(self.review)
        new = {"c1": [{"id": "c1.s2", "file": "app.py", "parts": ["p1"], "text": "x"},
                      {"file": "app.py", "parts": ["p2"], "text": "y"}]}
        errors, _ = put_steps(self.review, self.files, new)
        self.assertEqual(errors, [])
        # c1.s2 had p2: the file gives its ID to the step of p1, so the step of p2 gets no ID from it
        self.assertEqual([step.get("id") for step in self.section("c1")["steps"]], ["c1.s2", None])

    def test_the_marks_stay_when_the_text_of_a_step_changes(self):
        fixture.cut(self.review)
        review_file.save(self.folder, self.review)
        review_page.build(self.folder)
        review = review_file.load(self.folder)
        text = "walkthrough-answers fixture branch v1 %s\nok c1.s1 c1.s2\n" % review["pages"]["1"]["build"]
        review_answers.record(review, review_answers.parse(text), text)
        new = {"c1": [{"file": "app.py", "parts": ["p1"], "text": "A new text."},
                      {"file": "app.py", "parts": ["p2"], "text": "A second new text."}]}
        self.assertEqual(put_steps(review, self.files, new)[0], [])
        hashes = review_file.hashes(review, self.files, review_file.section_commits(review, self.repo))
        states = review_page.states(review, hashes)
        self.assertEqual((states["c1.s1"], states["c1.s2"]), (("approved", "Approved"), ("approved", "Approved")))

    def test_read_json(self):
        path = os.path.join(self.folder, "steps.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write('{"c4": [{"file": "app.py", "parts": ["p1"], "text": "é"}]}')
        self.assertEqual(read_json(path), {"c4": [{"file": "app.py", "parts": ["p1"], "text": "é"}]})
        with open(path, "w", encoding="utf-8") as f:
            f.write('{"c4": [')
        with self.assertRaisesRegex(ReviewError, "Cannot read .*steps.json"):
            read_json(path)
        with self.assertRaisesRegex(ReviewError, "Cannot read .*none.json"):
            read_json(os.path.join(self.folder, "none.json"))


class TestPutReplies(unittest.TestCase):
    """On the fixture after the answers of version 1: `no` on branch, c1.s1, and c1. The review is at version 2."""

    OPTIONS = [{"text": "Return 1000.", "steps": [
                   {"file": "app.py", "text": "Make f1 return 1000.",
                    "edits": [{"old": "    return 100\n", "new": "    return 1000\n"}]}]},
               {"text": "Return 10.", "steps": [
                   {"file": "app.py", "text": "Make f1 return 10.",
                    "edits": [{"old": "    return 100\n", "new": "    return 10\n"}]}]}]

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.shas, self.folder, _ = fixture.make_page(os.path.realpath(self._tmp.name))
        self.repo = self.shas["repo"]
        self.review = review_file.load(self.folder)
        text = ("walkthrough-answers fixture branch v1 %s\nok c1.s2\nno branch Use a better name.\nno c1.s1 Why 100?\n"
                "no c1 Name the two changes.\n" % self.review["pages"]["1"]["build"])
        review_answers.record(self.review, review_answers.parse(text), text)

    def thread(self, item_id):
        return self.review["items"][item_id]["thread"]

    def test_the_entries_get_the_version_of_the_review(self):
        new = {"c1.s1": {"reply": "The tests need a large value.", "options": self.OPTIONS},
               "c1": {"options": [{"text": "Change f1 and add extra()"}, {"text": "Update app.py"}]}}
        errors, lines = put_replies(self.review, self.repo, new)
        self.assertEqual((errors, lines), ([], ["c1.s1: reply, 2 options", "c1: 2 options",
                                                "No reply to the note: branch."]))
        self.assertEqual(self.thread("c1.s1")[-1],
                         {"version": 2, "reply": "The tests need a large value.", "options": self.OPTIONS})
        self.assertEqual(self.thread("c1")[-1], {"version": 2, "options": new["c1"]["options"]})
        self.assertEqual([entry.get("answer") for entry in self.thread("c1.s1")], ["no", None])
        errors, lines = put_replies(self.review, self.repo, {"branch": {"reply": "The name tells the feature."}})
        self.assertEqual((errors, lines), ([], ["branch: reply", "All the notes of version 1 have a reply."]))
        self.assertEqual(self.thread("branch")[-1], {"version": 2, "reply": "The name tells the feature."})
        files = review_file.section_files(self.review, self.repo)
        self.assertEqual(review_file.check(self.review, files, self.repo), ([], []))

    def test_a_second_entry_of_the_version_replaces_the_first(self):
        put_replies(self.review, self.repo, {"c1.s1": {"reply": "First."}})
        errors, lines = put_replies(self.review, self.repo, {"c1.s1": {"version": 2, "reply": "Second.", "options": self.OPTIONS[:1]}})
        self.assertEqual(errors, [])
        self.assertEqual(lines[:2], ["c1.s1: reply, 1 option", "warning: c1.s1: 1 option (give 2 or 3)"])
        self.assertEqual([entry.get("reply") for entry in self.thread("c1.s1")], [None, "Second."])

    def test_the_entries_of_the_versions_before_stay(self):
        put_replies(self.review, self.repo, {"c1.s1": {"reply": "First.", "options": self.OPTIONS}})
        review_file.save(self.folder, self.review)
        review_page.build(self.folder)
        self.review = review_file.load(self.folder)
        text = "walkthrough-answers fixture branch v2 %s\nno c1.s1 Not these.\n" % self.review["pages"]["2"]["build"]
        review_answers.record(self.review, review_answers.parse(text), text)
        errors, _ = put_replies(self.review, self.repo, {"c1.s1": {"reply": "Then keep 100."}})
        self.assertEqual(errors, [])
        self.assertEqual([(e["version"], e.get("answer"), e.get("reply")) for e in self.thread("c1.s1")],
                         [(1, "no", None), (2, None, "First."), (2, "no", None), (3, None, "Then keep 100.")])

    def test_an_item_without_a_thread(self):
        errors, lines = put_replies(self.review, self.repo, {"c4": {"reply": "This message is short."}})
        self.assertEqual(errors, [])
        self.assertEqual(self.thread("c4"), [{"version": 2, "reply": "This message is short."}])

    def test_errors_change_nothing(self):
        before = copy.deepcopy(self.review)
        bad = copy.deepcopy(self.OPTIONS)
        bad[1]["steps"][0]["edits"][0]["old"] = "    return 999\n"
        cases = [
            ({"c9.s1": {"reply": "x"}}, ["c9.s1: not an item of the review"]),
            ({"c1.s1": "x"}, ["c1.s1: not an object"]),
            ({"c1.s1": {"reply": "x", "note": "y"}}, ['c1.s1: "note" is not a field of an entry (use reply and options)']),
            ({"c1.s1": {"version": 1, "reply": "x"}}, ["c1.s1: the review is at version 2, not 1 (you can omit the version)"]),
            ({"c1.s1": {}}, ["c1.s1: no reply and no options"]),
            ({"c1.s1": {"options": []}}, ["c1.s1: no reply and no options"]),
            ({"c1.s1": {"reply": " "}}, ["c1.s1: the reply is empty"]),
            ({"c1.s1": {"options": bad}}, ["c1.s1 option 2 step 1: edit 1: the old text occurs 0 times in app.py"]),
            ({"c1.s1": {"options": self.OPTIONS * 2}}, ["c1.s1: 4 options (at most 3)"]),
            ({"branch": {"options": [{"text": "a..b"}, {"text": "ok-name"}]}}, ['branch option 1: "a..b" is not a branch name']),
            ({"c1": {"reply": "Good."}, "c1.s1": {"options": "x"}}, ["c1.s1: the options are not a list"]),
        ]
        for new, expected in cases:
            with self.subTest(expected[0]):
                errors, lines = put_replies(self.review, self.repo, new)
                self.assertEqual((errors, lines), (expected, []))
                self.assertEqual(self.review, before)
        for new in ([], {}, "c1"):
            with self.subTest(new=new), self.assertRaisesRegex(ReviewError, "The file must be an object"):
                put_replies(self.review, self.repo, new)


if __name__ == "__main__":
    unittest.main()
