"""Tests of review_apply.py: a picked option becomes files in the worktree, then a commit that update links to the pick.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import os
import tempfile
import unittest

import fixture
import review_answers
import review_file
import review_page
from review_apply import apply_pick
from review_file import ReviewError
from review_git import option_result


class ApplyCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.shas, self.folder, _ = fixture.make_page(os.path.realpath(self._tmp.name))
        self.repo = self.shas["repo"]
        fixture.with_options(self.folder)
        self.review = review_file.load(self.folder)
        text = "walkthrough-answers fixture branch v2 %s\npick c1.s1 2\n" % self.review["pages"]["2"]["build"]
        review_answers.record(self.review, review_answers.parse(text), text)
        self.picked = self.review["items"]["c1.s1"]["thread"][-1]["picked"]

    def path(self, name):
        return os.path.join(self.repo, name)

    def read(self, name):
        with open(self.path(name), encoding="utf-8", newline="") as f:
            return f.read()

    def dirty(self):
        return fixture.run_git(self.repo, "status", "--porcelain", "--untracked-files=no")

    def commit_pick(self):
        apply_pick(self.review, self.repo, "c1.s1")
        fixture.run_git(self.repo, "commit", "-am", "Use a constant in f1")
        return review_file.update(self.review, self.repo)

    def cut_new(self, section_id):
        files = review_file.section_files(self.review, self.repo)
        section = next(s for s in self.review["sections"] if s["id"] == section_id)
        section["steps"] = [{"id": "%s.s%d" % (section_id, n), "file": path, "parts": ["p%d" % p],
                             "text": "Step %d." % n}
                            for n, (path, p) in enumerate(
                                [(path, p) for path, diff in sorted(files[section_id].items())
                                 for p in range(1, len(diff.parts) + 1)], 1)]
        section["next"] = len(section["steps"]) + 1

    def build(self):
        review_file.save(self.folder, self.review)
        review_page.build(self.folder)
        data = review_file.load(self.folder)
        files = review_file.section_files(data, self.repo)
        hashes = review_file.hashes(data, files, review_file.section_commits(data, self.repo))
        return data, review_page.states(data, hashes)


class TestApply(ApplyCase):
    def test_apply_writes_the_option(self):
        written = apply_pick(self.review, self.repo, "c1.s1")
        self.assertEqual(written, ["app.py"])
        expected = option_result(self.repo, self.shas["c4"], self.picked)
        self.assertEqual(self.read("app.py"), expected["app.py"])
        self.assertEqual(self.review["items"]["c1.s1"]["applied"],
                         {"version": 3, "option": 2, "head": self.shas["c4"], "picked": self.picked})

    def test_apply_refuses(self):
        with self.assertRaisesRegex(ReviewError, "c1.s2 has no picked option"):
            apply_pick(self.review, self.repo, "c1.s2")
        with open(self.path("app.py"), "a", encoding="utf-8") as f:
            f.write("# changed\n")
        with self.assertRaisesRegex(ReviewError, "has changes. Commit or stash them first."):
            apply_pick(self.review, self.repo, "c1.s1")
        fixture.run_git(self.repo, "checkout", "app.py")
        fixture.run_git(self.repo, "commit", "--allow-empty", "-m", "x")
        moved = fixture.run_git(self.repo, "rev-parse", "HEAD")
        with self.assertRaisesRegex(ReviewError, "The branch is at %s, not at %s. Run update first."
                                    % (moved[:7], self.shas["c4"][:7])):
            apply_pick(self.review, self.repo, "c1.s1")
        self.assertNotIn("applied", self.review["items"]["c1.s1"])

    def test_apply_refuses_a_commit_item_and_a_branch_checked_out_nowhere(self):
        self.review["items"]["c1"] = {"thread": [{"version": 2, "answer": "pick", "option": 1, "hash": "x",
                                                  "picked": {"text": "Update app.py"}}]}
        with self.assertRaisesRegex(ReviewError, "c1 is a commit message or the branch name: use reword"):
            apply_pick(self.review, self.repo, "c1")
        fixture.run_git(self.repo, "checkout", "--detach")
        with self.assertRaisesRegex(ReviewError, "Check out feature in a worktree first."):
            apply_pick(self.review, self.repo, "c1.s1")

    def test_apply_refuses_a_path_outside_the_repository_and_writes_nothing(self):
        self.picked["steps"][1]["file"] = "../outside.txt"
        with self.assertRaisesRegex(ReviewError, "not a path in the repository"):
            apply_pick(self.review, self.repo, "c1.s1")
        self.assertEqual(self.dirty(), "")
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.repo), "outside.txt")))

    def test_apply_refuses_an_option_that_no_longer_applies(self):
        self.picked["steps"][0]["edits"][0]["old"] = "not in the file\n"
        with self.assertRaisesRegex(ReviewError, "The option does not apply to the head any more: .*Write the option again."):
            apply_pick(self.review, self.repo, "c1.s1")
        self.assertEqual(self.dirty(), "")

    def test_apply_does_not_overwrite_an_untracked_file(self):
        self.picked["steps"] = [{"file": "mine.txt", "text": "New.", "new": "from the option\n"},
                                {"file": "app.py", "text": "Same.", "edits": [{"old": "# end\n", "new": "# end!\n"}]}]
        with open(self.path("mine.txt"), "w", encoding="utf-8") as f:
            f.write("mine\n")
        with self.assertRaisesRegex(ReviewError, "mine.txt exists in .* but not in git. Move it away first."):
            apply_pick(self.review, self.repo, "c1.s1")
        self.assertEqual(self.read("mine.txt"), "mine\n")
        self.assertEqual(self.dirty(), "")
        self.assertNotIn("applied", self.review["items"]["c1.s1"])

    def test_apply_writes_nothing_when_a_parent_is_a_file(self):
        self.picked["steps"] = [{"file": "app.py", "text": "Same.", "edits": [{"old": "# end\n", "new": "# end!\n"}]},
                                {"file": "x/y.txt", "text": "New.", "new": "y\n"}]
        with open(self.path("x"), "w", encoding="utf-8") as f:
            f.write("a file\n")
        with self.assertRaisesRegex(ReviewError, "x is a file in .*, not a folder"):
            apply_pick(self.review, self.repo, "c1.s1")
        self.assertEqual(self.dirty(), "")

    def test_apply_turns_a_write_error_into_a_review_error(self):
        from unittest import mock
        with mock.patch("review_apply.os.makedirs", side_effect=PermissionError("denied")):
            with self.assertRaisesRegex(ReviewError, "Cannot write app.py: .*denied"):
                apply_pick(self.review, self.repo, "c1.s1")

    def test_apply_creates_folders_and_keeps_line_ends(self):
        self.picked["steps"] = [{"file": "new/dir/f.txt", "text": "New.", "new": "a\r\nb\r\n"}]
        self.assertEqual(apply_pick(self.review, self.repo, "c1.s1"), ["new/dir/f.txt"])
        with open(self.path("new/dir/f.txt"), "rb") as f:
            self.assertEqual(f.read(), b"a\r\nb\r\n")


class TestApplyCommand(ApplyCase):
    def test_the_command_prints_what_it_wrote(self):
        import contextlib
        import io
        import walkthrough
        review_file.save(self.folder, self.review)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(walkthrough.main(["apply", self.folder, "c1.s1"]), 0)
        self.assertEqual(out.getvalue(), "Wrote option 2 of c1.s1 into: app.py. Commit these files, then run update.\n")
        self.assertEqual(review_file.load(self.folder)["items"]["c1.s1"]["applied"]["option"], 2)


class TestTheCommitOfAPick(ApplyCase):
    def test_the_commit_of_a_pick(self):
        lines = self.commit_pick()
        self.assertIn("c5 is option 2 of c1.s1.", lines)
        section = self.review["sections"][-1]
        self.assertEqual(section["id"], "c5")
        self.assertEqual(section["from"], {"item": "c1.s1", "option": 2})
        self.assertEqual(self.review["items"]["c1.s1"]["applied"]["commit"], section["commit"])
        self.cut_new("c5")
        data, states = self.build()
        for step in next(s for s in data["sections"] if s["id"] == "c5")["steps"]:
            self.assertEqual(states[step["id"]], ("approved", "Approved: you picked this code"))
            self.assertEqual(data["items"][step["id"]]["thread"][-1]["answer"], "auto")
        self.assertEqual(states["c1.s1"], ("approved", "Approved: option 2 (in c5)"))
        self.assertEqual(states["c5"][0], "open")
        with open(os.path.join(self.folder, "review.html"), encoding="utf-8") as f:
            self.assertIn("Approved: you picked this code", f.read())

    def test_a_commit_one_byte_off_is_not_linked(self):
        apply_pick(self.review, self.repo, "c1.s1")
        with open(self.path("app.py"), "a", encoding="utf-8") as f:
            f.write("#")
        fixture.run_git(self.repo, "commit", "-am", "Almost the option")
        lines = review_file.update(self.review, self.repo)
        self.assertEqual(lines, ["Added c5: Almost the option"])
        self.assertNotIn("from", self.review["sections"][-1])
        self.assertNotIn("commit", self.review["items"]["c1.s1"]["applied"])
        self.cut_new("c5")
        data, states = self.build()
        self.assertEqual({states[s["id"]][0] for s in data["sections"][-1]["steps"]}, {"open"})

    def test_a_merge_after_the_applied_head_is_not_linked(self):
        apply_pick(self.review, self.repo, "c1.s1")
        fixture.run_git(self.repo, "checkout", "app.py")
        fixture.run_git(self.repo, "checkout", "-q", "-b", "side", "main")
        with open(self.path("side.txt"), "w", encoding="utf-8") as f:
            f.write("side\n")
        fixture.run_git(self.repo, "add", "side.txt")
        fixture.run_git(self.repo, "commit", "-m", "Side")
        fixture.run_git(self.repo, "checkout", "-q", "feature")
        fixture.run_git(self.repo, "merge", "--no-ff", "side", "-m", "Merge side")
        self.assertEqual(review_file.update(self.review, self.repo), ["Added c5: Side"])  # no section for the merge
        self.assertNotIn("from", self.review["sections"][-1])
        self.assertNotIn("commit", self.review["items"]["c1.s1"]["applied"])

    def test_a_later_pick_does_not_change_the_linked_option(self):
        apply_pick(self.review, self.repo, "c1.s1")
        self.review["items"]["c1.s1"]["thread"].append(
            {"version": 3, "answer": "pick", "option": 1, "hash": "x", "picked": {"text": "o", "steps": [
                {"file": "app.py", "text": "t", "edits": [{"old": "# end\n", "new": "# end!\n"}]}]}})
        fixture.run_git(self.repo, "commit", "-am", "Use a constant in f1")
        review_file.update(self.review, self.repo)
        self.assertEqual(self.review["sections"][-1]["from"], {"item": "c1.s1", "option": 2})

    def test_a_different_commit_is_not_linked(self):
        apply_pick(self.review, self.repo, "c1.s1")
        with open(self.path("win.txt"), "a", encoding="utf-8", newline="") as f:
            f.write("d\r\n")
        fixture.run_git(self.repo, "commit", "-am", "Use a constant and add a line")
        lines = review_file.update(self.review, self.repo)
        self.assertEqual(lines, ["Added c5: Use a constant and add a line"])
        self.assertNotIn("from", self.review["sections"][-1])
        self.assertNotIn("commit", self.review["items"]["c1.s1"]["applied"])
        self.cut_new("c5")
        data, states = self.build()
        self.assertEqual({states[s["id"]][0] for s in data["sections"][-1]["steps"]}, {"open"})


if __name__ == "__main__":
    unittest.main()
