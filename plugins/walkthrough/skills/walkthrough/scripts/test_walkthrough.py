"""Tests of walkthrough.py, the command line. Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import os
import subprocess
import tempfile
import unittest

import fixture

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


if __name__ == "__main__":
    unittest.main()
