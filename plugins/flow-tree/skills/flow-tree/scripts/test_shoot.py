"""Tests of the command line of shoot.py. These tests do not open a browser.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/flow-tree/skills/flow-tree/scripts
"""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SHOOT = os.path.join(HERE, "shoot.py")


def run(*args):
    return subprocess.run([sys.executable, "-I", SHOOT, *args], capture_output=True, text=True)


class CommandLineTest(unittest.TestCase):
    def test_help_shows_the_usage_without_playwright(self):
        result = run("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("usage:", result.stdout)

    def test_no_argument_shows_a_usage_error(self):
        result = run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("usage:", result.stderr.lower())


if __name__ == "__main__":
    unittest.main()
