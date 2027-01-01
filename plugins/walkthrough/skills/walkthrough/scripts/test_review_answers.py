"""Tests of review_answers.py: the answers text of the page, read into the review file.

The round trip with the page uses Playwright with Chromium. If the computer does not have them, Python skips it.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import copy
import os
import subprocess
import sys
import tempfile
import unittest

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

import fixture
import review_file
import review_page
from review_answers import AnswersError, Entry, check_value, decode_note, encode_note, parse, record

HERE = os.path.dirname(os.path.abspath(__file__))
WALKTHROUGH = os.path.join(HERE, "walkthrough.py")
EXAMPLE = """walkthrough-answers 2026-12-09-flow-tree-header-plan before v2
ok branch t1.s1 t1.s2 t1.c1
no t1.s3 Two regexes feel fragile. What else could we do?
pick t2.s4 2
"""


class ParseTest(unittest.TestCase):
    def test_parse_the_example_of_the_design(self):
        answers = parse(EXAMPLE)
        self.assertEqual((answers.name, answers.kind, answers.version, answers.build),
                         ("2026-12-09-flow-tree-header-plan", "before", 2, None))
        self.assertEqual(answers.entries, [
            Entry("branch", "ok"), Entry("t1.s1", "ok"), Entry("t1.s2", "ok"), Entry("t1.c1", "ok"),
            Entry("t1.s3", "no", note="Two regexes feel fragile. What else could we do?"),
            Entry("t2.s4", "pick", option=2)])

    def test_parse_the_build(self):
        answers = parse("walkthrough-answers x branch v3 0a1b2c3d\nok a\n")
        self.assertEqual((answers.name, answers.version, answers.build, answers.entries), ("x", 3, "0a1b2c3d", [Entry("a", "ok")]))
        self.assertIsNone(answers.check)

    def test_parse_the_check_value(self):
        # The sixth word of the first line is the check value that the page gave. `computed` is the check value of
        # the lines after the first line, as this script reads them.
        answers = parse("walkthrough-answers x branch v3 0a1b2c3d 89abcdef\nok a\n\n  no b Why? \r\n")
        self.assertEqual((answers.build, answers.check), ("0a1b2c3d", "89abcdef"))
        self.assertEqual(answers.computed, check_value(["ok a", "no b Why?"]))
        self.assertEqual(parse("walkthrough-answers x branch v3 0a1b2c3d\n").computed, check_value([]))

    def test_check_value(self):
        # FNV-1a with 32 bits, on the UTF-8 bytes of the lines with one line feed between two lines. The first three
        # values are the test values of that function for no bytes, for "a", and for "foobar".
        self.assertEqual([check_value(lines) for lines in ([], ["a"], ["foobar"])], ["811c9dc5", "e40c292c", "bf9cf968"])
        self.assertEqual(check_value(["no c1 é"]), check_value(["no c1 \u00e9"]))
        self.assertNotEqual(check_value(["no c1 é"]), check_value(["no c1 e"]))
        self.assertEqual(len(check_value(["\U0001f600" * 1000])), 8)
        # A terminal or a text box can change the blanks of a text. Each group of blanks and control characters is
        # one space for the check value, and the blanks at the two ends of a line do not count.
        self.assertEqual(check_value(["no  c1 \t two\x0b\x0c words\u2028x\x85y\x7fz \r"]), check_value(["no c1 two words x y z"]))
        # A different line, a different sequence, and a different word are a different text.
        self.assertNotEqual(check_value(["ok a b"]), check_value(["ok a", "b"]))
        self.assertNotEqual(check_value(["ok a", "no b x"]), check_value(["no b x", "ok a"]))
        self.assertNotEqual(check_value(["ok a b c"]), check_value(["ok a c"]))
        self.assertNotEqual(check_value(["no a Not now."]), check_value(["no a Now."]))

    def test_notes_round_trip(self):
        for note in ("a\nb", "back\\slash", "line\r\nwin", "ok c1.s1\nno c1.s2 x", "cr\rcr",
                     "sep and\x1cand\x85and\x0b\x0c", "tail\\", "\\n is not a newline"):
            with self.subTest(note=note):
                one = encode_note(note)
                self.assertNotIn("\n", one)
                self.assertEqual(decode_note(one), note.replace("\r\n", "\n").replace("\r", "\n"))

    def test_decode_keeps_other_backslash_pairs(self):
        self.assertEqual(decode_note("a\\tb\\\\n\\n"), "a\\tb\\n\n")

    def test_notes_with_odd_characters_survive_the_parse(self):
        note = "sep and\x1cand\x85and\x0b\x0c\x1f end"
        answers = parse("walkthrough-answers x branch v1\nno a %s\n" % encode_note(note))
        self.assertEqual(answers.entries, [Entry("a", "no", note=note)])

    def test_parse_errors(self):
        head = "walkthrough-answers x branch v1\n"
        cases = [
            ("hello\n", "line 1"),
            ("walkthrough-answers x other v1\n", "line 1"),
            ("walkthrough-answers x branch v0x\n", "line 1"),
            ("walkthrough-answers x branch v1 0a1b2c3d 89abcdef more\n", "line 1"),
            ("", "line 1"),
            (head + "no c1.s1\n", "line 2"),
            (head + "no c1.s1   \n", "line 2"),
            (head + "pick c1.s1\n", "line 2"),
            (head + "pick c1.s1 x\n", "line 2"),
            (head + "pick c1.s1 0\n", "line 2"),
            (head + "pick c1.s1 1 2\n", "line 2"),
            (head + "ok\n", "line 2"),
            (head + "maybe c1.s1\n", "line 2"),
            (head + "ok c1.s1\n\nno c1.s1 note\n", "line 4"),
            (head + "ok c1.s1 c1.s1\n", "line 2"),
        ]
        for text, where in cases:
            with self.subTest(text=text):
                with self.assertRaises(AnswersError) as caught:
                    parse(text)
                self.assertTrue(str(caught.exception).startswith(where + ": "), str(caught.exception))

    def test_parse_ignores_empty_lines_and_spaces(self):
        answers = parse("\n  walkthrough-answers x branch v1  \n\nok a  b\n")
        self.assertEqual(answers.entries, [Entry("a", "ok"), Entry("b", "ok")])


class RecordTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.shas, self.folder, self.page = fixture.make_page(os.path.realpath(tmp.name))
        self.review = review_file.load(self.folder)

    def text(self, version, body):
        """The answers with the lines of `body`, as the page of a version gives them: the first line has the build of
        that page, and the check value of the lines."""
        return "walkthrough-answers fixture branch v%d %s %s\n%s" % (
            version, self.review["pages"][str(version)]["build"], check_value(body.rstrip("\n").split("\n")), body)

    def assert_refused(self, text, message):
        before = copy.deepcopy(self.review)
        with self.assertRaises(AnswersError) as caught:
            record(self.review, parse(text), text)
        self.assertIn(message, str(caught.exception))
        self.assertEqual(self.review, before)

    def test_record_refuses_another_version_and_another_review(self):
        self.assert_refused("walkthrough-answers other branch v1\nok branch\n", "These answers are for the review other, not fixture.")
        self.assert_refused("walkthrough-answers fixture branch v2\nok branch\n",
                            "These answers are for version 2, but the review is at version 1. Tell the user to reload the page.")
        self.review["version"] = 3
        self.assert_refused("walkthrough-answers fixture branch v3\nok branch\n", "No page of version 3 was built.")

    def test_record_refuses_another_build(self):
        # Answers from a page that a later build of the same version replaced, or with no build, change nothing.
        self.assert_refused("walkthrough-answers fixture branch v1\nok branch\n",
                            "These answers are from another build of version 1. Tell the user to reload the page and send them again.")
        fixture.with_options(self.folder)
        self.review = review_file.load(self.folder)
        old = self.text(2, "pick c1.s1 2\n")
        self.review["items"]["c1.s1"]["thread"][-1]["options"][1]["text"] = "Add the constant ONE."
        review_file.save(self.folder, self.review)
        review_page.build(self.folder)
        self.review = review_file.load(self.folder)
        self.assertNotEqual(self.text(2, "pick c1.s1 2\n").split(" ")[4], old.split(" ")[4], "the build of the new page")
        self.assert_refused(old, "These answers are from another build of version 2. Tell the user to reload the page and send them again.")
        text = self.text(2, "pick c1.s1 2\n")
        record(self.review, parse(text), text)
        self.assertEqual(self.review["items"]["c1.s1"]["thread"][-1]["picked"]["text"], "Add the constant ONE.")

    def test_record_refuses_a_text_that_is_not_the_text_of_the_page(self):
        # Claude writes the text of the user into a file. The check value of the first line makes sure that the
        # lines are the lines that the page gave.
        good = self.text(1, "ok branch c1.s1 c1.s2\nno c1 Name the two changes. Not only one.\n")
        head = good.split("\n")[0]
        changed = "is not the text that the page gave"
        for name, lines in (("a different note", "ok branch c1.s1 c1.s2\nno c1 Name the two changes.\n"),
                            ("an ID less", "ok branch c1.s1\nno c1 Name the two changes. Not only one.\n"),
                            ("an ID more", "ok branch c1.s1 c1.s2 c2.s1\nno c1 Name the two changes. Not only one.\n"),
                            ("a different sequence", "no c1 Name the two changes. Not only one.\nok branch c1.s1 c1.s2\n"),
                            ("a line less", "ok branch c1.s1 c1.s2\n"),
                            ("an ID that is not an item", "ok branch c1.s1 c9.s9\nno c1 Name the two changes. Not only one.\n")):
            with self.subTest(name):
                self.assert_refused(head + "\n" + lines, changed)
        self.assert_refused(" ".join(head.split(" ")[:5]) + "\n" + good.split("\n", 1)[1], "These answers have no check value")
        record(self.review, parse(good), good)
        self.assertEqual(self.review["version"], 2)

    def test_record_takes_a_text_with_different_blanks(self):
        good = self.text(1, "ok branch c1.s1\nno c1 Two  spaces,\ta tab.\n")
        body = "\r\n\r\n  ok  branch\tc1.s1  \r\n\r\nno c1 Two spaces, a tab.   "  # and no line feed at the end
        text = good.split("\n")[0] + body
        record(self.review, parse(text), text)
        self.assertEqual(self.review["items"]["c1"]["thread"][-1]["note"], "Two spaces, a tab.")

    def test_record_takes_the_text_of_a_page_with_no_check_value(self):
        # A page that version 0.1.12 or an earlier version made gives no check value, and `build` of those versions
        # did not record `check` for the page.
        del self.review["pages"]["1"]["check"]
        text = "walkthrough-answers fixture branch v1 %s\nok branch\n" % self.review["pages"]["1"]["build"]
        record(self.review, parse(text), text)
        self.assertEqual(self.review["version"], 2)

    def test_build_records_that_the_page_gives_a_check_value(self):
        self.assertIs(self.review["pages"]["1"]["check"], True)

    def test_record_refuses_unknown_ids(self):
        self.assert_refused(self.text(1, "ok branch c9.s1\n"), "c9.s1")
        self.assert_refused(self.text(1, "ok branch\nno nope Why?\n"), "nope")

    def test_record_refuses_a_pick_without_options(self):
        self.assert_refused(self.text(1, "ok branch\npick c1.s1 1\n"), "c1.s1 has no options in version 1")

    def test_record_a_pick(self):
        fixture.with_options(self.folder)
        self.review = review_file.load(self.folder)
        options = self.review["items"]["c1.s1"]["thread"][-1]["options"]
        self.assert_refused(self.text(2, "pick c1.s1 3\n"), "c1.s1 has no option 3 in version 2")
        self.assert_refused(self.text(2, "pick c1.s2 1\n"), "c1.s2 has no options in version 2")
        text = self.text(2, "ok c1.s2\npick c1.s1 2\npick branch 1\n")
        lines = record(self.review, parse(text), text)
        self.assertEqual(self.review["items"]["c1.s1"]["thread"][-1], {
            "version": 2, "answer": "pick", "option": 2, "hash": review_file.content_hash(options[1]),
            "item_hash": self.review["pages"]["2"]["hashes"]["c1.s1"], "picked": options[1]})
        self.assertEqual(self.review["items"]["branch"]["thread"][-1]["picked"], {"text": "f1-and-extra"})
        self.assertEqual(lines, ["Read the answers of version 2: 1 approved, 0 disapproved, 2 picked. The page is now version 3.",
                                 "pick c1.s1: option 2", "pick branch: option 1", "Open: 17 items."])
        # The options of version 2 are not options of version 3.
        self.review["pages"]["3"] = self.review["pages"]["2"]
        self.assert_refused(self.text(3, "pick c1 1\n"), "c1 has no options in version 3")

    def test_a_pick_of_a_step_whose_code_changed_is_changed(self):
        # m2: a pick approves the code of the step when the user picked. A new cut that gives the step other code
        # removes this approval, as for an ok answer.
        fixture.with_options(self.folder)
        self.review = review_file.load(self.folder)
        text = self.text(2, "pick c1.s1 2\n")
        record(self.review, parse(text), text)
        repo = review_file.repo_of(self.folder)
        files = review_file.section_files(self.review, repo)
        commits = review_file.section_commits(self.review, repo)

        def state():
            return review_page.states(self.review, review_file.hashes(self.review, files, commits))["c1.s1"]
        self.assertEqual(state(), ("approved", "Approved: option 2"))
        c1 = self.review["sections"][0]
        c1["steps"][0]["text"] = "Other words."
        self.assertEqual(state(), ("approved", "Approved: option 2"))
        c1["steps"][0]["parts"] = ["p1", "p2"]
        del c1["steps"][1]
        self.assertEqual(state(), ("changed", "Changed since you approved: look again"))

    def test_record_writes_the_threads_and_the_next_version(self):
        text = self.text(1, "ok branch c1.s1\nno c1.s2 Too big.\\nSplit it.\n")
        hashes = self.review["pages"]["1"]["hashes"]
        lines = record(self.review, parse(text), text)
        threads = {i: self.review["items"][i]["thread"] for i in ("branch", "c1.s1", "c1.s2")}
        self.assertEqual(threads["branch"], [{"version": 1, "answer": "ok", "hash": hashes["branch"]}])
        self.assertEqual(threads["c1.s1"], [{"version": 1, "answer": "ok", "hash": hashes["c1.s1"]}])
        self.assertEqual(threads["c1.s2"], [{"version": 1, "answer": "no", "note": "Too big.\nSplit it.", "hash": hashes["c1.s2"]}])
        self.assertEqual(self.review["version"], 2)
        self.assertEqual(self.review["rounds"][-1], {"version": 1, "text": text})
        self.assertEqual(lines, ["Read the answers of version 1: 2 approved, 1 disapproved, 0 picked. The page is now version 2.",
                                 "no c1.s2: Too big.\nSplit it.", "Open: 18 items."])


@unittest.skipIf(sync_playwright is None, "Playwright is not installed")
class RoundTripTest(unittest.TestCase):
    def test_the_page_and_the_script_agree(self):
        note = 'Why "</script>"?\nAnd \\n here'
        # Characters that are not ASCII, a tab, two spaces, and other blanks: the page and the script must give the
        # same check value for them, or `answers` refuses the text of the page.
        odd = "na\u00efve caf\u00e9 \U0001f600 \u2014 a tab\there, two  spaces, nbsp\u00a0x, form\x0cfeed, sep\u2028end"
        with tempfile.TemporaryDirectory() as tmp:
            shas, folder, page_path = fixture.make_page(os.path.realpath(tmp))
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch()
                except Exception as e:
                    raise unittest.SkipTest("chromium does not start: %s" % str(e).split("\n")[0])
                try:
                    page = browser.new_page()
                    page.goto("file://" + page_path)
                    # The page shows one item at a time: select each item in the dropdown, then click its button.
                    for item_id in ("branch", "c1.s1"):
                        page.select_option("#jump", item_id)
                        page.click('article[data-id="%s"] button.approve' % item_id)
                    page.select_option("#jump", "c2.s3")
                    page.click('article[data-id="c2.s3"] button.disapprove')
                    page.keyboard.type('Why "</script>"?')
                    page.keyboard.press("Enter")
                    page.keyboard.type("And \\n here")
                    page.select_option("#jump", "c2.s2")
                    page.click('article[data-id="c2.s2"] button.disapprove')
                    page.fill('article[data-id="c2.s2"] > textarea.note', odd)
                    page.click("#send")
                    page.wait_for_function("document.getElementById('sent-status').textContent !== ''")
                    text = page.input_value("#answers")
                finally:
                    browser.close()
            self.assertRegex(text.split("\n")[0], r"^walkthrough-answers fixture branch v1 [0-9a-f]{8} [0-9a-f]{8}$")
            answers = os.path.join(folder, "answers-v1.txt")
            with open(answers, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            run = subprocess.run([sys.executable, "-I", WALKTHROUGH, "answers", folder, answers],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            review = review_file.load(folder)
            self.assertEqual(review["items"]["c2.s3"]["thread"][0]["note"], note)
            self.assertEqual(review["items"]["c2.s2"]["thread"][0]["note"], odd)
            self.assertEqual(review["version"], 2)


if __name__ == "__main__":
    unittest.main()
