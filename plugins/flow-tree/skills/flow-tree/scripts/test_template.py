"""Tests of the page template. These tests do not open a browser.

The tests of the test steps do the JavaScript of the page with Node.js, or with osascript on a Mac.
If the computer has no Node.js and no osascript, Python skips them.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/flow-tree/skills/flow-tree/scripts
"""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "flow-tree-template.html")
DATA_FORMAT = os.path.join(HERE, "..", "references", "data-format.md")
sys.path.insert(0, HERE)
import check_flow  # noqa: E402

# A tag that loads a file from a server (a link <a> does not load a file), a CSS @import,
# or a CSS url() to a server.
LOAD = re.compile(r"<(?!a\b)[a-z]+\b[^>\n]*\b(?:href|src)\s*=\s*[\"']?(?:https?:)?//[^\s\"'>]*"
                  r"|@import\b[^;\n]*"
                  r"|url\(\s*[\"']?(?:https?:)?//[^)\n]*", re.I)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def const(name):
    """The line of the template that sets this constant."""
    return re.search(rf"^const {name} = .*;$", read(TEMPLATE), re.M).group(0)


def platforms():
    """The platform table of the template: {key: {field: value}}."""
    table = re.search(r"^const PLAT = \{\n(.*?)\n\};", read(TEMPLATE), re.M | re.S).group(1)
    return {key: dict(re.findall(r"(\w+): '([^']*)'", row))
            for key, row in re.findall(r"^  (\w+): \{(.*)\},?$", table, re.M)}


def run_js(code):
    """The text that the code returns, from Node.js or osascript."""
    body = f"(() => {{ {code} }})()"
    if shutil.which("node"):
        command = ["node", "-e", f"process.stdout.write({body})"]
    elif shutil.which("osascript"):
        command = ["osascript", "-l", "JavaScript", "-e", body]
    else:
        raise unittest.SkipTest("no Node.js and no osascript")
    result = subprocess.run(command, capture_output=True, encoding="utf-8")
    if result.returncode:
        raise AssertionError(result.stderr)
    return result.stdout


def steps_of(*acts):
    """The words of the test cases for each act, from the code of the page."""
    code = "\n".join(const(name) for name in ("low", "VERBS", "third", "who"))
    return json.loads(run_js(f"{code}\nreturn JSON.stringify({json.dumps(acts)}.map(who));"))


class TemplateTest(unittest.TestCase):
    def test_the_template_loads_nothing_from_the_network(self):
        self.assertEqual(LOAD.findall(read(TEMPLATE)), [])


class PlatformTest(unittest.TestCase):
    def test_the_template_has_the_macos_entry(self):
        self.assertEqual(platforms().get("mac"), {"name": "macOS", "id": "accessibilityIdentifier",
                                                  "label": "accessibilityLabel", "reader": "VoiceOver"})

    def test_the_template_and_the_checker_have_the_same_platforms(self):
        self.assertEqual(set(platforms()), check_flow.PLATFORMS)


class VerbTest(unittest.TestCase):
    def test_the_template_and_the_checker_have_the_same_verbs(self):
        self.assertEqual(re.findall(r"'([^']+)'", const("VERBS")), check_flow.VERBS)

    def test_the_verbs_of_the_documentation_are_in_the_checker(self):
        block = re.search(r"### Verbs for `act`.*?```text\n(.*?)```", read(DATA_FORMAT), re.S).group(1)
        verbs = re.split(r",\s+", block.strip())
        self.assertEqual(set(verbs) - set(check_flow.VERBS), set())
        self.assertLessEqual({"Tap", "Click", "Double-click", "Right-click", "Press"}, set(verbs))

    def test_the_click_verbs_become_steps_of_the_user(self):
        self.assertEqual(steps_of("Click “Refresh”", "Double-click a repository", "Right-click a repository", "Press ⌘R"),
                         ["the user clicks “Refresh”", "the user double-clicks a repository",
                          "the user right-clicks a repository", "the user presses ⌘R"])

    def test_the_other_steps_do_not_change(self):
        self.assertEqual(steps_of("Tap “Pay”", "Double-tap the photo", "Type the code", "Back", "Bank approves"),
                         ["the user taps “Pay”", "the user double-taps the photo", "the user types the code",
                          "the user goes back", "the bank approves"])


if __name__ == "__main__":
    unittest.main()
