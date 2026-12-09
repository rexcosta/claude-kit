"""Tests of shoot.py: its command line, without a browser, and its checks of a page, in a browser.

The tests in a browser use Playwright with Chromium. If the computer does not have them, Python skips these tests.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/flow-tree/skills/flow-tree/scripts
"""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

HERE = os.path.dirname(os.path.abspath(__file__))
SHOOT = os.path.join(HERE, "shoot.py")
TEMPLATE = os.path.join(HERE, "..", "assets", "flow-tree-template.html")
sys.path.insert(0, HERE)
import shoot  # noqa: E402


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


@unittest.skipUnless(sync_playwright, "Playwright is not installed")
class PageCheckTest(unittest.TestCase):
    def open(self, flow):
        """Open the template with this flow in a new browser. The browser closes after the test."""
        with open(TEMPLATE, encoding="utf-8") as f:
            html = f.read()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "page.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(re.sub(r'(id="flow">).*?(</script>)', lambda m: m[1] + json.dumps(flow) + m[2], html, count=1, flags=re.S))
        playwright = sync_playwright().start()
        self.addCleanup(playwright.stop)
        browser = playwright.chromium.launch()
        self.addCleanup(browser.close)
        page = browser.new_page(viewport={"width": 1280, "height": 860})
        page.goto("file://" + path)
        return page

    def test_the_version_check_closes_the_panel_of_a_flow_without_changes(self):
        # A flow can have a version and no list of changes. Then the panel has no What changed, and the check must close it:
        # an open panel stops the next clicks of the script.
        with open(TEMPLATE, encoding="utf-8") as f:
            flow = json.loads(re.search(r'id="flow">(.*?)</script>', f.read(), re.S).group(1))
        del flow["changes"]
        page, problems = self.open(flow), []
        with contextlib.redirect_stdout(io.StringIO()):  # the script prints the version line
            shoot.check_version(page, flow, problems)
        self.assertEqual(problems, [])
        self.assertFalse(page.evaluate("document.querySelector('#about-panel').matches(':popover-open')"), "the panel of the ⓘ button stays open")

    def test_the_line_check_finds_no_problem_and_saves_a_screenshot(self):
        with open(TEMPLATE, encoding="utf-8") as f:
            flow = json.loads(re.search(r'id="flow">(.*?)</script>', f.read(), re.S).group(1))
        page, problems, folder = self.open(flow), [], tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        shoot.check_line_popup(page, "layout", folder.name, problems)
        self.assertEqual(problems, [])
        self.assertTrue(os.path.exists(os.path.join(folder.name, "layout-line-popup.png")))

    def test_an_entry_point_that_opens_a_goal_screen_without_exits_is_no_problem(self):
        # A saved session can open the last screen of a flow. That screen has no exits, so the Journey tab shows
        # "Path complete" as its title, and the ID of the screen is in the line below the title.
        with open(TEMPLATE, encoding="utf-8") as f:
            flow = json.loads(re.search(r'id="flow">(.*?)</script>', f.read(), re.S).group(1))
        flow["screens"]["conf"]["exits"] = []
        flow["entries"].append({"id": "order-link", "kind": "deep link", "label": "Order link", "act": "Open the order link", "to": "conf"})
        page, problems = self.open(flow), []
        shoot.pick_layout(page, "left")  # as main() does: the check reads the text beside the tree
        with contextlib.redirect_stdout(io.StringIO()):  # the script prints the screen of each entry point
            shoot.check_entries(page, flow, problems)
        self.assertEqual(problems, [])

    def test_the_pointer_is_off_the_tree_after_the_script_selects_a_layout(self):
        # The layout buttons are above the tree. A pointer that stays there after the click can be on a connection,
        # and then the screenshot of the layout shows the pop-up of that connection.
        with open(TEMPLATE, encoding="utf-8") as f:
            flow = json.loads(re.search(r'id="flow">(.*?)</script>', f.read(), re.S).group(1))
        page = self.open(flow)
        page.evaluate("addEventListener('mousemove', e => { window.pointerAt = [e.clientX, e.clientY]; }, true)")
        shoot.pick_layout(page, "tree")
        on_tree = page.evaluate("!!(window.pointerAt && document.elementFromPoint(...window.pointerAt)?.closest('.treebox'))")
        self.assertFalse(on_tree, "the pointer is on the box of the tree")


if __name__ == "__main__":
    unittest.main()
