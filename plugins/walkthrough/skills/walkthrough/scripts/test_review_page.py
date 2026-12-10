"""Tests of review_page.py, on the test repository of fixture.py.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import copy
import json
import os
import re
import tempfile
import unittest

import fixture
import review_file
import review_page
from review_file import ReviewError
from review_git import blob_at, commit_files


def read_data(page):
    with open(page, encoding="utf-8") as f:
        html = f.read()
    block = re.search(r'<script type="application/json" id="review">(.*?)</script>', html, re.S)
    return html, json.loads(block.group(1))


class PageCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = os.path.realpath(self._tmp.name)
        self.shas, self.folder, self.page = fixture.make_page(self.tmp)
        self.html, self.data = read_data(self.page)
        self.repo = self.shas["repo"]


class BuildTest(PageCase):
    def test_build_writes_the_page_with_its_data(self):
        d = self.data
        self.assertEqual((d["name"], d["kind"], d["version"]), ("fixture", "branch", 1))
        self.assertEqual([s["n"] for s in d["sections"]], [1, 2, 3, 4])
        self.assertEqual({s["of"] for s in d["sections"]}, {4})
        self.assertEqual(d["branch"]["id"], "branch")
        self.assertEqual(d["branch"]["commits"][0][:2], ["c1", self.shas["c1"]])
        c2 = d["sections"][1]
        self.assertEqual([s["id"] for s in c2["steps"]], ["c2.s1", "c2.s2", "c2.s3"])
        self.assertEqual(d["sections"][0]["commit"]["message"],
                         "Change app.py in two places\n\nf1 returns 100, and a new function extra() returns 0.")
        self.assertEqual(d["sections"][0]["commit"]["stat"], [["app.py", 4, 1, None]])
        files = {s["id"]: s["files"] for s in d["sections"]}
        self.assertEqual(files["c3"]["old.txt"]["status"], "D")
        self.assertEqual(files["c1"]["app.py"]["status"], "M")
        self.assertEqual(files["c2"]["test_app.py"]["status"], "A")
        self.assertIn("<title>Walkthrough: fixture v1</title>", self.html)

    def test_the_rebuild_of_each_file_equals_git(self):
        review = review_file.load(self.folder)
        for section in review["sections"]:
            sid = section["id"]
            sha = section["commit"]
            for f in commit_files(self.repo, sha + "^1", sha):
                if f.summary:
                    continue
                blob = blob_at(self.repo, sha, f.path)
                want = "" if blob is None else blob.decode("utf-8")
                self.assertEqual("".join(review_page.rebuild(self.data, sid, f.path)), want, sid + " " + f.path)
        self.assertEqual(len(review_page.rebuild(self.data, "c2", "test_app.py", 1)), 30)

    def test_the_start_after_a_chain_and_after_a_merge(self):
        sections = {s["id"]: s for s in self.data["sections"]}
        self.assertEqual(sections["c3"]["files"]["page.html"]["start"], {"after": "c2"})
        start = sections["c4"]["files"]["app.py"]["start"]
        self.assertEqual(list(start), ["text"])
        merged = blob_at(self.repo, self.shas["merge"], "app.py").decode("utf-8")
        self.assertEqual(self.data["texts"][start["text"]], merged)
        self.assertIsNone(sections["c2"]["files"]["test_app.py"]["start"])

    def test_code_with_html_stays_text_in_the_data(self):
        with open(review_page.TEMPLATE, encoding="utf-8") as f:
            shell = f.read()
        self.assertEqual(self.html.count("</script"), shell.count("</script"))
        part = self.data["sections"][1]["files"]["page.html"]["parts"][0]
        self.assertIn('<script>alert("x")</script></script><!--\n', part["add"])

    def test_states_and_labels(self):
        review = review_file.load(self.folder)
        files = review_file.section_files(review, self.repo)
        base = review_page.page_data(review, files, self.repo)
        hash_s1 = base["sections"][0]["steps"][0]["hash"]
        review["items"] = {
            "c1.s1": {"thread": [{"version": 1, "answer": "ok", "hash": hash_s1}]},
            "c1.s2": {"thread": [{"version": 1, "answer": "ok", "hash": "0"}]},
            "c1": {"thread": [{"version": 1, "answer": "no", "note": "Name it.", "hash": "1"}]},
        }
        data = review_page.page_data(review, files, self.repo)
        items = {"branch": data["branch"]}
        for sec in data["sections"]:
            for item in sec["steps"] + [sec["commit"]]:
                items[item["id"]] = item
        self.assertEqual((items["c1.s1"]["state"], items["c1.s1"]["label"]), ("approved", "Approved"))
        self.assertEqual((items["c1.s2"]["state"], items["c1.s2"]["label"]),
                         ("changed", "Changed since you approved: look again"))
        self.assertEqual(items["c1"]["state"], "disapproved")
        self.assertEqual(items["c1"]["thread"], [{"version": 1, "who": "you", "note": "Name it."}])
        self.assertEqual(items["c1.s1"]["thread"], [])
        self.assertEqual(len(items), 21)
        for id_, item in items.items():
            if id_ not in ("c1.s1", "c1.s2", "c1"):
                self.assertEqual((item["state"], item["label"]), ("open", "Open"), id_)
            self.assertIsNone(item["options"])

    def test_states_of_pick_and_auto(self):
        review = {"sections": [{"id": "c1", "commit": "aaa", "steps": []}], "items": {
            "a": {"thread": [{"version": 1, "answer": "auto", "item": "b", "option": 1, "hash": "9"}]},
            "b": {"thread": [{"version": 1, "answer": "auto", "item": "b", "option": 1, "hash": "1"}]},
            "p": {"thread": [{"version": 1, "answer": "pick", "option": 2, "hash": "1"}],
                  "applied": {"version": 2, "option": 2, "head": "h", "commit": "aaa"}},
            "q": {"thread": [{"version": 1, "answer": "pick", "option": 1, "hash": "1"}]},
        }}
        got = review_page.states(review, {"a": "1", "b": "1", "p": "1", "q": "1", "r": "1"})
        self.assertEqual(got["a"], ("changed", "Changed since you approved: look again"))
        self.assertEqual(got["b"], ("approved", "Approved: you picked this code"))
        self.assertEqual(got["p"], ("approved", "Approved: option 2 (in c1)"))
        self.assertEqual(got["q"], ("approved", "Approved: option 1"))
        self.assertEqual(got["r"], ("open", "Open"))

    def test_the_thread_shows_who_said_what(self):
        review = review_file.load(self.folder)
        review["items"] = {"c1.s1": {"thread": [
            {"version": 1, "answer": "no", "note": "Why?", "hash": "1"},
            {"version": 2, "reply": "Because."},
            {"version": 2, "answer": "pick", "option": 2, "hash": "1"},
            {"version": 3, "answer": "auto", "item": "c1.s1", "option": 2, "hash": "1"}]}}
        files = review_file.section_files(review, self.repo)
        item = review_page.page_data(review, files, self.repo)["sections"][0]["steps"][0]
        self.assertEqual(item["thread"], [
            {"version": 1, "who": "you", "note": "Why?"},
            {"version": 2, "who": "claude", "reply": "Because."},
            {"version": 2, "who": "you", "option": 2},
            {"version": 3, "who": "auto", "item": "c1.s1", "option": 2}])

    def test_build_records_the_hashes_and_ids(self):
        review = review_file.load(self.folder)
        review["sections"][3]["steps"][0].pop("id")
        review_file.save(self.folder, review)
        review_page.build(self.folder)
        review = review_file.load(self.folder)
        self.assertEqual(review["sections"][3]["steps"][0]["id"], "c4.s2")
        self.assertEqual(review["sections"][3]["next"], 3)
        self.assertEqual(list(review["pages"]["1"]["hashes"]), review_file.item_ids(review))

    def test_build_refuses_errors(self):
        review = review_file.load(self.folder)
        del review["sections"][0]["steps"][1]
        review_file.save(self.folder, review)
        os.remove(self.page)
        with self.assertRaises(ReviewError) as cm:
            review_page.build(self.folder)
        self.assertIn("in no step", str(cm.exception))
        self.assertFalse(os.path.exists(self.page))

    def test_build_refuses_steps_that_do_not_give_the_commit(self):
        review = review_file.load(self.folder)
        files = review_file.section_files(review, self.repo)
        data = review_page.page_data(review, files, self.repo)
        data["sections"][0]["files"]["app.py"]["parts"][0]["add"] = ["x\n"]
        with self.assertRaises(ReviewError) as cm:
            review_page.verify(data, files)
        self.assertIn("c1 app.py: the steps do not give the file of the commit", str(cm.exception))

    def test_the_page_is_small(self):
        self.assertLess(os.path.getsize(self.page), 300000)

    def test_write_page_keeps_backslashes(self):
        data = copy.deepcopy(self.data)
        data["name"] = "a\\1 <&>"
        path = review_page.write_page(self.folder, data)
        html, back = read_data(path)
        self.assertEqual(back["name"], "a\\1 <&>")
        self.assertIn("<title>Walkthrough: a\\1 &lt;&amp;&gt; v1</title>", html)


if __name__ == "__main__":
    unittest.main()
