"""Tests of review_apply.py: a picked option becomes files in the worktree, then a commit that update links to the pick.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import contextlib
import copy
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from unittest import mock

import fixture
import review_answers
import review_apply
import review_file
import review_page
from review_apply import apply_pick, reword
from review_file import ReviewError
from review_git import GitError, git, git_bytes, option_result


def gh_path(folder):
    """The environment with the `gh` of `folder` before the other programs."""
    return mock.patch.dict(os.environ, {"PATH": folder + os.pathsep + os.environ["PATH"]})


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

    def test_apply_refuses_a_link_into_the_git_folder(self):
        # m7: a tracked link to .git, and an option that writes a file below the link: the file would go into .git.
        os.symlink(".git", self.path("link"))
        fixture.run_git(self.repo, "add", "link")
        fixture.run_git(self.repo, "commit", "--quiet", "-m", "Add a link to the git folder")
        review_file.update(self.review, self.repo)
        self.picked["steps"] = [{"file": "link/hooks/post-checkout", "text": "New.", "new": "#!/bin/sh\necho hi\n"}]
        with self.assertRaisesRegex(ReviewError, '"link/hooks/post-checkout" is not a path in the repository'):
            apply_pick(self.review, self.repo, "c1.s1")
        self.assertFalse(os.path.lexists(os.path.join(self.repo, ".git", "hooks", "post-checkout")))
        self.assertNotIn("applied", self.review["items"]["c1.s1"])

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


class TestApplyForAPr(ApplyCase):
    """`apply` in the review of a PR: it gets the state of the PR from gh, and stops for a merged or closed PR."""

    def setUp(self):
        super().setUp()
        self.review["branch"]["pr"] = 7
        self.unread = ("PR 7 could not be read (gh pr view 7 failed: error connecting to api.github.com), "
                       "so apply did not get its state.")

    def state(self, state):
        """A fake gh that gives `state` for each PR."""
        return gh_path(fixture.fake_gh(os.path.dirname(self.repo), {"state": state}))

    def test_apply_stops_for_a_merged_or_closed_pr(self):
        before = copy.deepcopy(self.review)
        for state in ("MERGED", "CLOSED"):
            with self.subTest(state), self.state(state):
                with self.assertRaisesRegex(ReviewError, r"^PR 7 is %s, so apply does not change its branch\.$" % state.lower()):
                    apply_pick(self.review, self.repo, "c1.s1")
                self.assertEqual(self.dirty(), "")
                self.assertEqual(self.review, before)

    def test_apply_writes_the_option_for_an_open_pr(self):
        notes = []
        with self.state("OPEN"):
            self.assertEqual(apply_pick(self.review, self.repo, "c1.s1", notes), ["app.py"])
        self.assertEqual(notes, [])
        self.assertEqual(self.review["items"]["c1.s1"]["applied"]["option"], 2)

    def test_apply_continues_when_gh_does_not_give_the_state(self):
        # Offline, or with gh logged out: apply does its work, as update does (N-2), and one line tells it.
        notes = []
        with gh_path(fixture.failing_gh(os.path.dirname(self.repo))):
            self.assertEqual(apply_pick(self.review, self.repo, "c1.s1", notes), ["app.py"])
            self.assertEqual(notes, [self.unread])
            fixture.run_git(self.repo, "checkout", "app.py")
            self.assertEqual(apply_pick(self.review, self.repo, "c1.s1"), ["app.py"])  # a list for the line is optional

    def test_the_state_comes_after_the_checks_of_the_pick_and_before_the_checks_of_the_worktree(self):
        # An item with no pick is an error of the command, for each state of the PR. For a merged PR, an error
        # about the worktree would tell Claude to change a worktree for no result.
        with self.state("MERGED"):
            with self.assertRaisesRegex(ReviewError, "^c1.s2 has no picked option$"):
                apply_pick(self.review, self.repo, "c1.s2")
            fixture.run_git(self.repo, "checkout", "--detach")
            with self.assertRaisesRegex(ReviewError, "^PR 7 is merged, "):
                apply_pick(self.review, self.repo, "c1.s1")

    def test_the_review_of_a_branch_does_not_use_gh(self):
        self.review["branch"]["pr"] = None
        notes = []
        with self.state("MERGED"):
            self.assertEqual(apply_pick(self.review, self.repo, "c1.s1", notes), ["app.py"])
        self.assertEqual(notes, [])

    def command(self, gh):
        """Do `apply c1.s1` from the command line with the gh of the folder `gh`. Return the exit code, the output,
        and the errors."""
        import walkthrough
        review_file.save(self.folder, self.review)
        out, err = io.StringIO(), io.StringIO()
        with gh_path(gh), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = walkthrough.main(["apply", self.folder, "c1.s1"])
        return code, out.getvalue(), err.getvalue()

    def test_the_command_stops_for_a_merged_pr(self):
        gh = fixture.fake_gh(os.path.dirname(self.repo), {"state": "MERGED"})
        self.assertEqual(self.command(gh), (1, "", "Error: PR 7 is merged, so apply does not change its branch.\n"))
        self.assertNotIn("applied", review_file.load(self.folder)["items"]["c1.s1"])
        self.assertEqual(self.dirty(), "")

    def test_the_command_prints_the_line_about_gh_before_what_it_wrote(self):
        wrote = "Wrote option 2 of c1.s1 into: app.py. Commit these files, then run update.\n"
        self.assertEqual(self.command(fixture.failing_gh(os.path.dirname(self.repo))), (0, self.unread + "\n" + wrote, ""))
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
            html = f.read()
        self.assertIn("Approved: you picked this code", html)
        page = json.loads(re.search(r'<script type="application/json" id="review">(.*?)</script>', html, re.S).group(1))
        self.assertEqual([s["from"] for s in page["sections"]], [None] * 4 + [{"item": "c1.s1", "option": 2}])  # m8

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

    def test_a_commit_that_also_removes_an_almost_equal_file_is_not_linked(self):
        # The option adds tests.py. The commit adds it, and removes test_app.py, which has almost the same text. For
        # git, the commit gives a new path to test_app.py. The option does not remove a file, so this commit is not
        # the commit of the option: update compares the files of the commit without renamed files.
        text = git(self.repo, "show", "%s:test_app.py" % self.shas["c4"]) + "# more\n"
        self.picked["steps"] = [{"file": "tests.py", "text": "New.", "new": text}]
        self.assertEqual(apply_pick(self.review, self.repo, "c1.s1"), ["tests.py"])
        fixture.run_git(self.repo, "rm", "--quiet", "test_app.py")
        fixture.run_git(self.repo, "add", "tests.py")
        fixture.run_git(self.repo, "commit", "--quiet", "-m", "Move the tests")
        renamed = fixture.run_git(self.repo, "diff-tree", "-r", "--find-renames=50%", "--name-status", "HEAD^", "HEAD")
        self.assertRegex(renamed, r"^R\d+\ttest_app\.py\ttests\.py$")
        self.assertEqual(review_file.update(self.review, self.repo), ["Added c5: Move the tests"])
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


class TestReword(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp = os.path.realpath(self._tmp.name)
        self.config = config = os.path.join(tmp, "empty-gitconfig")
        open(config, "w").close()
        env = mock.patch.dict(os.environ, {
            "GIT_CONFIG_GLOBAL": config, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Tester", "GIT_AUTHOR_EMAIL": "tester@example.com",
            "GIT_COMMITTER_NAME": "Tester", "GIT_COMMITTER_EMAIL": "tester@example.com"})
        env.start()
        self.addCleanup(env.stop)
        self.shas, self.folder, _ = fixture.make_page(tmp)
        self.repo = self.shas["repo"]
        fixture.with_options(self.folder)
        self.review = review_file.load(self.folder)
        text = "walkthrough-answers fixture branch v2 %s\npick c1 1\npick branch 1\n" % self.review["pages"]["2"]["build"]
        review_answers.record(self.review, review_answers.parse(text), text)

    def git(self, *args):
        return fixture.run_git(self.repo, *args)

    def test_reword_changes_the_messages_and_keeps_the_trees(self):
        old = self.git("rev-list", "--reverse", "--topo-order", "main..feature").split()
        lines = reword(self.review, self.repo)
        new = self.git("rev-list", "--reverse", "--topo-order", "main..f1-and-extra").split()
        self.assertEqual(len(old), len(new))
        self.assertEqual(lines[-1], "Not pushed.")
        self.assertEqual(lines[0], "c1: %s \u2192 %s" % (self.shas["c1"][:7], new[0][:7]))
        self.assertEqual(self.git("log", "-1", "--format=%B", new[0]),
                         "Change f1 and add extra()\n\nf1 returns 100. extra() returns 0.")
        self.assertTrue(self.git("cat-file", "commit", new[0]).endswith("f1 returns 100. extra() returns 0."))
        for o, n in zip(old, new):
            self.assertEqual(self.git("rev-parse", o + "^{tree}"), self.git("rev-parse", n + "^{tree}"))
        self.assertEqual(self.git("log", "-1", "--format=%s", new[1]), "Add a big test file and a script tag")
        merge = new[3]
        self.assertEqual(self.git("rev-parse", merge + "^2"), self.shas["main"])
        self.assertEqual(self.git("rev-parse", merge + "^1"), new[2])
        self.assertEqual(self.git("log", "-1", "--format=%an <%ae> %ad", "--date=raw", new[0]),
                         self.git("log", "-1", "--format=%an <%ae> %ad", "--date=raw", old[0]))
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual([s["commit"] for s in self.review["sections"]], [new[0], new[1], new[2], new[4]])
        self.assertEqual(self.review["branch"]["head"], new[4])
        self.assertEqual(self.review["items"]["c1"]["applied"], {"version": 3, "commit": new[0]})

    def state(self, state):
        """Make the review a review of PR 7, and a fake gh that gives `state` for each PR."""
        self.review["branch"]["pr"] = 7
        return gh_path(fixture.fake_gh(os.path.dirname(self.repo), {"state": state}))

    def test_reword_stops_for_a_merged_or_closed_pr(self):
        tip = self.git("rev-parse", "feature")
        for state in ("MERGED", "CLOSED"):
            with self.subTest(state), self.state(state):
                before = copy.deepcopy(self.review)
                with self.assertRaisesRegex(ReviewError, r"^PR 7 is %s, so reword does not change its branch\.$" % state.lower()):
                    reword(self.review, self.repo)
                self.assertEqual(self.review, before)
                self.assertEqual(self.git("rev-parse", "feature"), tip)
                self.assertEqual(self.git("branch", "--list", "f1-and-extra"), "")

    def test_reword_changes_the_branch_of_an_open_pr(self):
        with self.state("OPEN"):
            lines = reword(self.review, self.repo)
        self.assertEqual(lines[0], "c1: %s \u2192 %s" % (self.shas["c1"][:7], self.git("rev-parse", "f1-and-extra~4")[:7]))
        self.assertEqual(lines[-2:], ["Renamed the branch feature to f1-and-extra.", "Not pushed."])

    def test_reword_continues_when_gh_does_not_give_the_state(self):
        # Offline, or with gh logged out: reword does its work, and its first line tells it.
        self.review["branch"]["pr"] = 7
        with gh_path(fixture.failing_gh(os.path.dirname(self.repo))):
            lines = reword(self.review, self.repo)
        self.assertEqual(lines[0], "PR 7 could not be read (gh pr view 7 failed: error connecting to api.github.com), "
                                   "so reword did not get its state.")
        self.assertEqual(lines[-2:], ["Renamed the branch feature to f1-and-extra.", "Not pushed."])
        self.assertEqual(self.review["branch"]["name"], "f1-and-extra")

    def test_reword_with_no_pick_does_not_use_gh(self):
        review = review_file.load(self.folder)  # the review before the two picks
        review["branch"]["pr"] = 7
        with gh_path(fixture.fake_gh(os.path.dirname(self.repo), {"state": "MERGED"})):
            self.assertEqual(reword(review, self.repo), ["Nothing to reword."])

    def test_reword_keeps_the_other_messages_byte_for_byte(self):
        old = self.git("cat-file", "commit", self.shas["c2"]).split("\n\n", 1)[1]
        reword(self.review, self.repo)
        new = self.git("rev-list", "--reverse", "--topo-order", "main..f1-and-extra").split()[1]
        self.assertEqual(self.git("cat-file", "commit", new).split("\n\n", 1)[1], old)

    def test_the_reflog_tells_that_reword_moved_the_branch(self):
        # m9: the reflog entry that keeps the old commits of the branch has a message.
        reword(self.review, self.repo)
        entries = self.git("reflog", "show", "--format=%H %gs", "refs/heads/f1-and-extra").split("\n")
        self.assertIn("%s walkthrough reword" % self.review["branch"]["head"], entries)

    def test_reword_renames_the_branch(self):
        lines = reword(self.review, self.repo)
        self.assertIn("Renamed the branch feature to f1-and-extra.", lines)
        self.git("rev-parse", "--verify", "refs/heads/f1-and-extra")
        with self.assertRaises(Exception):
            self.git("rev-parse", "--verify", "refs/heads/feature")
        self.assertEqual(self.review["branch"]["name"], "f1-and-extra")
        self.assertEqual(self.review["items"]["branch"]["applied"], {"version": 3, "name": "f1-and-extra"})
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "HEAD"), "f1-and-extra")

    def unchanged(self, ref, sections, head):
        self.assertEqual(self.git("rev-parse", ref), head)
        self.assertEqual([s["commit"] for s in self.review["sections"]], sections)
        self.assertEqual(self.review["branch"]["head"], self.shas["c4"])

    def test_reword_refuses_a_moved_branch_and_a_dirty_worktree(self):
        before = self.git("rev-parse", "feature")
        sections = [s["commit"] for s in self.review["sections"]]
        with open(os.path.join(self.repo, "app.py"), "a", encoding="utf-8") as f:
            f.write("# changed\n")
        with self.assertRaisesRegex(ReviewError, "has changes. Commit or stash them first."):
            reword(self.review, self.repo)
        self.unchanged("feature", sections, before)
        self.git("checkout", "app.py")
        self.git("commit", "--allow-empty", "-m", "x")
        with self.assertRaisesRegex(ReviewError, "Run update first."):
            reword(self.review, self.repo)
        self.assertNotEqual(self.git("rev-parse", "feature"), before)
        self.assertEqual(self.review["branch"]["name"], "feature")
        self.assertNotIn("applied", self.review["items"]["c1"])
        self.git("rev-parse", "--verify", "refs/heads/feature")

    def test_reword_refuses_a_name_that_is_taken(self):
        self.git("branch", "f1-and-extra", "main")
        with self.assertRaisesRegex(ReviewError, "f1-and-extra"):
            reword(self.review, self.repo)
        self.unchanged("feature", [s["commit"] for s in self.review["sections"]], self.shas["c4"])
        self.assertNotIn("applied", self.review["items"]["c1"])

    def test_reword_refuses_a_name_that_clashes_with_another_branch(self):
        sections = [s["commit"] for s in self.review["sections"]]
        for taken in ("f1-and-extra/x", "f1-and-extra"):
            self.git("branch", taken, "main")
            with self.assertRaisesRegex(ReviewError, "Choose another name"):
                reword(self.review, self.repo)
            self.unchanged("feature", sections, self.shas["c4"])
            self.git("branch", "-D", taken)
        self.review["items"]["branch"]["thread"][-1]["picked"]["text"] = "f1-and-extra/y"
        self.git("branch", "f1-and-extra", "main")
        with self.assertRaisesRegex(ReviewError, "Choose another name"):
            reword(self.review, self.repo)
        self.unchanged("feature", sections, self.shas["c4"])

    def test_a_failed_rename_puts_the_branch_back(self):
        sections = [s["commit"] for s in self.review["sections"]]
        real = review_apply.git

        def fail_on_rename(repo, *args, **kwargs):
            if args[0] == "branch":
                raise GitError("git branch failed")
            return real(repo, *args, **kwargs)
        with mock.patch("review_apply.git", side_effect=fail_on_rename):
            with self.assertRaisesRegex(ReviewError, "Cannot rename the branch feature: git branch failed"):
                reword(self.review, self.repo)
        self.unchanged("feature", sections, self.shas["c4"])
        self.assertEqual(self.review["branch"]["name"], "feature")
        self.assertNotIn("applied", self.review["items"]["c1"])
        self.assertNotIn("applied", self.review["items"]["branch"])

    def test_a_review_without_a_local_branch(self):
        self.review["branch"]["name"] = "gone"
        with self.assertRaisesRegex(ReviewError, "There is no local branch gone. Check it out first."):
            reword(self.review, self.repo)

    def test_commits_before_the_picked_one_keep_their_shas(self):
        for item_id in ("c1", "branch"):
            self.review["items"][item_id]["thread"].pop()
        self.review["items"]["c3"] = {"thread": [{"version": 2, "answer": "pick", "option": 1, "hash": "x",
                                                  "picked": {"text": "Change the logo"}}]}
        old = self.git("rev-list", "--reverse", "--topo-order", "main..feature").split()
        lines = reword(self.review, self.repo)
        new = self.git("rev-list", "--reverse", "--topo-order", "main..feature").split()
        self.assertEqual(new[:2], old[:2])
        self.assertNotEqual(new[2], old[2])
        self.assertEqual(lines[0], "c3: %s → %s" % (old[2][:7], new[2][:7]))
        self.assertEqual(git_bytes(self.repo, "log", "-1", "--format=%B", new[2]), b"Change the logo\n\n")

    def commit_on_top(self, message, env=None):
        tip = self.git("rev-parse", "feature")
        full = {"GIT_AUTHOR_DATE": "@1000 -0530", "GIT_COMMITTER_DATE": "@1000 -0530"}
        full.update(env or {})
        new = git(self.repo, "commit-tree", tip + "^{tree}", "-p", tip, "-F", "-", data=message, env=full).strip()
        self.git("update-ref", "refs/heads/feature", new, tip)
        self.shas["c4"] = new  # the head of the review
        review_file.update(self.review, self.repo)
        return new

    def rewritten(self):
        return self.git("rev-list", "--reverse", "--topo-order", "main..f1-and-extra").split()

    def message_bytes(self, sha):
        return git_bytes(self.repo, "cat-file", "commit", sha).split(b"\n\n", 1)[1]

    def test_messages_after_the_picked_commit_stay_byte_for_byte(self):
        a = self.commit_on_top(b"No final newline")
        b = self.commit_on_top(b"Blank lines at the end\n\n\n")
        reword(self.review, self.repo)
        new = self.rewritten()
        for old, now in zip((a, b), new[-2:]):
            self.assertNotEqual(old, now)
            self.assertEqual(self.message_bytes(now), self.message_bytes(old))
        self.assertEqual(self.message_bytes(new[-2]), b"No final newline")
        self.assertEqual(self.message_bytes(new[-1]), b"Blank lines at the end\n\n\n")
        self.assertEqual(self.message_bytes(new[0]), b"Change f1 and add extra()\n\nf1 returns 100. extra() returns 0.\n")

    def test_the_user_config_does_not_change_the_new_commits(self):
        with open(self.config, "w") as f:
            f.write("[log]\n\tshowSignature = true\n[i18n]\n\tlogOutputEncoding = ISO-8859-1\n")
        env = {"GIT_AUTHOR_NAME": "José Ñ", "GIT_AUTHOR_EMAIL": "jose@example.com"}
        a = self.commit_on_top("Café\n".encode("utf-8"), env)  # the author date is before 1973
        reword(self.review, self.repo)
        now = self.rewritten()[-1]
        old_header = git_bytes(self.repo, "cat-file", "commit", a).split(b"\n\n", 1)[0]
        new_header = git_bytes(self.repo, "cat-file", "commit", now).split(b"\n\n", 1)[0]
        author = [x for x in new_header.split(b"\n") if x.startswith(b"author ")]
        self.assertEqual(author, [x for x in old_header.split(b"\n") if x.startswith(b"author ")])
        self.assertEqual(author, ["author José Ñ <jose@example.com> 1000 -0530".encode("utf-8")])
        self.assertNotIn(b"encoding", new_header)

    def test_a_commit_keeps_its_own_encoding(self):
        env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "i18n.commitEncoding", "GIT_CONFIG_VALUE_0": "ISO-8859-1"}
        a = self.commit_on_top(b"Caf\xe9\n", env)
        reword(self.review, self.repo)
        now = self.rewritten()[-1]
        self.assertIn(b"\nencoding ISO-8859-1\n", git_bytes(self.repo, "cat-file", "commit", now))
        self.assertEqual(self.message_bytes(now), self.message_bytes(a))
        self.assertEqual(self.message_bytes(now), b"Caf\xe9\n")

    def test_a_picked_option_that_was_applied_follows_the_rewrite(self):
        item = self.review["items"]["c1.s1"]
        picked = next(e for e in item["thread"] if "options" in e)["options"][1]
        item["thread"].append({"version": 3, "answer": "pick", "option": 2, "hash": "x", "picked": picked})
        apply_pick(self.review, self.repo, "c1.s1")
        self.git("commit", "-am", "Use a constant in f1")
        review_file.update(self.review, self.repo)
        old_head = self.review["branch"]["head"]
        self.assertEqual(review_page.states(self.review, {"c1.s1": "x"})["c1.s1"][1], "Approved: option 2 (in c5)")
        reword(self.review, self.repo)
        new = self.rewritten()
        applied = item["applied"]
        self.assertEqual(applied["commit"], self.review["sections"][-1]["commit"])
        self.assertEqual(applied["commit"], new[-1])
        self.assertEqual(applied["head"], new[-2])
        self.assertNotEqual(applied["head"], old_head)
        self.assertEqual(review_page.states(self.review, {"c1.s1": "x"})["c1.s1"][1], "Approved: option 2 (in c5)")
        self.assertEqual(review_page.states(self.review, {"c1": "x"})["c1"][1], "Approved: option 1")

    def test_reword_renames_to_a_name_below_and_above_the_old_one(self):
        self.review["items"]["branch"]["thread"][-1]["picked"]["text"] = "feature/v2"
        self.assertIn("Renamed the branch feature to feature/v2.", reword(self.review, self.repo))
        self.git("rev-parse", "--verify", "refs/heads/feature/v2")
        self.review["items"]["branch"]["thread"].append(
            {"version": 4, "answer": "pick", "option": 1, "hash": "x", "picked": {"text": "feature"}})
        self.assertIn("Renamed the branch feature/v2 to feature.", reword(self.review, self.repo))
        self.git("rev-parse", "--verify", "refs/heads/feature")

    def test_a_rename_that_git_half_does_is_undone(self):
        sections = [s["commit"] for s in self.review["sections"]]
        with open(os.path.join(self.repo, ".git", "config.lock"), "w") as f:
            f.write("")
        with self.assertRaisesRegex(ReviewError, "(?s)Cannot rename the branch feature: .*lock config.*The branch is as it was."):
            reword(self.review, self.repo)
        self.unchanged("feature", sections, self.shas["c4"])
        self.assertEqual(self.git("branch", "--list", "f1-and-extra"), "")
        self.assertNotIn("applied", self.review["items"]["branch"])

    def make_signing_key(self, sign):
        key = os.path.join(os.path.dirname(self.config), "key")
        if not os.path.exists(key):
            subprocess.run(["ssh-keygen", "-t", "ed25519", "-N", "", "-f", key, "-q"], check=True)
        with open(self.config, "w") as f:
            f.write("[gpg]\n\tformat = ssh\n[user]\n\tsigningKey = %s\n[commit]\n\tgpgSign = %s\n" % (key, sign))

    def test_reword_signs_the_new_commits_only_when_the_user_signs(self):
        for sign in ("false", "true"):
            self.make_signing_key(sign)
            review = copy.deepcopy(self.review)
            reword(review, self.repo)
            raw = git_bytes(self.repo, "cat-file", "commit", review["branch"]["head"])
            self.assertEqual(b"\ngpgsig " in raw, sign == "true", sign)
            self.git("branch", "-m", "f1-and-extra", "feature")
            self.git("update-ref", "refs/heads/feature", self.shas["c4"])

    def test_nothing_to_reword(self):
        reword(self.review, self.repo)
        self.assertEqual(reword(self.review, self.repo), ["Nothing to reword."])

    def test_the_command_saves_the_review(self):
        import walkthrough
        review_file.save(self.folder, self.review)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(walkthrough.main(["reword", self.folder]), 0)
        self.assertIn("Renamed the branch feature to f1-and-extra.", out.getvalue())
        self.assertEqual(review_file.load(self.folder)["branch"]["name"], "f1-and-extra")


if __name__ == "__main__":
    unittest.main()
