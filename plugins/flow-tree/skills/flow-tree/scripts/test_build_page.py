"""Tests of build_page.py: it keeps the heading and the intro of a page. These tests do not open a browser.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/flow-tree/skills/flow-tree/scripts
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build_page.py")

# A page with the header of code version 3 and before: the intro is immediately after the heading.
OLD = """<meta name="generator" content="flow-tree 2">
<header class="top wrap">
<h1>Old heading</h1>
<p>Old intro.</p>
</header>
<script type="application/json" id="flow">{}</script>
"""
# A page with the one-line header: the intro is in the panel of the ⓘ button.
NEW = """<meta name="generator" content="flow-tree 3">
<header class="top wrap">
<h1>New heading</h1>
<span id="status"></span>
<div id="about-panel" popover><p id="intro">New intro.</p></div>
</header>
<script type="application/json" id="flow">{}</script>
"""


class HeaderTextTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.old, self.new = os.path.join(self.folder, "old.html"), os.path.join(self.folder, "new.html")
        for path, text in ((self.old, OLD), (self.new, NEW), (os.path.join(self.folder, "flow.json"), '{"start": "a", "screens": {}}')):
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)

    def build(self, *args):
        """Run build_page.py flow.json out.html with these arguments, and give the header of out.html."""
        out = os.path.join(self.folder, "out.html")
        result = subprocess.run([sys.executable, "-I", BUILD, os.path.join(self.folder, "flow.json"), out, *args], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(out, encoding="utf-8") as f:
            return re.search(r"<header.*?</header>", f.read(), re.S).group(0)

    def test_upgrade_keeps_the_heading_and_intro_of_an_old_page(self):
        page = self.build("--base", self.old, "--upgrade")
        self.assertIn("<h1>Old heading</h1>", page)
        self.assertIn('<p id="intro">Old intro.</p>', page)

    def test_upgrade_keeps_the_heading_and_intro_of_a_new_page(self):
        page = self.build("--base", self.new, "--upgrade")
        self.assertIn("<h1>New heading</h1>", page)
        self.assertIn('<p id="intro">New intro.</p>', page)

    def test_intro_changes_the_intro_of_an_old_page_and_of_a_new_page(self):
        self.assertIn("<p>Other.</p>", self.build("--base", self.old, "--intro", "Other."))
        self.assertIn('<p id="intro">Other.</p>', self.build("--base", self.new, "--intro", "Other."))

    def test_a_page_of_code_version_3_gets_the_note_to_upgrade(self):
        result = subprocess.run([sys.executable, "-I", BUILD, os.path.join(self.folder, "flow.json"), os.path.join(self.folder, "out.html"),
                                 "--base", self.new], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Add --upgrade", result.stdout)

    def test_a_page_of_code_version_4_gets_the_note_to_upgrade(self):
        base = os.path.join(self.folder, "four.html")
        with open(base, "w", encoding="utf-8") as f:
            f.write(NEW.replace("flow-tree 3", "flow-tree 4"))
        result = subprocess.run([sys.executable, "-I", BUILD, os.path.join(self.folder, "flow.json"), os.path.join(self.folder, "out.html"),
                                 "--base", base], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Add --upgrade", result.stdout)


if __name__ == "__main__":
    unittest.main()
