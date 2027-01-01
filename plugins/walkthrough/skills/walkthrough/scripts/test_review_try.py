"""Tests of review_try.py: a command runs on the files of each option, and the worktree does not change.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import os
import shlex
import sys
import tempfile
import time
import unittest

import fixture
import review_file
import review_try
from review_file import ReviewError
from review_try import try_options

# The command of the tests: f1() of app.py must return 1000. It fails on the branch, where f1() returns 100.
CHECK = [sys.executable, "-c", "import app, sys; print('f1 is', app.f1()); sys.exit(0 if app.f1() == 1000 else 1)"]


class TestTry(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.shas, self.folder, _ = fixture.make_page(os.path.realpath(self._tmp.name))
        self.repo = self.shas["repo"]
        fixture.with_options(self.folder)
        self.review = review_file.load(self.folder)
        self.entry = {key: value for key, value in self.review["items"]["c1.s1"]["thread"][-1].items() if key != "version"}
        self.head = self.review["branch"]["head"][:7]

    def test_the_command_runs_on_the_branch_and_on_each_option(self):
        lines, failed = try_options(self.review, self.repo, {"c1.s1": self.entry}, CHECK)
        self.assertEqual(lines, ["The last commit of the branch (%s): exit code 1" % self.head,
                                 "  f1 is 100",
                                 "The command fails before the options. Correct the command, or tell the user.",
                                 "c1.s1 option 1: exit code 0",   # Return 1000.
                                 "  f1 is 1000",
                                 "c1.s1 option 2: exit code 1",   # Add a constant: f1() returns ONE, which is 100
                                 "  f1 is 100"])
        self.assertTrue(failed)
        self.assertEqual(fixture.run_git(self.repo, "status", "--porcelain"), "")  # the worktree did not change
        self.assertEqual(review_file.load(self.folder), self.review)

    def test_a_command_that_passes_and_the_two_dashes(self):
        lines, failed = try_options(self.review, self.repo, {"c1.s1": self.entry}, ["--", sys.executable, "-c", "print('fine')"])
        self.assertEqual((lines, failed), (["The last commit of the branch (%s): exit code 0" % self.head, "  fine",
                                            "c1.s1 option 1: exit code 0", "  fine",
                                            "c1.s1 option 2: exit code 0", "  fine"], False))

    def test_an_option_with_a_new_file_gets_the_file(self):
        option = {"text": "Add a module.", "steps": [{"file": "pkg/new.py", "text": "Add it.", "new": "VALUE = 7\n"}]}
        command = [sys.executable, "-c", "import os; print(os.path.exists('pkg/new.py'), os.path.exists('app.py'))"]
        lines, failed = try_options(self.review, self.repo, {"c1.s1": {"options": [option]}}, command)
        self.assertEqual((lines[1], lines[3], failed), ("  False True", "  True True", False))
        self.assertFalse(os.path.exists(os.path.join(self.repo, "pkg")))

    def test_an_option_that_does_not_apply_is_an_error(self):
        bad = {"text": "Wrong.", "steps": [{"file": "app.py", "text": "x", "edits": [{"old": "nothing\n", "new": "x\n"}]}]}
        form = {"text": "No steps."}
        lines, failed = try_options(self.review, self.repo, {"c1.s1": {"options": [bad, form]}}, [sys.executable, "-c", "pass"])
        self.assertEqual(lines[1:], ["error: c1.s1 option 1 step 1: edit 1: the old text occurs 0 times in app.py",
                                     "error: c1.s1 option 2: no steps"])
        self.assertTrue(failed)

    def test_only_the_options_of_steps_run(self):
        new = {"c1": {"options": [{"text": "A message"}, {"text": "A second message"}]}, "c2.s1": {"reply": "Yes."}}
        lines, failed = try_options(self.review, self.repo, new, [sys.executable, "-c", "pass"])
        self.assertEqual((lines[1:], failed), (["The file has no options with steps."], False))

    def test_the_output_of_a_command_that_fails_shows_its_last_lines(self):
        command = [sys.executable, "-c", "import sys; [print('line', n) for n in range(40)]; sys.exit(2)"]
        lines, _ = try_options(self.review, self.repo, {"c1.s1": {"options": self.entry["options"][:1]}}, command)
        self.assertEqual(lines[0], "The last commit of the branch (%s): exit code 2" % self.head)
        self.assertEqual((lines[1], lines[15], len(lines)), ("  line 25", "  line 39", 33))

    def test_the_output_of_a_command_with_exit_code_0_shows_three_lines(self):
        command = [sys.executable, "-c", "print('first'); print(); print('Ran 13 tests'); print(); print('OK')"]
        lines, failed = try_options(self.review, self.repo, {"c1.s1": {"options": self.entry["options"][:1]}}, command)
        self.assertEqual((lines[:4], failed), (["The last commit of the branch (%s): exit code 0" % self.head,
                                               "  first", "  Ran 13 tests", "  OK"], False))

    def test_a_command_that_does_not_end_gets_no_result(self):
        # The command for the last commit of the branch does not end. Then the command does not end for the options,
        # and `try` does not do it for them.
        command = [sys.executable, "-c", "import time; print('started', flush=True); time.sleep(120)"]
        start = time.monotonic()
        lines, failed = try_options(self.review, self.repo, {"c1.s1": self.entry}, command, limit=1)
        self.assertLess(time.monotonic() - start, 60)
        self.assertEqual(lines, ["The last commit of the branch (%s): no result after 1 second" % self.head,
                                 "  started",
                                 "The command does not end before the options. Correct the command, or give a larger time limit."])
        self.assertTrue(failed)
        self.assertEqual(fixture.run_git(self.repo, "status", "--porcelain"), "")

    def test_an_option_that_does_not_end_gets_no_result(self):
        # The command waits only in the copy that has the new file of the first option.
        slow = {"text": "Add a file.", "steps": [{"file": "slow.txt", "text": "Add it.", "new": "x\n"}]}
        command = [sys.executable, "-c",
                   "import os, time; print('here', flush=True); time.sleep(120 if os.path.exists('slow.txt') else 0)"]
        new = {"c1.s1": {"options": [slow, self.entry["options"][0]]}}
        lines, failed = try_options(self.review, self.repo, new, command, limit=8)
        self.assertEqual(lines, ["The last commit of the branch (%s): exit code 0" % self.head, "  here",
                                 "c1.s1 option 1: no result after 8 seconds", "  here",
                                 "c1.s1 option 2: exit code 0", "  here"])
        self.assertTrue(failed)

    def test_the_time_limit_stops_each_program_that_the_command_started(self):
        # A test program can start other programs. This command starts one that writes a file after 4 seconds.
        mark = os.path.join(os.path.dirname(self.repo), "mark.txt")
        command = ["sh", "-c", "(sleep 4; echo late > %s) & echo started; sleep 120" % shlex.quote(mark)]
        lines, _ = try_options(self.review, self.repo, {"c1.s1": self.entry}, command, limit=1)
        self.assertEqual(lines[:2], ["The last commit of the branch (%s): no result after 1 second" % self.head, "  started"])
        time.sleep(6)
        self.assertFalse(os.path.exists(mark), "a program that the command started continued after the time limit")

    def test_the_copy_of_the_files_is_removed_after_the_time_limit(self):
        command = [sys.executable, "-c", "import os, time; print(os.getcwd(), flush=True); time.sleep(120)"]
        lines, _ = try_options(self.review, self.repo, {"c1.s1": self.entry}, command, limit=1)
        copy = lines[1].strip()
        self.assertEqual(os.path.basename(copy), "tree", lines)
        self.assertFalse(os.path.exists(os.path.dirname(copy)))

    def test_the_time_limit_is_600_seconds_and_0_is_no_limit(self):
        self.assertEqual(review_try.LIMIT, 600)
        quick = [sys.executable, "-c", "print('fine')"]
        for limit in (0, None):
            lines, failed = try_options(self.review, self.repo, {"c1.s1": {"options": self.entry["options"][:1]}}, quick, limit=limit)
            self.assertEqual((lines, failed), (["The last commit of the branch (%s): exit code 0" % self.head, "  fine",
                                                "c1.s1 option 1: exit code 0", "  fine"], False))

    def test_errors(self):
        with self.assertRaisesRegex(ReviewError, "Give the command after --"):
            try_options(self.review, self.repo, {"c1.s1": self.entry}, [])
        with self.assertRaisesRegex(ReviewError, "Give the command after --"):
            try_options(self.review, self.repo, {"c1.s1": self.entry}, ["--"])
        with self.assertRaisesRegex(ReviewError, "The file must be an object"):
            try_options(self.review, self.repo, [], ["true"])
        with self.assertRaisesRegex(ReviewError, "Cannot run no-such-command-here"):
            try_options(self.review, self.repo, {"c1.s1": self.entry}, ["no-such-command-here"])


if __name__ == "__main__":
    unittest.main()
