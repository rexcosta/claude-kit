"""Tests of walkthrough.py, the command line. Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import json
import os
import subprocess
import tempfile
import unittest

import fixture
import review_file

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "walkthrough.py")


def run(cwd, *args):
    return subprocess.run(["python3", "-I", SCRIPT, *args], cwd=cwd, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)


class TestCommandLine(unittest.TestCase):
    def test_a_review_file_with_a_git_option_as_a_hash_writes_no_file(self):
        # A review.json that the scripts did not write: one of its hashes is an option of git that names an output
        # file. Without a check, `status`, `parts`, `show`, and `check` made that file empty. Each command must stop,
        # and the folder must have the same files with the same text.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)
            shas, folder = fixture.make_review(tmp)
            good = review_file.load(folder)
            victim = os.path.join(tmp, "victim.txt")
            with open(victim, "w", encoding="utf-8") as f:
                f.write("the text of the user\n")
            other = os.path.join(tmp, "other.json")
            with open(other, "w", encoding="utf-8") as f:
                json.dump({"c1": []}, f)
            option = "--output=" + victim
            reviews = {"the commit of c1": lambda r: r["sections"][0].update(commit=option),
                       "branch.base": lambda r: r["branch"].update(base=option),
                       "branch.head": lambda r: r["branch"].update(head=option)}
            for n, (name, change) in enumerate(reviews.items(), 1):
                bad = os.path.join(os.path.dirname(folder), "bad-%d" % n)
                os.makedirs(bad)
                review = json.loads(json.dumps(good))
                change(review)
                with open(os.path.join(bad, "review.json"), "w", encoding="utf-8") as f:
                    json.dump(review, f)
                before = sorted(os.listdir(tmp))
                for command in (["status"], ["parts"], ["show", "c1"], ["check"], ["build"], ["update"],
                                ["steps", other], ["reply", other], ["answers", other], ["apply", "c1.s1"], ["reword"],
                                ["try", other, "--", "true"]):
                    with self.subTest(review=name, command=command[0]):
                        done = run(shas["repo"], command[0], bad, *command[1:])
                        self.assertEqual(done.returncode, 1, done.stdout)
                        self.assertRegex(done.stderr, r"^Error: .*review\.json is not a review file of this skill: ")
                        with open(victim, encoding="utf-8") as f:
                            self.assertEqual(f.read(), "the text of the user\n")
                        self.assertEqual(sorted(os.listdir(tmp)), before, "a command made a new file")
                        self.assertEqual(os.listdir(bad), ["review.json"])

    def test_start_and_parts_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = fixture.make_repo(os.path.realpath(tmp))["repo"]
            started = run(repo, "start", "feature", "--name", "fixture")
            self.assertEqual(started.returncode, 0, started.stderr)
            folder = started.stdout.rstrip("\n").split("\n")[-1]
            self.assertTrue(folder.endswith(os.path.join("docs", "superpowers", "reviews", "fixture")))
            parts = run(repo, "parts", folder)
            self.assertEqual(parts.returncode, 0, parts.stderr)
            for k in (1, 2, 3, 4):
                self.assertRegex(parts.stdout, r"(?m)^c%d [0-9a-f]{7} " % k)
            failed = run(repo, "start", "main")
            self.assertEqual(failed.returncode, 1)
            self.assertTrue(failed.stderr.startswith("Error: "), failed.stderr)

    def test_the_commands_show_a_renamed_file_as_one_file(self):
        # A review of one commit that gives five files a new path, from the command line: start, parts, steps, build,
        # and show. Then the same commit in a review file of version 0.1.7 (format 1): two files for each of them.
        with tempfile.TemporaryDirectory() as tmp:
            repo = fixture.make_repo(os.path.realpath(tmp))["repo"]
            base = fixture.add_rename_base(repo)
            fixture.add_renames(repo)
            started = run(repo, "start", "feature", "--base", base, "--name", "renames")
            self.assertEqual(started.returncode, 0, started.stderr)
            folder = started.stdout.rstrip("\n").split("\n")[-1]
            parts = run(repo, "parts", folder)
            self.assertEqual(parts.returncode, 0, parts.stderr)
            self.assertIn("\n  src/new name.py (R from lib/old name.py, 1 part)\n    p1 at line 20: -1 +1 (line 20 after) in: def g7():\n",
                          parts.stdout)
            self.assertIn("\n  moved.txt (R from same.txt, 1 part, no other changes)\n    p1 (no lines)\n", parts.stdout)
            self.assertNotIn("\n  lib/old name.py (", parts.stdout)  # the old path is not a file of the commit
            paths = ["copy.txt", "moved.txt", "pic2.bin", "src/new name.py", "start.sh", "thé.md"]
            steps = os.path.join(folder, "steps-c1.json")
            with open(steps, "w", encoding="utf-8") as f:
                json.dump({"c1": [{"file": path, "parts": ["p1"], "text": "Step."} for path in paths]}, f)
            put = run(repo, "steps", folder, steps)
            self.assertEqual((put.returncode, put.stdout), (0, "c1: 6 steps\nAll the sections have steps.\n"), put.stderr)
            built = run(repo, "build", folder)
            self.assertEqual(built.returncode, 0, built.stderr)
            self.assertRegex(built.stdout.rstrip("\n").split("\n")[-1],
                             r"^Version 1 \(feature at [0-9a-f]{7}\): 1 commit, 6 steps, 8 items \(0 approved, 0 disapproved, 8 open\)\.$")
            shown = run(repo, "show", folder, "c1.s4")
            self.assertIn("  src/new name.py p1 (renamed from lib/old name.py; line 20 after the commit; removes 1 line)\n",
                          shown.stdout)
            review = review_file.load(folder)
            review.update(format=1, name="old")
            review["sections"][0]["steps"] = []
            old = os.path.join(os.path.dirname(folder), "old")
            os.makedirs(old)
            review_file.save(old, review)
            parts = run(repo, "parts", old)
            self.assertEqual(parts.returncode, 0, parts.stderr)
            self.assertIn("\n  lib/old name.py (D, 1 part)\n    p1 at line 1: -87 +0\n", parts.stdout)
            self.assertIn("\n  src/new name.py (A, 1 part)\n    p1 at line 1: -0 +87 (lines 1-87 after)\n", parts.stdout)

    def test_the_commands_show_a_generated_file_of_the_attributes_as_a_summary(self):
        # `.gitattributes` in the base of the review gives app.min.js as a generated file, and package-lock.json as
        # a file that is not generated. Then the same commit in a review file of version 0.1.11 (format 2).
        with tempfile.TemporaryDirectory() as tmp:
            repo = fixture.make_repo(os.path.realpath(tmp))["repo"]
            base, _ = fixture.add_generated(repo)
            started = run(repo, "start", "feature", "--base", base, "--name", "generated")
            self.assertEqual(started.returncode, 0, started.stderr)
            folder = started.stdout.rstrip("\n").split("\n")[-1]
            parts = run(repo, "parts", folder)
            self.assertEqual(parts.returncode, 0, parts.stderr)
            self.assertIn("\n  app.min.js (M, 1 part, generated file, +1 −1 lines)\n    p1 (no lines)\n", parts.stdout)
            self.assertIn("\n  package-lock.json (M, 1 part)\n    p1 at line 1: -1 +1 (line 1 after)\n", parts.stdout)
            review = review_file.load(folder)
            review.update(format=2, name="old")
            old = os.path.join(os.path.dirname(folder), "old")
            os.makedirs(old)
            review_file.save(old, review)
            parts = run(repo, "parts", old)
            self.assertEqual(parts.returncode, 0, parts.stderr)
            self.assertIn("\n  app.min.js (M, 1 part)\n    p1 at line 1: -1 +1 (line 1 after)\n", parts.stdout)
            self.assertIn("\n  package-lock.json (M, 1 part, generated file, +1 −1 lines)\n    p1 (no lines)\n", parts.stdout)

    def test_check_and_update_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            shas, folder = fixture.make_review(os.path.realpath(tmp))
            checked = run(shas["repo"], "check", folder)
            self.assertEqual(checked.returncode, 0, checked.stderr)
            self.assertEqual(checked.stdout.rstrip("\n").split("\n")[-1], "0 errors, 0 warnings")
            fixture.run_git(shas["repo"], "commit", "--quiet", "--allow-empty", "-m", "Add more")
            updated = run(shas["repo"], "update", folder)
            self.assertEqual(updated.returncode, 0, updated.stderr)
            self.assertEqual(updated.stdout, "Added c5: Add more\n")
            review = review_file.load(folder)
            del review["sections"][0]["steps"][1]
            review_file.save(folder, review)
            broken = run(shas["repo"], "check", folder)
            self.assertEqual(broken.returncode, 1)
            self.assertIn("error: c1: p2 of app.py is in no step", broken.stdout)
            self.assertEqual(broken.stdout.rstrip("\n").split("\n")[-1], "1 error, 0 warnings")

    def test_one_warning_and_the_warnings_of_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            shas, folder = fixture.make_review(os.path.realpath(tmp))
            parts = run(shas["repo"], "parts", folder)
            self.assertEqual((parts.returncode, parts.stdout), (0, "All the sections have steps.\n"), parts.stderr)
            review = review_file.load(folder)
            review["sections"][0]["steps"][0]["text"] = "x" * 301
            review_file.save(folder, review)
            warning = "warning: c1.s1: the text has 301 characters (more than 300)"
            checked = run(shas["repo"], "check", folder)
            self.assertEqual((checked.returncode, checked.stdout), (0, warning + "\n0 errors, 1 warning\n"))
            built = run(shas["repo"], "build", folder)
            self.assertEqual(built.returncode, 0, built.stderr)
            lines = built.stdout.rstrip("\n").split("\n")
            self.assertEqual(len(lines), 3, built.stdout)
            self.assertEqual(lines[0], warning)
            self.assertRegex(lines[1], r"^Wrote .*review\.html \(\d+\.\d KB\)$")
            self.assertRegex(lines[2], r"^Version 1 \(feature at [0-9a-f]{7}\): 4 commits, 16 steps, 21 items "
                                       r"\(0 approved, 0 disapproved, 21 open\)\.$")

    def test_build_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            shas, folder = fixture.make_review(os.path.realpath(tmp))
            built = run(shas["repo"], "build", folder)
            self.assertEqual(built.returncode, 0, built.stderr)
            self.assertRegex(built.stdout, r"^Wrote .*review\.html \(\d+\.\d KB\)\nVersion 1 \(feature at [0-9a-f]{7}\): "
                                           r"4 commits, 16 steps, 21 items \(0 approved, 0 disapproved, 21 open\)\.\n$")
            self.assertTrue(os.path.exists(os.path.join(folder, "review.html")))

    def test_steps_reply_and_status_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = fixture.make_repo(os.path.realpath(tmp))["repo"]
            folder = run(repo, "start", "feature", "--name", "fixture").stdout.rstrip("\n")

            def write(name, data):
                path = os.path.join(folder, name)
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f)
                return path

            review = review_file.load(folder)
            fixture.cut(review)
            steps = {s["id"]: [{k: step[k] for k in ("file", "parts", "text")} for step in s["steps"]]
                     for s in review["sections"]}
            bad = run(repo, "steps", folder, write("bad.json", {"c1": steps["c1"][:1]}))
            self.assertEqual((bad.returncode, bad.stdout),
                             (1, "error: c1: p2 of app.py is in no step\n1 error. The steps are not saved.\n"))
            self.assertEqual(review_file.load(folder)["sections"][0]["steps"], [])
            put = run(repo, "steps", folder, write("steps.json", steps))
            self.assertEqual((put.returncode, put.stdout),
                             (0, "c1: 2 steps\nc2: 3 steps\nc3: 10 steps\nc4: 1 step\nAll the sections have steps.\n"), put.stderr)
            self.assertEqual(run(repo, "build", folder).returncode, 0)
            review = review_file.load(folder)
            answers = write("answers-v1.txt", None)
            with open(answers, "w", encoding="utf-8") as f:
                f.write("walkthrough-answers fixture branch v1 %s\nno c1 Name the two changes.\n" % review["pages"]["1"]["build"])
            recorded = run(repo, "answers", folder, answers)
            self.assertEqual(recorded.returncode, 0, recorded.stderr)
            c1 = review["sections"][0]["commit"][:7]
            self.assertEqual(recorded.stdout.rstrip("\n").split("\n")[1:], [
                "no c1: Name the two changes.", "Open: 20 items.", "The items of these marks:",
                "c1: the message of commit 1 of 4 (%s)" % c1, "    Change app.py in two places", "",
                "    f1 returns 100, and a new function extra() returns 0."])
            shown = run(repo, "show", folder, "c1.s1", "branch")
            self.assertEqual((shown.returncode, shown.stdout.split("\n")[:3]),
                             (0, ["c1.s1: step 1 of 2 of c1 (%s Change app.py in two places)" % c1,
                                  "  app.py p1 (line 2 after the commit; removes 1 line)", "  Text: Step c1.s1."]), shown.stderr)
            unknown = run(repo, "show", folder, "c7")
            self.assertEqual((unknown.returncode, unknown.stderr), (1, "Error: c7 is not an item of the review.\n"))
            state = run(repo, "status", folder)
            self.assertEqual(state.returncode, 0, state.stderr)
            lines = state.stdout.rstrip("\n").split("\n")
            self.assertEqual(lines[-2], "The page is older than the review.")  # answers wrote the review after build
            del lines[-2]
            self.assertEqual((lines[0], lines[-3:]), ("Version 2 (feature at %s): 4 commits, 16 steps, 21 items (0 approved, 1 disapproved, 20 open)."
                                                      % review["branch"]["head"][:7],
                                                     ["Disapproved: c1.", "No reply to the note: c1.",
                                                      "Not all the items are approved."]))
            bad = run(repo, "reply", folder, write("bad.json", {"c1": {"options": [{"text": ""}, {"text": "Update app.py"}]}}))
            self.assertEqual((bad.returncode, bad.stdout),
                             (1, "error: c1 option 1: no text\n1 error. The replies are not saved.\n"))
            put = run(repo, "reply", folder, write("replies.json", {"c1": {"reply": "The message has the two changes."}}))
            self.assertEqual((put.returncode, put.stdout), (0, "c1: reply\nAll the notes of version 1 have a reply.\n"), put.stderr)
            self.assertEqual(review_file.load(folder)["items"]["c1"]["thread"][-1],
                             {"version": 2, "reply": "The message has the two changes."})
            option = {"text": "Return 1000.", "steps": [{"file": "app.py", "text": "Make f1 return 1000.",
                                                         "edits": [{"old": "    return 100\n", "new": "    return 1000\n"}]}]}
            tried = run(repo, "try", folder, write("try.json", {"c1.s1": {"options": [option]}}), "--",
                        "python3", "-c", "import app, sys; sys.exit(0 if app.f1() == 1000 else 1)")
            self.assertEqual((tried.returncode, tried.stdout),
                             (0, "The last commit of the branch (%s): exit code 1\n"
                                 "The command fails before the options. Correct the command, or tell the user.\n"
                                 "c1.s1 option 1: exit code 0\n" % review["branch"]["head"][:7]), tried.stderr)
            no_command = run(repo, "try", folder, os.path.join(folder, "try.json"))
            self.assertEqual(no_command.returncode, 1)
            self.assertTrue(no_command.stderr.startswith("Error: Give the command after --"), no_command.stderr)
            slow = run(repo, "try", "--timeout", "1", folder, os.path.join(folder, "try.json"), "--",
                       "python3", "-c", "import time; time.sleep(120)")
            self.assertEqual((slow.returncode, slow.stdout),
                             (1, "The last commit of the branch (%s): no result after 1 second\n"
                                 "The command does not end before the options. Correct the command, or give a larger time limit.\n"
                              % review["branch"]["head"][:7]), slow.stderr)
            for value in ("-1", "1.5", "soon"):
                bad_limit = run(repo, "try", "--timeout", value, folder, os.path.join(folder, "try.json"), "--", "true")
                self.assertEqual(bad_limit.returncode, 2, value)  # the exit code of argparse for an argument that is not correct
                self.assertIn("--timeout", bad_limit.stderr, value)
            self.assertEqual(run(repo, "build", folder).returncode, 0)
            self.assertNotIn("The page is older than the review.", run(repo, "status", folder).stdout)
            missing = run(repo, "reply", folder, os.path.join(folder, "none.json"))
            self.assertEqual(missing.returncode, 1)
            self.assertTrue(missing.stderr.startswith("Error: Cannot read "), missing.stderr)


class TestAnswersAfterAnError(unittest.TestCase):
    def test_answers_keeps_the_marks_when_the_items_cannot_show(self):
        # `answers` records the marks first. Then it shows the items of the marks, from the files of the commits. An
        # error of git there must not lose the marks: the command tells the error in one line, with exit code 0.
        import contextlib
        import io
        from unittest import mock
        import walkthrough
        from review_git import GitError
        with tempfile.TemporaryDirectory() as tmp:
            shas, folder, _ = fixture.make_page(os.path.realpath(tmp))
            review = review_file.load(folder)
            marks = os.path.join(folder, "answers-v1.txt")
            with open(marks, "w", encoding="utf-8") as f:
                f.write("walkthrough-answers fixture branch v1 %s\nno c1 Name the two changes.\n" % review["pages"]["1"]["build"])
            error = GitError("git diff-tree gave an entry that the scripts cannot read, for commit 0123456: x")
            out, err = io.StringIO(), io.StringIO()
            with mock.patch("review_file.section_files", side_effect=error), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = walkthrough.main(["answers", folder, marks])
            self.assertEqual((code, err.getvalue()), (0, ""))
            lines = out.getvalue().rstrip("\n").split("\n")
            self.assertEqual(lines[1:], ["no c1: Name the two changes.", "Open: 20 items.",
                                         "The items of these marks cannot show: %s" % error])
            recorded = review_file.load(folder)
            self.assertEqual((recorded["version"], recorded["rounds"][-1]["version"]), (2, 1))
            self.assertEqual(recorded["items"]["c1"]["thread"][-1]["note"], "Name the two changes.")


class TestNotesOfGit(unittest.TestCase):
    def test_parts_check_and_build_show_the_warning_of_git_about_too_many_files(self):
        # The limit of the scripts is 1000 files, and a commit with so many files is slow. Thus, this test gives the
        # commands a limit of one file, in the same process.
        import contextlib
        import io
        from unittest import mock
        import walkthrough
        from review_git import NOT_COMPARED
        with tempfile.TemporaryDirectory() as tmp:
            repo = fixture.make_repo(os.path.realpath(tmp))["repo"]
            before, _ = fixture.add_half_changed(repo)
            folder = review_file.start(repo, branch="feature", base=before, name="many")

            def command(*args):
                out = io.StringIO()
                with mock.patch("review_git.FIND_RENAMES", ("--find-renames=50%", "-l1")), contextlib.redirect_stdout(out):
                    code = walkthrough.main(list(args))
                return code, out.getvalue()

            code, parts = command("parts", folder)
            self.assertEqual(code, 0)
            self.assertIn("\n  note: %s\n  least.txt (D, 1 part)\n" % NOT_COMPARED, parts)
            steps = os.path.join(folder, "steps-c1.json")
            with open(steps, "w", encoding="utf-8") as f:
                json.dump({"c1": [{"file": path, "parts": ["p1"], "text": "Step."}
                                  for path in ("least.txt", "least2.txt", "most.txt", "most2.txt")]}, f)
            self.assertEqual(command("steps", folder, steps)[0], 0)
            self.assertEqual(command("check", folder), (0, "warning: c1: %s\n0 errors, 1 warning\n" % NOT_COMPARED))
            code, built = command("build", folder)
            self.assertEqual(code, 0)
            self.assertIn("warning: c1: %s\n" % NOT_COMPARED, built)


if __name__ == "__main__":
    unittest.main()
