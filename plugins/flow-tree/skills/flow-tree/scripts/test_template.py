"""Tests of the page template. These tests do not open a browser.

The tests of the test steps and of the horizontal tree do the JavaScript of the page with Node.js, or with
osascript on a Mac.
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
SIGNUP = os.path.join(HERE, "..", "assets", "examples", "signup-flow.json")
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


def function(name):
    """The code of this function of the template."""
    return re.search(rf"^function {name}\(.*?^\}}$", read(TEMPLATE), re.M | re.S).group(0)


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


def tree_of(path):
    """The screens and the edges of a flow, as the checker uses them."""
    flow = check_flow.load(path)
    return flow["screens"], [(e[0], e[1], e[3] if len(e) > 3 else None) for e in flow["edges"]]


def small_tree(screens, *edges):
    """Screens as {key: (col, row, label)}, and edges as (from, to) or (from, to, side)."""
    return ({k: {"col": col, "row": row, "short": label} for k, (col, row, label) in screens.items()},
            [(a, b, side[0] if side else None) for a, b, *side in edges])


LONG_PATH = small_tree({f"s{i}": (0, i, "Twelve chars") for i in range(10)}, *((f"s{i}", f"s{i + 1}") for i in range(9)))
TREES = {
    "the purchase example": tree_of(TEMPLATE),
    "the signup example": tree_of(SIGNUP),
    "one screen": small_tree({"a": (0, 0, "Home")}),
    "one column, with a line back and a line over a screen": small_tree(
        {"a": (0, 0, "Product page"), "b": (0, 1, "Cart"), "c": (0, 2, "Done")},
        ("a", "b"), ("b", "c"), ("b", "a"), ("a", "c")),
    "three columns, with lines on the two sides of the middle column": small_tree(
        {"a": (0, 0, "Start"), "b": (0, 1, "Form"), "c": (0, 2, "Done"), "d": (1, 0.5, "Choose a plan"), "e": (2, 1, "Help"),
         "f": (1, 1.5, "Check")},
        ("a", "b"), ("b", "c"), ("a", "d"), ("d", "b"), ("b", "d"), ("d", "e"), ("e", "d"), ("f", "d"), ("e", "c", "right"),
        ("e", "a", "left")),
    "a middle column at the edge": small_tree(
        {"a": (0, 0, "Start"), "c": (2, 0, "Help"), "mid": (1, 1, "Choose a plan")}, ("a", "mid"), ("c", "mid")),
    "a path of 10 screens": LONG_PATH,
}


def flat_of_the_page(screens, edges, width):
    """The horizontal tree that the code of the page makes, in the form that the checker uses."""
    code = f"{const('R')}\n{function('flat')}"
    args = json.dumps([screens, [[a, b, "m", side] for a, b, side in edges], width])
    g = json.loads(run_js(f"{code}\nreturn JSON.stringify(flat(...{args}));"))
    return g["W"], g["H"], g["pos"], g["spot"], g["lines"]


def rounded(value):
    """The value with 3 decimals in all its numbers, and with lists for all its sequences."""
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [rounded(v) for v in value]
    return round(float(value), 3) if isinstance(value, (int, float)) and not isinstance(value, bool) else value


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


class HorizontalTreeTest(unittest.TestCase):
    def test_the_primary_path_goes_from_the_left_to_the_right(self):
        _, _, pos, _, _ = check_flow.flat(*TREES["the purchase example"], 1122)
        path = ["pdp", "cart", "ship", "pay", "conf"]
        self.assertEqual(len({pos[k][1] for k in path}), 1, "the primary path is one horizontal line")
        self.assertEqual(sorted(path, key=lambda k: pos[k][0]), path)
        self.assertTrue(pos["cart"][0] < pos["auth"][0] < pos["ship"][0], "a detour is between its two screens")
        self.assertGreater(pos["auth"][1], pos["cart"][1], "a detour is below the primary path")

    def test_the_tree_fills_its_room_and_has_less_than_half_of_the_height(self):
        for room in (646, 1122):
            with self.subTest(room):
                width, height, _, _, _ = check_flow.flat(*TREES["the purchase example"], room)
                self.assertEqual(width, room)
                self.assertLess(height, 532 / 2)  # 532 px: the height of the vertical tree of this example

    def test_a_long_path_gets_the_width_that_its_labels_need(self):
        screens, edges = LONG_PATH
        width, _, pos, _, _ = check_flow.flat(screens, edges, 646)
        xs = [pos[k][0] for k in screens]
        self.assertGreater(width, 646)
        self.assertGreaterEqual(min(b - a for a, b in zip(xs, xs[1:])), 12 * check_flow.CHAR)
        self.assertGreaterEqual(xs[0], 6 * check_flow.CHAR)
        self.assertLessEqual(xs[-1], width - 6 * check_flow.CHAR)

    def test_a_label_of_the_middle_column_is_on_a_side_without_lines(self):
        # The screen "mid" has lines to the column above it and to the column below it.
        ends = {"a": (0, 0, "Start"), "b": (0, 1, "Form"), "c": (2, 0, "Help"), "d": (2, 1, "Done")}
        to_the_two_columns = small_tree({**ends, "mid": (1, 0.5, "Choose a plan")}, ("a", "mid"), ("mid", "b"), ("c", "mid"), ("mid", "d"))
        also_to_the_right = small_tree({**ends, "mid": (1, 0.5, "Choose a plan"), "next": (1, 2, "Next")},
                                       ("a", "mid"), ("mid", "b"), ("c", "mid"), ("mid", "d"), ("mid", "next"))
        only_up = small_tree({**ends, "mid": (1, 0.5, "Choose a plan")}, ("a", "mid"), ("mid", "b"))
        for tree, side in ((to_the_two_columns, "right"), (also_to_the_right, "left"), (only_up, "below")):
            with self.subTest(side):
                self.assertEqual(check_flow.flat(*tree, 646)[3]["mid"], side)

    def test_a_label_of_the_middle_column_stays_in_the_tree(self):
        # "mid" is at the right edge, and its lines come from the left: there is no line on its right side, and no room.
        self.assertEqual(check_flow.flat(*TREES["a middle column at the edge"], 300)[3]["mid"], "left")

    def test_the_template_and_the_checker_make_the_same_tree(self):
        for name, (screens, edges) in TREES.items():
            for room in (0, 300, 646, 1122):
                with self.subTest(name, room=room):
                    self.assertEqual(rounded(flat_of_the_page(screens, edges, room)),
                                     rounded(check_flow.flat(screens, edges, room)))


if __name__ == "__main__":
    unittest.main()
