"""Tests of walkthrough.py, the command line. Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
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
            self.assertIn("1 errors, ", broken.stdout.rstrip("\n").split("\n")[-1])

    def test_build_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            shas, folder = fixture.make_review(os.path.realpath(tmp))
            built = run(shas["repo"], "build", folder)
            self.assertEqual(built.returncode, 0, built.stderr)
            self.assertRegex(built.stdout, r"^Wrote .*review\.html \(\d+\.\d KB\)\n$")
            self.assertTrue(os.path.exists(os.path.join(folder, "review.html")))


if __name__ == "__main__":
    unittest.main()
