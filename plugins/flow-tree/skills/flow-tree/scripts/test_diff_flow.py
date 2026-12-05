"""Tests of the event lists in diff_flow.py.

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
DIFF = os.path.join(HERE, "diff_flow.py")


def flow(outcome=None, enter=None, entries=None):
    """A small flow: one screen with one exit and one outcome, and optionally an enter and ways in."""
    screen = {"id": "A-01", "name": "A", "exits": [{"act": "Tap “Go”", "out": [dict(id="a-go", **(outcome or {}))]}]}
    if enter is not None:
        screen["enter"] = enter
    data = {"version": "1.0", "start": "a", "screens": {"a": screen}}
    if entries is not None:
        data["entries"] = entries
    return data


def diff(old, new):
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for name, data in (("old.json", old), ("new.json", new)):
            path = os.path.join(tmp, name)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
            paths.append(path)
        return subprocess.run([sys.executable, "-I", DIFF, *paths], capture_output=True, text=True)


class EventListTest(unittest.TestCase):
    def test_a_removed_event_of_a_list_is_breaking(self):
        result = diff(flow({"ev": ["a_done {x}", {"ev": "b_sent {y}", "evBy": "server"}]}),
                      flow({"ev": "a_done {x}"}))
        self.assertIn("BREAKING", result.stdout, result.stdout + result.stderr)
        self.assertIn("event b_sent no longer fires", result.stdout)

    def test_a_text_and_a_list_of_the_same_event_are_not_breaking(self):
        result = diff(flow({"ev": "a_done {x}"}), flow({"ev": ["a_done {x}"]}))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("BREAKING", result.stdout)

    def test_an_object_item_has_the_sender_of_its_outcome(self):
        result = diff(flow({"evBy": "server", "ev": [{"ev": "b_sent {y}"}]}),
                      flow({"ev": [{"ev": "b_sent {y}", "evBy": "server"}]}))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("Event b_sent: sent by", result.stdout)

    def test_moving_the_sender_into_a_list_item_gives_no_evby_line(self):
        result = diff(flow({"ev": "order_completed {id}", "evBy": "server"}),
                      flow({"ev": [{"ev": "order_completed {id}", "evBy": "server"}, "receipt_shown {id}"]}))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("evBy is now", result.stdout)

    def test_a_one_item_list_of_an_outcome_is_no_change(self):
        result = diff(flow({"ev": "a_done {x}"}), flow({"ev": ["a_done {x}"]}))
        self.assertIn("No differences in the flow data.", result.stdout, result.stdout + result.stderr)

    def test_a_one_item_list_on_enter_is_no_change(self):
        result = diff(flow(enter={"ev": "a_viewed"}), flow(enter={"ev": ["a_viewed"]}))
        self.assertIn("No differences in the flow data.", result.stdout, result.stdout + result.stderr)

    def test_a_one_item_list_of_a_way_in_is_no_change(self):
        result = diff(flow(entries=[{"id": "w", "to": "a", "ev": "w_opened {path}"}]),
                      flow(entries=[{"id": "w", "to": "a", "ev": ["w_opened {path}"]}]))
        self.assertIn("No differences in the flow data.", result.stdout, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
