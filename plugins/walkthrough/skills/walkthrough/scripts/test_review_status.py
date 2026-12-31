"""Tests of review_status.py: the lines of the `status` command at each point of a review.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import os
import tempfile
import unittest

import fixture
import review_answers
import review_apply
import review_file
import review_page
import review_status
from review_file import ReviewError
from review_status import status

ALL = ("branch c1.s1 c1.s2 c1 c2.s1 c2.s2 c2.s3 c2 c3.s1 c3.s2 c3.s3 c3.s4 c3.s5 c3.s6 c3.s7 c3.s8 c3.s9 c3.s10 c3 "
       "c4.s1 c4").split()


class StatusCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = os.path.realpath(self._tmp.name)

    def status(self):
        return status(self.review, review_file.section_files(self.review, self.repo), self.repo)

    def first(self, version, counts):
        """The first line of the status: the version, the branch with its last commit, and the numbers of the items."""
        branch, sections = self.review["branch"], self.review["sections"]
        steps = sum(len(section["steps"]) for section in sections)
        items = 1 + len(sections) + sum(1 for section in sections for step in section["steps"] if step.get("id"))

        def count(n, word):
            return "%d %s%s" % (n, word, "" if n == 1 else "s")
        return "Version %d (%s at %s): %s, %s, %s (%s)." % (version, branch["name"], branch["head"][:7],
                                                            count(len(sections), "commit"), count(steps, "step"),
                                                            count(items, "item"), counts.rstrip("."))

    def answer(self, *lines):
        """Record the marks of the current version. The page of this version is built first."""
        review_file.save(self.folder, self.review)
        review_page.build(self.folder)
        self.review = review_file.load(self.folder)
        version = self.review["version"]
        text = "walkthrough-answers fixture branch v%d %s\n%s\n" % (
            version, self.review["pages"][str(version)]["build"], "\n".join(lines))
        review_answers.record(self.review, review_answers.parse(text), text)


class TestRenamedFiles(StatusCase):
    def setUp(self):
        super().setUp()
        shas, self.folder = fixture.make_rename_review(self.tmp)
        self.repo = shas["repo"]
        self.review = review_file.load(self.folder)

    def test_the_place_of_a_step_tells_the_old_path(self):
        # Claude reads the file before the commit at the old path (git show COMMIT^:OLD_PATH).
        files = review_file.section_files(self.review, self.repo)
        lines = review_status.show(self.review, files, self.repo, ["c6.s4", "c6.s2", "c6.s5", "c6.s1", "c7.s1"])
        for line in ("  src/new name.py p1 (renamed from lib/old name.py; line 20 after the commit; removes 1 line)",
                     "  moved.txt p1 (renamed from same.txt; no other changes)",
                     "  start.sh p1 (renamed from tool.sh; mode 100644 → 100755)",
                     "  copy.txt p1 (lines 1-30 after the commit)",
                     "  src/new name.py p1 (line 2 after the commit; removes 1 line)"):  # c7: the path is not new there
            self.assertIn(line, lines)

    def test_the_status_counts_one_step_for_each_renamed_file(self):
        self.assertEqual(self.status()[0], self.first(1, "0 approved, 0 disapproved, 37 open."))
        self.assertEqual([len(section["steps"]) for section in self.review["sections"][4:]], [6, 6, 1])


class TestStatusOfTheFirstVersion(StatusCase):
    def setUp(self):
        super().setUp()
        self.repo = fixture.make_repo(self.tmp)["repo"]
        self.folder = review_file.start(self.repo, branch="feature", name="fixture")
        self.review = review_file.load(self.folder)

    def test_a_review_without_steps(self):
        self.assertEqual(self.status(), [self.first(1, "0 approved, 0 disapproved, 5 open."),
                                         "No steps: c1, c2, c3, c4.",
                                         "Open: branch, c1, c2, c3, c4.",
                                         "Not all the items are approved."])

    def test_new_steps_have_no_id_before_build(self):
        self.review["sections"][0]["steps"] = [{"file": "app.py", "parts": ["p1", "p2"], "text": "All."}]
        self.assertEqual(self.status(), [self.first(1, "0 approved, 0 disapproved, 5 open."),  # the items with an ID
                                         "No steps: c2, c3, c4.",
                                         "New steps without an ID: c1.step1. Run build.",
                                         "Open: branch, c1, c2, c3, c4.",
                                         "Not all the items are approved."])

    def test_the_line_of_the_open_items_names_twelve_items(self):
        fixture.cut(self.review)
        self.assertEqual(self.status(), [self.first(1, "0 approved, 0 disapproved, 21 open."),
                                         "Open: %s, and 9 more." % ", ".join(ALL[:12]),
                                         "Not all the items are approved."])

    def test_steps_with_errors_stop_the_status(self):
        fixture.cut(self.review)
        del self.review["sections"][0]["steps"][1]
        with self.assertRaisesRegex(ReviewError, "c1: p2 of app.py is in no step"):
            self.status()

    def test_all_the_items_are_approved(self):
        fixture.cut(self.review)
        self.answer("ok " + " ".join(ALL))
        self.assertEqual(self.status(), [self.first(2, "21 approved, 0 disapproved, 0 open."), "All the items are approved."])

    def test_an_approved_step_with_new_code_is_open_again(self):
        fixture.cut(self.review)
        self.answer("ok " + " ".join(ALL))
        steps = self.review["sections"][1]["steps"]  # c2.s1 gets the lines of c2.s2 also
        steps[0]["parts"] = ["p1"]
        del steps[1]
        self.assertEqual(self.status(), [self.first(2, "19 approved, 0 disapproved, 1 open."),
                                         "Open: c2.s1 (changed).",
                                         "Not all the items are approved."])


class TestStatusOfARound(StatusCase):
    """On version 2 of the fixture (`fixture.with_options`): `no` on branch, c1.s1, and c1, each with an entry of
    Claude. c1.s1 has 2 options with steps, c1 has 2 messages, and branch has 2 names."""

    def setUp(self):
        super().setUp()
        shas, self.folder, _ = fixture.make_page(self.tmp)
        self.repo = shas["repo"]
        fixture.with_options(self.folder)
        self.review = review_file.load(self.folder)

    def test_disapproved_items_and_a_note_without_a_reply(self):
        rest = [i for i in ALL if i not in ("branch", "c1.s1", "c1")]
        self.assertEqual(self.status(), [self.first(2, "0 approved, 3 disapproved, 18 open."),
                                         "Open: %s, and 6 more." % ", ".join(rest[:12]),
                                         "Disapproved: branch, c1.s1, c1.",
                                         "Not all the items are approved."])
        del self.review["items"]["c1"]["thread"][-1]
        self.assertEqual(self.status()[2:4], ["Disapproved: branch, c1.s1, c1.", "No reply to the note: c1."])

    def test_alternatives_that_the_next_version_does_not_show(self):
        self.review["items"]["c1"]["thread"][-1] = {"version": 2, "reply": "The message is correct."}
        self.answer("ok c1.s2")  # no mark on branch, c1.s1, or c1
        self.assertEqual(self.status()[2:], ["Disapproved: branch, c1.s1, c1.",
                                             "The alternatives do not show in this version: branch, c1.s1.",
                                             "Not all the items are approved."])
        entry = dict(self.review["items"]["c1.s1"]["thread"][-1], version=3)
        self.review["items"]["c1.s1"]["thread"].append(entry)
        self.assertEqual(self.status()[3], "The alternatives do not show in this version: branch.")

    def plan(self, last):
        """The lines of `status` about reword, when the user picked message 1 of c1 and name 1 of the branch."""
        return ["Picked, not reworded: branch, c1.",
                "  c1 gets this message:",
                "    Change f1 and add extra()",
                "",
                "    f1 returns 100. extra() returns 0.",
                "  The branch gets the name f1-and-extra.",
                "  reword makes new commits, with new hashes, for:"] + self.commits(1, last)

    def commits(self, first, last):
        """The lines of the commits c<first> to c<last>: the ID, the short hash, and the subject."""
        subjects = review_file.section_commits(self.review, self.repo)
        return ["    %s %s %s" % (section["id"], section["commit"][:7], subjects[section["id"]].subject)
                for section in self.review["sections"][first - 1:last]]

    def test_the_picks_until_reword(self):
        rest = [i for i in ALL if i not in ("branch", "c1.s1", "c1")]
        self.answer("ok " + " ".join(rest), "pick branch 1", "pick c1.s1 2", "pick c1 1")
        self.assertEqual(self.status(), [self.first(3, "21 approved, 0 disapproved, 0 open."),
                                         "Picked, not applied: c1.s1 (option 2)."] + self.plan(4)
                         + ["All the items are approved."])
        review_apply.apply_pick(self.review, self.repo, "c1.s1")
        self.assertEqual(self.status()[1], "Applied, not in a commit: c1.s1 (option 2).")
        fixture.run_git(self.repo, "commit", "-am", "Use a constant in f1")
        self.assertEqual(review_file.update(self.review, self.repo)[0], "Added c5: Use a constant in f1")
        self.assertEqual(self.status(), [self.first(3, "21 approved, 0 disapproved, 1 open."),
                                         "No steps: c5.",
                                         "Open: c5."] + self.plan(5) + ["Not all the items are approved."])
        self.review["sections"][-1]["steps"] = [{"file": "app.py", "parts": ["p1", "p2"], "text": "Add ONE, and use it."}]
        self.assertEqual(self.status()[:2], [self.first(3, "21 approved, 0 disapproved, 1 open."),
                                             "New steps without an ID: c5.step1. Run build."])
        self.assertEqual(self.status()[-1], "Not all the items are approved.")
        self.answer("ok c5")  # build approves c5.s1, because it is the code of the pick
        self.assertEqual(self.status(), [self.first(4, "23 approved, 0 disapproved, 0 open.")] + self.plan(5)
                         + ["All the items are approved."])
        review_apply.reword(self.review, self.repo)
        self.assertEqual(self.status(), [self.first(4, "23 approved, 0 disapproved, 0 open."), "All the items are approved."])

    def test_a_new_name_only_makes_no_new_commits(self):
        self.answer("pick branch 2")
        self.assertEqual(self.status()[-4:], ["Picked, not reworded: branch.",
                                              "  The branch gets the name app-changes.",
                                              "  reword makes no new commits.",
                                              "Not all the items are approved."])

    def test_a_new_message_of_a_commit_in_the_middle(self):
        self.review["items"]["c3"] = {"thread": [{"version": 1, "answer": "no", "note": "Too long.", "hash": "x"},
                                                 {"version": 2, "options": [{"text": "Change other files"}, {"text": "More"}]}]}
        self.answer("pick c3 1")
        self.assertEqual(self.status()[-7:], ["Picked, not reworded: c3.",
                                              "  c3 gets this message:",
                                              "    Change other files",
                                              "  reword makes new commits, with new hashes, for:"] + self.commits(3, 4)
                         + ["Not all the items are approved."])
        self.assertRegex(self.commits(3, 4)[0], r"^    c3 [0-9a-f]{7} Change the logo, the notes, and other files$")

    def test_the_first_line_of_a_pr_review(self):
        self.review["branch"]["pr"] = 12
        self.assertRegex(self.status()[0], r"^Version 2 \(feature at [0-9a-f]{7}, PR 12\): 4 commits, 16 steps, 21 items "
                                           r"\(0 approved, 3 disapproved, 18 open\)\.$")
        files = review_file.section_files(self.review, self.repo)
        self.assertEqual(review_status.summary(self.review, files, self.repo), self.status()[0])

    def test_a_commit_that_is_not_the_alternative(self):
        self.answer("pick c1.s1 2")
        review_apply.apply_pick(self.review, self.repo, "c1.s1")
        with open(os.path.join(self.repo, "app.py"), "a", encoding="utf-8") as f:
            f.write("# a line that the alternative does not have\n")
        fixture.run_git(self.repo, "commit", "-am", "Use a constant in f1")
        review_file.update(self.review, self.repo)
        self.assertIn("Applied, but the commit is different: c1.s1 (option 2).", self.status())

    def test_a_picked_name_that_the_branch_has(self):
        self.review["items"]["branch"]["thread"][-1]["options"][0]["text"] = "feature"
        self.answer("pick branch 1")
        self.assertFalse([line for line in self.status() if line.startswith("Picked")])


class TestShow(StatusCase):
    """What an item is, and its thread, on version 2 of the fixture (`fixture.with_options`)."""

    def setUp(self):
        super().setUp()
        self.shas, self.folder, _ = fixture.make_page(self.tmp)
        self.repo = self.shas["repo"]
        fixture.with_options(self.folder)
        self.review = review_file.load(self.folder)

    def show(self, *ids):
        return review_status.show(self.review, review_file.section_files(self.review, self.repo), self.repo, ids)

    def test_a_step_with_its_lines_after_the_commit(self):
        c1, c2 = self.shas["c1"][:7], self.shas["c2"][:7]
        self.assertEqual(self.show("c1.s2"), ["c1.s2: step 2 of 2 of c1 (%s Change app.py in two places)" % c1,
                                              "  app.py p2 (lines 40-42 after the commit)",
                                              "  Text: Step c1.s2."])
        self.assertEqual(self.show("c2.s2")[1], "  test_app.py p1:31-60 (lines 31-60 after the commit)")
        self.assertEqual(self.show("c2.s3")[:2], ["c2.s3: step 3 of 3 of c2 (%s Add a big test file and a script tag)" % c2,
                                                  "  page.html p1 (line 5 after the commit)"])

    def test_steps_that_remove_lines_and_summary_files(self):
        places = {i: self.show(i)[1] for i in ("c1.s1", "c3.s4", "c3.s6", "c3.s9")}
        self.assertEqual(places, {"c1.s1": "  app.py p1 (line 2 after the commit; removes 1 line)",
                                  "c3.s4": "  logo.png p1 (binary, 16 bytes → 20 bytes)",
                                  "c3.s6": "  old.txt p1 (removes 3 lines)",
                                  "c3.s9": "  run.sh p1 (mode 100644 → 100755)"})

    def test_a_commit_item_and_the_branch_item(self):
        self.assertEqual(self.show("c1")[:4], ["c1: the message of commit 1 of 4 (%s)" % self.shas["c1"][:7],
                                               "    Change app.py in two places",
                                               "",
                                               "    f1 returns 100, and a new function extra() returns 0."])
        self.assertEqual(self.show("branch")[0], "branch: the branch feature, from %s" % self.review["branch"]["base"][:7])
        self.review["branch"]["pr"] = 7
        self.assertTrue(self.show("branch")[0].endswith(", PR 7"))
        with self.assertRaisesRegex(ReviewError, "c9.s1 is not an item of the review."):
            self.show("c9.s1")

    def test_the_thread_of_an_item(self):
        self.assertEqual(self.show("c1.s1")[3:], [
            "  v1 note: Why 100?",
            "  v2 reply: The tests need a large value.",
            "  v2 option 1: Return 1000. (1 step: app.py)",
            "      1. app.py: Make f1 return 1000.",
            "  v2 option 2: Add a constant. (2 steps: app.py)",
            "      1. app.py: Add ONE.",
            "      2. app.py: Use ONE."])
        self.assertEqual(self.show("c1")[4:], [
            "  v1 note: Name the two changes.",
            "  v2 option 1: Change f1 and add extra()",
            "",
            "      f1 returns 100. extra() returns 0.",
            "  v2 option 2: Update app.py"])
        self.answer("ok c1.s2", "pick c1.s1 2", "pick branch 1")
        self.assertEqual(self.show("c1.s2")[3:], ["  v2: approved"])
        self.assertEqual(self.show("c1.s1")[-1], "  v2: picked option 2")
        review_apply.apply_pick(self.review, self.repo, "c1.s1")
        self.assertEqual(self.show("c1.s1")[-1], "  applied: option 2, not in a commit")
        fixture.run_git(self.repo, "commit", "-am", "Use a constant in f1")
        review_file.update(self.review, self.repo)
        self.assertEqual(self.show("c1.s1")[-1], "  applied: option 2, %s" % self.review["branch"]["head"][:7])

    def test_the_items_of_the_marks_of_a_version(self):
        files = review_file.section_files(self.review, self.repo)
        marked = review_status.marked_items(self.review, files, self.repo, 1)
        self.assertEqual(marked[0], "The items of these marks:")
        self.assertEqual([line for line in marked if not line.startswith(" ") and line][1:],
                         ["branch: the branch feature, from %s" % self.review["branch"]["base"][:7],
                          "c1.s1: step 1 of 2 of c1 (%s Change app.py in two places)" % self.shas["c1"][:7],
                          "c1: the message of commit 1 of 4 (%s)" % self.shas["c1"][:7]])
        self.answer("ok c1.s2", "pick c1.s1 2", "pick c1 1")
        marked = review_status.marked_items(self.review, files, self.repo, 2)
        self.assertEqual(marked[1:7], ["c1.s1: step 1 of 2 of c1 (%s Change app.py in two places)" % self.shas["c1"][:7],
                                       "  app.py p1 (line 2 after the commit; removes 1 line)",
                                       "  Text: Step c1.s1.",
                                       "  Picked option 2: Add a constant.",
                                       "    1. app.py: Add ONE.",
                                       "    2. app.py: Use ONE."])
        self.assertEqual(marked[-3:], ["  Picked option 1: Change f1 and add extra()", "", "    f1 returns 100. extra() returns 0."])
        # Only the branch item has a mark of version 1 as its last mark: the user gave it no mark in version 2.
        self.assertEqual(review_status.marked_items(self.review, files, self.repo, 1),
                         ["The items of these marks:", "branch: the branch feature, from %s" % self.review["branch"]["base"][:7]])
        self.answer("ok c2.s1")
        self.assertEqual(review_status.marked_items(self.review, files, self.repo, 3), [])  # only an approval


if __name__ == "__main__":
    unittest.main()
