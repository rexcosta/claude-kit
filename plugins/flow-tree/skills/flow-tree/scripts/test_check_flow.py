"""Tests of the command line of check_flow.py.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/flow-tree/skills/flow-tree/scripts
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CHECK = os.path.join(HERE, "check_flow.py")
EXAMPLE = os.path.join(HERE, "..", "assets", "examples", "signup-flow.json")


def run(*args):
    return subprocess.run([sys.executable, "-I", CHECK, *args], capture_output=True, text=True)


class CommandLineTest(unittest.TestCase):
    def test_help_shows_the_usage_and_exits_with_0(self):
        result = run("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("usage:", result.stdout)
        self.assertIn("Check the flow data", result.stdout)

    def test_short_help_flag_shows_the_usage(self):
        result = run("-h")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("usage:", result.stdout)

    def test_no_argument_shows_a_usage_error(self):
        result = run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("usage:", result.stderr.lower())

    def test_a_clean_flow_passes(self):
        result = run(EXAMPLE)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(result.stdout.rstrip().endswith("0 errors, 0 warnings"), result.stdout)

    def test_an_outcome_to_an_unknown_screen_is_an_error(self):
        with open(EXAMPLE, encoding="utf-8") as f:
            flow = json.load(f)
        outcome = next(o for s in flow["screens"].values() for x in s.get("exits") or []
                       for o in x.get("out") or [] if o.get("to"))
        outcome["to"] = "no_such_screen"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "broken.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(flow, f)
            result = run(path)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("unknown screen 'no_such_screen'", result.stdout)


def load_example():
    with open(EXAMPLE, encoding="utf-8") as f:
        return json.load(f)


def outcomes(flow):
    return [o for s in flow["screens"].values() for x in s.get("exits") or [] for o in x.get("out") or []]


def check(flow, engine=None):
    """Run check_flow.py on the flow: as a JSON file, or as a page with this code version."""
    with tempfile.TemporaryDirectory() as tmp:
        if engine is None:
            path, text = os.path.join(tmp, "flow.json"), json.dumps(flow)
        else:
            path = os.path.join(tmp, "page.html")
            text = (f'<meta name="generator" content="flow-tree {engine}">\n'
                    f'<script type="application/json" id="flow">{json.dumps(flow)}</script>\n')
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return run(path)


def with_a_list():
    """The example, with an event of the app and an event of the server on its first outcome with an event."""
    flow = load_example()
    outcome = next(o for o in outcomes(flow) if o.get("ev"))
    outcome["ev"] = [outcome["ev"], {"ev": "test_mail_sent {id}", "evBy": "server"}]
    return flow


class EventListTest(unittest.TestCase):
    def test_a_list_of_events_passes(self):
        result = check(with_a_list())
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue(result.stdout.rstrip().endswith("0 errors, 0 warnings"), result.stdout)

    def test_an_item_without_ev_is_an_error(self):
        flow = load_example()
        next(o for o in outcomes(flow) if o.get("ev"))["ev"] = ["test_done", {"evBy": "server"}]
        result = check(flow)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("item 2 of 'ev'", result.stdout)

    def test_an_item_with_a_wrong_sender_is_an_error(self):
        flow = load_example()
        next(o for o in outcomes(flow) if o.get("ev"))["ev"] = [{"ev": "test_done", "evBy": "bank"}]
        result = check(flow)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("evBy must be", result.stdout)

    def test_the_property_check_reads_the_items_of_a_list(self):
        flow = load_example()
        first, second = outcomes(flow)[:2]
        first["ev"], second["ev"] = "same_event {a}", ["same_event {b}"]
        result = check(flow)
        self.assertIn("is written with different properties", result.stdout)

    def test_a_server_text_in_a_list_has_a_warning(self):
        flow = load_example()
        next(o for o in outcomes(flow) if o.get("ev"))["ev"] = ["mail sent by the server"]
        result = check(flow)
        self.assertIn("mark a server event", result.stdout)

    def test_an_empty_list_on_enter_has_a_warning(self):
        flow = load_example()
        next(iter(flow["screens"].values())).setdefault("enter", {})["ev"] = []
        result = check(flow)
        self.assertIn("no event on enter", result.stdout)

    def test_a_list_of_events_in_a_page_passes(self):
        result = check(with_a_list(), engine=1)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


def mac_flow(act="Click “Refresh”", el="repos_refresh_button", platforms=("mac",)):
    """A small flow with two screens. The exit of the first screen has this act and this element."""
    exit_ = {"act": act, "out": [{"id": "repos-open", "to": "repo", "ev": "repo_opened"}]}
    if el:
        exit_["el"] = el
    return {
        "version": "1.0", "status": "Draft", "updated": "2026-12-07",
        "changes": [{"version": "1.0", "date": "2026-12-07", "items": ["First version."]}],
        "start": "repos", "platforms": list(platforms),
        "screens": {
            "repos": {
                "id": "REP-01", "name": "Repositories", "short": "Repos", "icon": "list", "kind": "main",
                "col": 0, "row": 0, "aid": "repos_screen",
                "enter": {"ev": "repos_viewed", "focus": "repos_refresh_button"},
                "elements": [{"aid": "repos_refresh_button", "name": "Refresh button", "label": "Refresh",
                              "role": "button", "ids": {"mac": "reposRefresh"}}],
                "a11y": [{"text": "Refresh is also in the View menu (⌘R).", "on": ["mac"]}],
                "exits": [exit_]},
            "repo": {
                "id": "REP-02", "name": "Repository", "short": "Repo", "icon": "box", "kind": "goal",
                "col": 0, "row": 1, "aid": "repo_screen", "enter": {"ev": "repo_viewed"},
                "elements": [{"aid": "repo_title_text", "name": "Title", "label": "{repo}", "role": "heading"}]}},
        "edges": [["repos", "repo", "m"]],
        "presets": [{"label": "Open", "full": "User opens a repository", "steps": ["repos-open"]}]}


class MacTest(unittest.TestCase):
    def assert_clean(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(result.stdout.rstrip().endswith("0 errors, 0 warnings"), result.stdout)

    def test_a_flow_only_for_mac_passes(self):
        self.assert_clean(check(mac_flow()))

    def test_a_flow_for_mac_and_the_other_platforms_passes(self):
        self.assert_clean(check(mac_flow(platforms=("ios", "android", "mac", "web"))))

    def test_an_unknown_platform_is_an_error(self):
        for name in ("macos", "windows"):
            with self.subTest(name):
                result = check(mac_flow(platforms=("mac", name)))
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(f"platforms ['{name}'] must be ios, android, mac or web", result.stdout)

    def test_mac_notes_and_ids_in_a_flow_without_mac_have_a_warning(self):
        result = check(mac_flow(platforms=("ios",)))
        self.assertIn("a note is for 'mac', which isn't in platforms", result.stdout)
        self.assertIn("has an ID for 'mac', which isn't in platforms", result.stdout)

    def test_the_click_verbs_pass_on_an_element(self):
        for verb in ("Click", "Double-click", "Right-click"):
            with self.subTest(verb):
                self.assert_clean(check(mac_flow(act=f"{verb} “Refresh”")))

    def test_a_tap_or_a_click_without_an_element_has_a_warning(self):
        for verb in ("Tap", "Click", "Double-click", "Right-click"):
            with self.subTest(verb):
                result = check(mac_flow(act=f"{verb} “Refresh”", el=None))
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertIn(f"exit '{verb} “Refresh”' has no 'el'", result.stdout)

    def test_a_keyboard_shortcut_without_an_element_passes(self):
        self.assert_clean(check(mac_flow(act="Press ⌘R", el=None)))


class HorizontalTreeTest(unittest.TestCase):
    def test_a_line_through_a_node_of_the_horizontal_tree_has_a_warning(self):
        flow = load_example()
        flow["screens"]["signin"]["row"] = 3  # then the line from welcome to signin goes through verify
        result = check(flow)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("in the horizontal tree the line welcome->signin runs through the node 'verify'", result.stdout)

    def test_a_line_through_a_node_of_tree_only_in_a_narrow_window_has_a_warning(self):
        # Tree only makes the tree larger. Thus, in a window of 720 px, the tree has less room there than in Top and Bottom.
        flow = load_example()
        flow["screens"]["verify"].update(col=2, row=2.5)
        self.assertIn("in the horizontal tree the line verify->profile runs through the node 'notif'", check(flow).stdout)

    def test_a_line_across_a_label_of_the_horizontal_tree_is_only_information(self):
        # A phone shows the vertical tree, and the author cannot always correct the two trees together.
        flow = load_example()
        flow["screens"]["notif"]["short"] = "Turn on the push messages"  # then the line up to home goes through this label
        lines = check(flow).stdout.splitlines()
        about = [line for line in lines if "in the horizontal tree the line signin->home crosses the label of 'notif'" in line]
        self.assertEqual([line.split()[0] for line in about], ["info"], "one info line, and no warning")


if __name__ == "__main__":
    unittest.main()
