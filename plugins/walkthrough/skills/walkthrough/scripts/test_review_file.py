"""Tests of review_file.py, on the test repository of fixture.py. They use a fake `gh` and no network.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import datetime
import json
import os
import tempfile
import unittest
from unittest import mock

import fixture
import review_file


class FixtureCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = os.path.realpath(self._tmp.name)
        self.r = fixture.make_repo(self.tmp)
        self.repo = self.r["repo"]

    def reviews(self):
        folder = os.path.join(self.repo, "docs", "superpowers", "reviews")
        return sorted(os.listdir(folder)) if os.path.isdir(folder) else []


class TestStart(FixtureCase):
    def test_folder_name(self):
        self.assertEqual(review_file.folder_name(datetime.date(2026, 12, 10), "team/feature"), "2026-12-10-team-feature")

    def test_start_writes_the_review_file(self):
        folder = review_file.start(self.repo, branch="feature", name="fixture")
        self.assertEqual(folder, os.path.join(os.path.realpath(self.repo), "docs", "superpowers", "reviews", "fixture"))
        with open(os.path.join(folder, "review.json"), encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(text.endswith("}\n"))
        review = json.loads(text)
        r = self.r
        self.assertEqual((review["format"], review["kind"], review["version"], review["name"]), (1, "branch", 1, "fixture"))
        self.assertEqual(review["branch"], {"name": "feature", "base": r["main"], "head": r["c4"], "pr": None})
        self.assertEqual(review["sections"], [
            {"id": "c%d" % k, "commit": r["c%d" % k], "next": 1, "steps": []} for k in (1, 2, 3, 4)])
        self.assertEqual((review["items"], review["pages"], review["rounds"]), ({}, {}, []))

    def test_start_refuses(self):
        with self.assertRaisesRegex(review_file.ReviewError, "no commits"):
            review_file.start(self.repo, branch="main", name="x")
        self.assertEqual(self.reviews(), [])
        with self.assertRaisesRegex(review_file.ReviewError, "There is no branch nope"):
            review_file.start(self.repo, branch="nope", name="x")
        review_file.start(self.repo, branch="feature", name="fixture")
        with self.assertRaisesRegex(review_file.ReviewError, "exists"):
            review_file.start(self.repo, branch="feature", name="fixture")
        fixture.run_git(self.repo, "checkout", "--quiet", "-b", "other", self.r["main"])
        fixture.run_git(self.repo, "commit", "--quiet", "--allow-empty", "-m", "Other")
        other = fixture.run_git(self.repo, "rev-parse", "HEAD")
        with self.assertRaisesRegex(review_file.ReviewError, "not an ancestor"):
            review_file.start(self.repo, branch="feature", base=other, name="y")
        self.assertEqual(self.reviews(), ["fixture"])

    def test_start_with_a_pr(self):
        payload = {"headRefName": "feature", "headRefOid": self.r["c4"], "baseRefOid": self.r["main"]}
        folder = fixture.fake_gh(self.tmp, payload)
        with mock.patch.dict(os.environ, {"PATH": folder + os.pathsep + os.environ["PATH"]}):
            path = review_file.start(self.repo, pr=7, name="pr")
        review = review_file.load(path)
        self.assertEqual(review["branch"]["name"], "feature")
        self.assertEqual(review["branch"]["pr"], 7)
        self.assertEqual(len(review["sections"]), 4)

    def test_save_and_load_round_trip(self):
        folder = review_file.start(self.repo, branch="feature", name="fixture")
        review = review_file.load(folder)
        review["rounds"].append({"version": 1, "text": "café\n"})
        review_file.save(folder, review)
        self.assertEqual(review_file.load(folder), review)
        with open(os.path.join(folder, "review.json"), encoding="utf-8") as f:
            self.assertIn("café", f.read())
        self.assertEqual(review_file.repo_of(folder), os.path.realpath(self.repo))


class TestListing(FixtureCase):
    def setUp(self):
        super().setUp()
        _, self.folder = fixture.make_review(self.tmp, self.r)
        self.review = review_file.load(self.folder)
        repo = review_file.repo_of(self.folder)
        self.files = review_file.section_files(self.review, repo)
        self.commits = review_file.section_commits(self.review, repo)

    def _listing(self, ids=()):
        return review_file.parts_listing(self.review, self.files, self.commits, ids)

    def test_the_parts_listing(self):
        out = self._listing(["c2"]).split("\n")
        for line in ("c2 " + self.r["c2"][:7] + " Add a big test file and a script tag",
                     "  test_app.py (A, 1 part)", "    p1 at line 1: -0 +60",
                     "      60 + def test_60(): assert f(1) == 60",
                     "       1 + <script>alert(\"x\")</script></script><!--"):
            self.assertIn(line, out)
        out = self._listing(["c3"]).split("\n")
        for line in ("  logo.png (M, 1 part, binary, 16 bytes → 20 bytes)", "    p1 (no lines)", "         - x"):
            self.assertIn(line, out)

    def test_no_ids_lists_only_sections_without_steps(self):
        self.review["sections"][1]["steps"] = []
        out = review_file.parts_listing(self.review, self.files, self.commits)
        self.assertIn("c2 ", out)
        self.assertNotIn("c1 ", out)


if __name__ == "__main__":
    unittest.main()
