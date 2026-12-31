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
from unittest import mock

import fixture
import review_file
import review_page
from review_file import ReviewError, content_hash
from review_git import blob_at, commit_files, option_steps

PRISM_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "prism.js")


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


class RenamedFilesTest(unittest.TestCase):
    """The page data of a review with a commit that gives files a new path (fixture.make_rename_review)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.shas, self.folder, self.page = fixture.make_rename_page(os.path.realpath(self._tmp.name))
        self.repo = self.shas["repo"]
        self.data = read_data(self.page)[1]
        self.files = {s["id"]: s["files"] for s in self.data["sections"]}

    def text_at(self, commit, path):
        return blob_at(self.repo, self.shas[commit], path).decode("utf-8")

    def test_each_file_has_its_old_path(self):
        self.assertEqual({path: f["old_path"] for path, f in self.files["c6"].items()}, {
            "copy.txt": None, "moved.txt": "same.txt", "pic2.bin": "pic.bin", "src/new name.py": "lib/old name.py",
            "start.sh": "tool.sh", "thé.md": "café.md"})
        self.assertEqual({path: f["status"] for path, f in self.files["c6"].items()}, {
            "copy.txt": "A", "moved.txt": "R", "pic2.bin": "R", "src/new name.py": "R", "start.sh": "R", "thé.md": "R"})
        for sid in ("c1", "c3", "c5", "c7"):  # the old paths are files only of the commit that adds them
            self.assertEqual({f["old_path"] for f in self.files[sid].values()}, {None}, sid)
        self.assertEqual(self.files["c6"]["moved.txt"]["summary"], "no other changes")
        self.assertEqual(self.files["c6"]["start.sh"]["summary"], "mode 100644 → 100755")

    def test_a_renamed_file_starts_from_the_text_at_its_old_path(self):
        file = self.files["c6"]["src/new name.py"]
        self.assertEqual(list(file["start"]), ["text"])
        self.assertEqual(self.data["texts"][file["start"]["text"]], self.text_at("c5", "lib/old name.py"))
        self.assertEqual(file["parts"], [{"at": 19, "del": 1, "add": ["    return 70\n"]}])
        self.assertEqual("".join(review_page.rebuild(self.data, "c6", "src/new name.py")), self.text_at("c6", "src/new name.py"))
        self.assertEqual("".join(review_page.rebuild(self.data, "c6", "src/new name.py", 3)), self.text_at("c5", "lib/old name.py"),
                         "before its step, the file has the text at the old path")
        self.assertIsNone(self.files["c6"]["moved.txt"]["start"])  # a summary file has no text

    def test_the_next_commit_starts_from_the_renamed_file(self):
        self.assertEqual(self.files["c7"]["src/new name.py"]["start"], {"after": "c6"})
        self.assertEqual("".join(review_page.rebuild(self.data, "c7", "src/new name.py")), self.text_at("c7", "src/new name.py"))

    def test_the_stat_of_the_commit_has_the_new_paths(self):
        c6 = next(s for s in self.data["sections"] if s["id"] == "c6")
        self.assertEqual(c6["commit"]["stat"], [
            ["copy.txt", 30, 0, None], ["moved.txt", 0, 0, "no other changes"], ["pic2.bin", 0, 0, "no other changes"],
            ["src/new name.py", 1, 1, None], ["start.sh", 0, 0, "mode 100644 → 100755"], ["thé.md", 1, 1, None]])
        self.assertEqual([step["file"] for step in c6["steps"]], [row[0] for row in c6["commit"]["stat"]])


class PathHistoryTest(unittest.TestCase):
    """The page data when a commit gives a file a path that an earlier section changed or removed
    (fixture.make_path_history_page)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.shas, self.folder, self.page = fixture.make_path_history_page(os.path.realpath(self._tmp.name))
        self.repo = self.shas["repo"]
        self.data = read_data(self.page)[1]

    def test_each_file_has_the_texts_of_git_before_and_after_its_commit(self):
        for section in self.data["sections"][4:]:
            sid, sha = section["id"], section["sha"]
            for path, file in section["files"].items():
                with self.subTest(sid + " " + path):
                    before = blob_at(self.repo, sha + "^", file["old_path"] or path) or b""
                    after = blob_at(self.repo, sha, path) or b""
                    self.assertEqual("".join(review_page.rebuild(self.data, sid, path, 0)), before.decode("utf-8"))
                    self.assertEqual("".join(review_page.rebuild(self.data, sid, path)), after.decode("utf-8"))

    def test_a_file_starts_after_an_earlier_section_only_at_the_same_path_and_text(self):
        def start(file):
            return file["start"] and ("after " + file["start"]["after"] if "after" in file["start"] else "a text")

        found = {s["id"]: {path: (file["old_path"], start(file)) for path, file in s["files"].items()}
                 for s in self.data["sections"][5:]}
        self.assertEqual(found, {
            "c6": {"first.py": (None, "after c5")},
            "c7": {"lib/second.py": ("first.py", "a text")},
            "c8": {"lib/second.py": (None, "after c7")},
            "c9": {"first.py": ("lib/second.py", "a text")},  # not after c6, which changed a file at this path
            "c10": {"first.py": (None, "after c9")},
            "c11": {"gone.py": (None, "after c5")},
            "c12": {"gone.py": ("other.py", "a text")},  # not after c11, which removed the file at this path
            "c13": {"gone.py": (None, "after c12")}})
        texts = self.data["texts"]
        self.assertEqual(texts[self.data["sections"][8]["files"]["first.py"]["start"]["text"]],
                         blob_at(self.repo, self.shas["c8"], "lib/second.py").decode("utf-8"))
        self.assertEqual(texts[self.data["sections"][11]["files"]["gone.py"]["start"]["text"]],
                         blob_at(self.repo, self.shas["c11"], "other.py").decode("utf-8"))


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
            "c1.s1": {"thread": [{"version": 1, "answer": "pick", "option": 2, "hash": "1"}],
                      "applied": {"version": 2, "option": 2, "head": "h", "commit": "aaa"}},
            "c1": {"thread": [{"version": 1, "answer": "pick", "option": 1, "hash": "1", "item_hash": "0"}],
                   "applied": {"version": 2, "commit": "aaa"}},
            "q": {"thread": [{"version": 1, "answer": "pick", "option": 1, "hash": "1"}]},
            "c1.s2": {"thread": [{"version": 1, "answer": "pick", "option": 1, "hash": "1", "item_hash": "1"}]},
            "c1.s3": {"thread": [{"version": 1, "answer": "pick", "option": 1, "hash": "1", "item_hash": "0"}]},
            "branch": {"thread": [{"version": 1, "answer": "pick", "option": 1, "hash": "1", "item_hash": "0"}]},
        }}
        got = review_page.states(review, {i: "1" for i in ("a", "b", "c1.s1", "c1", "q", "r", "c1.s2", "c1.s3", "branch")})
        self.assertEqual(got["a"], ("changed", "Changed since you approved: look again"))
        self.assertEqual(got["b"], ("approved", "Approved: you picked this code"))
        self.assertEqual(got["c1.s1"], ("approved", "Approved: option 2 (in c1)"))  # a pick from before m2: no item_hash
        self.assertEqual(got["q"], ("approved", "Approved: option 1"))
        self.assertEqual(got["r"], ("open", "Open"))
        # m2: the pick of a step approves the code of the step when the user picked. The pick of a commit message or
        # a branch name stays: reword changes the message or the name, and thus the hash of the item.
        self.assertEqual(got["c1.s2"], ("approved", "Approved: option 1"))
        self.assertEqual(got["c1.s3"], ("changed", "Changed since you approved: look again"))
        self.assertEqual(got["c1"], ("approved", "Approved: option 1"))  # a commit item is not "in" its own commit
        self.assertEqual(got["branch"], ("approved", "Approved: option 1"))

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

    def test_the_build_token(self):
        # The token of a build: from the hashes of the items, and of their options (none in version 1) (R16).
        page = review_file.load(self.folder)["pages"]["1"]
        self.assertRegex(page["build"], r"^[0-9a-f]{8}$")
        self.assertEqual(page["build"], content_hash({"hashes": page["hashes"], "options": {}})[:8])
        self.assertEqual(self.data["build"], page["build"])
        review_page.build(self.folder)
        self.assertEqual(review_file.load(self.folder)["pages"]["1"], page, "a build with no change keeps the token")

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

    def test_the_page_has_prism(self):
        with open(PRISM_JS, encoding="utf-8") as f:
            code = f.read()
        self.assertIn("\\", code)  # the code has backslashes, and the page must keep each of them
        self.assertIn('<script id="prism" data-manual>' + code + "</script>", self.html)
        self.assertIn("Copyright (c) 2012 Lea Verou", self.html)
        self.assertLess(self.html.index('id="review"'), self.html.index('id="prism"'))

    def test_prism_code_refuses_a_script_tag(self):
        for n, code in enumerate(('x="</script>"', 'x="<SCRIPT>"', 'x="</Script "')):
            with self.subTest(code):
                path = os.path.join(self.tmp, "prism-%d.js" % n)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(code)
                with self.assertRaises(ReviewError) as cm:
                    review_page.prism_code(path)
                self.assertEqual(str(cm.exception), "assets/prism.js has <script or </script. Make it again with make_prism.py.")

    def test_build_with_a_bad_prism_writes_no_page(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        _, folder = fixture.make_review(os.path.realpath(tmp.name))
        bad = os.path.join(tmp.name, "prism.js")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("var Prism = '<script>';")
        with mock.patch.object(review_page, "PRISM", bad), self.assertRaises(ReviewError):
            review_page.build(folder)
        self.assertFalse(os.path.exists(os.path.join(folder, "review.html")))


class OptionsTest(PageCase):
    """The options of version 2 of the fixture (`fixture.with_options`) in the page data."""

    def setUp(self):
        super().setUp()
        self.html, self.data = read_data(fixture.with_options(self.folder))
        self.review = review_file.load(self.folder)
        self.head = blob_at(self.repo, self.shas["c4"], "app.py").decode("utf-8")

    def items(self, data):
        return {item["id"]: item for item in review_page.items_of(data)}

    def written(self, item_id):
        """The options as Claude wrote them in the review file."""
        return self.review["items"][item_id]["thread"][-1]["options"]

    def test_options_in_the_page_data(self):
        self.assertEqual("".join(review_page.rebuild_option(self.data, "c1.s1", 1, 1)),
                         self.head.replace("    return 100\n", "    return 1000\n"))
        options = self.items(self.data)["c1.s1"]["options"]
        self.assertEqual(options[1]["steps"][1]["start"], {"prev": True})
        self.assertEqual([(o["n"], o["text"], o["hash"]) for o in options],
                         [(n, o["text"], content_hash(o)) for n, o in enumerate(self.written("c1.s1"), 1)])
        self.assertEqual(options[0]["steps"], [{"file": "app.py", "text": "Make f1 return 1000.", "start": {"after": "c4"},
                                                "parts": [{"at": 1, "del": 1, "add": ["    return 1000\n"]}], "summary": None}])
        self.assertEqual(options[1]["steps"][0]["parts"], [{"at": 0, "del": 0, "add": ["ONE = 100\n", "\n", "\n"]}])
        for item_id in ("c1", "branch"):
            self.assertEqual(self.items(self.data)[item_id]["options"],
                             [{"n": n, "text": o["text"], "hash": content_hash(o)} for n, o in enumerate(self.written(item_id), 1)])
        self.assertIsNone(self.items(self.data)["c1.s2"]["options"])

    def test_the_build_token_holds_the_options(self):
        page = self.review["pages"]["2"]
        options = {i: [o["hash"] for o in item["options"]] for i, item in self.items(self.data).items() if item["options"]}
        self.assertEqual(sorted(options), ["branch", "c1", "c1.s1"])
        self.assertEqual(page["build"], content_hash({"hashes": page["hashes"], "options": options})[:8])
        self.assertEqual(self.data["build"], page["build"])
        self.written("c1.s1")[1]["text"] = "Add the constant ONE."
        review_file.save(self.folder, self.review)
        review_page.build(self.folder)
        self.assertNotEqual(review_file.load(self.folder)["pages"]["2"]["build"], page["build"], "another option, another token")

    def test_the_starts_of_option_steps(self):
        # An option step starts at the last section that touches its file when that rebuild equals the head, after the
        # previous step of the option on the same file, from a text, or (a new file) from nothing.
        self.written("c1.s1")[0]["steps"] += [
            {"file": "run.sh", "text": "Stop on errors.", "edits": [{"old": "echo hi\n", "new": "set -e\necho hi\n"}]},  # c3: mode only
            {"file": "page.html", "text": "Add a title.", "edits": [{"old": "<body>\n", "new": "<body>\n<h1>Hi</h1>\n"}]},
            {"file": "notes.md", "text": "Add notes.", "new": "# Notes\n"},
            {"file": "notes.md", "text": "Add a line.", "edits": [{"old": "# Notes\n", "new": "# Notes\n\nOne.\n"}]},
            {"file": "app.py", "text": "Return 1001.", "edits": [{"old": "    return 1000\n", "new": "    return 1001\n"}]}]
        files = review_file.section_files(self.review, self.repo)
        self.assertEqual(review_file.check(self.review, files, self.repo), ([], []))
        data = review_page.page_data(self.review, files, self.repo)
        option = self.items(data)["c1.s1"]["options"][0]
        starts = [s["start"] for s in option["steps"]]
        self.assertEqual(starts[1:], [{"text": starts[1]["text"]}, {"after": "c3"}, None, {"prev": True}, {"prev": True}])
        self.assertEqual(data["texts"][starts[1]["text"]], "echo hi\n")
        steps = option_steps(self.repo, self.shas["c4"], self.written("c1.s1")[0])
        for k, (path, _, after) in enumerate(steps, 1):
            with self.subTest(k=k):
                self.assertEqual("".join(review_page.rebuild_option(data, "c1.s1", 1, k)), after)


if __name__ == "__main__":
    unittest.main()
