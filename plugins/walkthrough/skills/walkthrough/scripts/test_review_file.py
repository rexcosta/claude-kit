"""Tests of review_file.py, on the test repository of fixture.py. They use a fake `gh` and no network.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import copy
import datetime
import json
import os
import re
import tempfile
import unittest
from unittest import mock

import fixture
import review_file
from review_diff import diff_parts, lines
from review_git import NOT_COMPARED, FileDiff, GitError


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
        self.assertEqual((review["format"], review["kind"], review["version"], review["name"]), (3, "branch", 1, "fixture"))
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

    def test_start_refuses_a_bad_name(self):
        # m10: the name is a folder name and the first word of the answers: no space, "/", "\", or "..", and not empty.
        # "." would make the folder of all the reviews the folder of this review.
        for name in ("my review", "a/b", "a\\b", "..", "x..y", "", "tab\there", ".", ".hidden"):
            with self.subTest(name=name):
                with self.assertRaisesRegex(review_file.ReviewError, "is not a name for a review"):
                    review_file.start(self.repo, branch="feature", name=name)
        self.assertEqual(self.reviews(), [])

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


class TestLoad(FixtureCase):
    """load takes only a review file with the values that the scripts write. The hashes, the branch name, and the PR
    number go into commands of git and gh, where a value that starts with "-" is an option: `--output=FILE` as a hash
    made the commands write into FILE."""

    def setUp(self):
        super().setUp()
        self.folder = review_file.start(self.repo, branch="feature", name="fixture")
        self.review = review_file.load(self.folder)

    def loaded(self, change):
        """Load a copy of the review file after `change`, from a second review folder."""
        review = copy.deepcopy(self.review)
        change(review)
        folder = os.path.join(os.path.dirname(self.folder), "changed")
        os.makedirs(folder, exist_ok=True)
        review_file.save(folder, review)
        return review_file.load(folder)

    def refuses(self, changes, why):
        for name, change in changes.items():
            with self.subTest(name):
                with self.assertRaises(review_file.ReviewError) as caught:
                    self.loaded(change)
                self.assertRegex(str(caught.exception), r"review\.json is not a review file of this skill: %s\.$" % why)

    def test_load_takes_the_file_of_start(self):
        self.assertEqual(self.loaded(lambda review: None), self.review)
        self.assertEqual(self.loaded(lambda review: review["branch"].update(pr=7))["branch"]["pr"], 7)

    def test_load_takes_the_hashes_of_a_sha256_repository(self):
        long = "0123456789abcdef" * 4
        review = self.loaded(lambda review: (review["branch"].update(base=long, head=long), review["sections"][0].update(commit=long)))
        self.assertEqual(review["branch"]["base"], long)

    def test_load_refuses_a_hash_that_is_not_a_full_commit_hash(self):
        option = "--output=" + os.path.join(self.tmp, "victim.txt")
        head = self.review["branch"]["head"]
        for value in (option, head[:7], "HEAD", head.upper(), head + "\n", " " + head, "", None, 7):
            self.refuses({"branch.base %r" % (value,): lambda r, v=value: r["branch"].update(base=v)},
                         "branch.base is not a full commit hash")
            self.refuses({"branch.head %r" % (value,): lambda r, v=value: r["branch"].update(head=v)},
                         "branch.head is not a full commit hash")
            self.refuses({"commit %r" % (value,): lambda r, v=value: r["sections"][1].update(commit=v)},
                         "the commit of c2 is not a full commit hash")
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "victim.txt")))

    def test_load_refuses_other_values_that_go_into_commands(self):
        self.refuses({"name %r" % (value,): lambda r, v=value: r["branch"].update(name=v) for value in ("-D", "--force", "", None, 5)},
                     "branch.name is not a branch name")
        self.refuses({"pr %r" % (value,): lambda r, v=value: r["branch"].update(pr=v) for value in ("--web", "12", 0, -1, True, 1.5)},
                     "branch.pr is not the number of a PR")

    def test_load_takes_the_formats_1_to_3(self):
        # Format 1 is a review of version 0.1.7 or earlier, and format 2 is a review of the versions 0.1.8 to 0.1.11.
        # The user can continue these reviews.
        self.assertEqual(self.review["format"], 3)
        for number in (1, 2):
            self.assertEqual(self.loaded(lambda review, n=number: review.update(format=n))["format"], number)

    def test_load_refuses_a_format_that_this_version_does_not_read(self):
        # A review of a subsequent version can have files and parts with different rules. True is 1 in Python.
        self.refuses({"format %r" % (value,): lambda r, v=value: r.update(format=v) for value in (4, 0, -1, "2", True, 2.0, None)},
                     "its format is not a number from 1 to 3")
        self.refuses({"no format": lambda r: r.pop("format")}, "its format is not a number from 1 to 3")

    def test_load_refuses_a_file_without_the_parts_of_a_review(self):
        for name, value in (("a list", []), ("a list with a review in it", [self.review]), ("a text", "review"), ("null", None)):
            with self.subTest(name):  # the file is not an object
                folder = os.path.join(os.path.dirname(self.folder), "not-an-object")
                os.makedirs(folder, exist_ok=True)
                with open(os.path.join(folder, "review.json"), "w", encoding="utf-8") as f:
                    json.dump(value, f)
                with self.assertRaisesRegex(review_file.ReviewError,
                                            r"review\.json is not a review file of this skill: it has no branch\.$"):
                    review_file.load(folder)
        self.refuses({"an empty object": lambda r: r.clear()}, "it has no branch")
        self.refuses({"no branch": lambda r: r.pop("branch"), "branch is a text": lambda r: r.update(branch="feature")},
                     "it has no branch")
        self.refuses({"no sections": lambda r: r.pop("sections"), "sections is an object": lambda r: r.update(sections={})},
                     "it has no sections")
        self.refuses({"a section is a text": lambda r: r["sections"].insert(0, "c1"),
                      "an ID that is not c<k>": lambda r: r["sections"][0].update(id="--output=x"),
                      "no ID": lambda r: r["sections"][0].pop("id")}, "section 1 has no ID c<k>")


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
                     "  test_app.py (A, 1 part)", "    p1 at line 1: -0 +60 (lines 1-60 after)",
                     "      60 + def test_60(): assert f(1) == 60",
                     "    p1 at line 5: -0 +1 (line 5 after)",
                     "       1 + <script>alert(\"x\")</script></script><!--"):
            self.assertIn(line, out)
        out = self._listing(["c3"]).split("\n")
        for line in ("  logo.png (M, 1 part, binary, 16 bytes → 20 bytes)", "    p1 (no lines)",
                     "    p1 at line 1: -3 +0", "         - x",
                     "  run.sh (M, 1 part, mode 100644 → 100755)"):  # a change of only the mode gives the mode one time
            self.assertIn(line, out)

    def test_a_file_with_new_text_and_a_new_mode_gives_the_two(self):
        text = FileDiff("run.sh", "M", "echo hi\n", "echo ho\n", tuple(diff_parts("echo hi\n", "echo ho\n")), None,
                        "100644 → 100755")
        self.files["c1"] = {"run.sh": text}
        self.assertIn("  run.sh (M, 1 part, mode 100644 → 100755)", self._listing(["c1"]).split("\n"))

    def test_the_lines_of_the_parts_after_the_commit(self):
        # S2: each part gives the lines of its added lines in the file after the commit. Parts before it move them.
        old = "".join("%d\n" % i for i in range(1, 11))
        new = old.replace("2\n", "two\n", 1).replace("4\n", "4\n4a\n4b\n", 1).replace("8\n", "", 1).replace("10\n", "ten\n")
        self.files["c1"] = {"ten.txt": FileDiff("ten.txt", "M", old, new, tuple(diff_parts(old, new)), None, None)}
        self.assertEqual([line for line in self._listing(["c1"]).split("\n") if line.startswith("    p")], [
            "    p1 at line 2: -1 +1 (line 2 after)",
            "    p2 at line 5: -0 +2 (lines 5-6 after)",
            "    p3 at line 8: -1 +0",
            "    p4 at line 10: -1 +1 (line 11 after)"])

    def test_the_lines_after_are_the_added_lines(self):
        # S2: in each file of the fixture, the lines after are the added lines of the part (git show COMMIT:PATH).
        checked = 0
        for sid in ("c1", "c2", "c3", "c4"):
            path = None
            for line in self._listing([sid]).split("\n"):
                if line.startswith("  ") and not line.startswith("   "):
                    path = line[2:].rsplit(" (", 1)[0]
                found = re.fullmatch(r"    p(\d+) at line \d+: -\d+ \+(\d+)(?: \(lines? (\d+)(?:-(\d+))? after\))?(?: in: .+)?", line)
                if found and int(found.group(2)):
                    f = self.files[sid][path]
                    first, last = int(found.group(3)), int(found.group(4) or found.group(3))
                    self.assertEqual(tuple(lines(f.new)[first - 1:last]), f.parts[int(found.group(1)) - 1].new, line)
                    checked += 1
        self.assertEqual(checked, 10)

    def test_the_line_that_a_part_is_in(self):
        # A part gives the nearest line above it with less indentation: the function or the block of the part.
        out = self._listing(["c1", "c4"]).split("\n")
        self.assertIn("    p1 at line 2: -1 +1 (line 2 after) in: def f1():", out)
        self.assertIn("    p2 at line 40: -0 +3 (lines 40-42 after)", out)  # a new function at the top level
        self.assertIn("    p1 at line 38: -1 +1 (line 38 after) in: def f13():", out)
        old = "class A:\n    def f(self):\n        x = 1\n\n        return x\n\n    def g(self):\n        return 2\n"
        new = old.replace("        return x\n", "        return x + 1\n").replace("    def g(self):\n        return 2\n", "")
        self.files["c1"] = {"a.py": FileDiff("a.py", "M", old, new, tuple(diff_parts(old, new)), None, None)}
        self.assertEqual([line for line in self._listing(["c1"]).split("\n") if line.startswith("    p")], [
            "    p1 at line 5: -1 +1 (line 5 after) in: def f(self):",   # an empty line above the part does not count
            "    p2 at line 7: -2 +0 in: class A:"])                      # removed lines: the line above the place
        doc = "# Title\n\nText.\n\n## Use\n\nOne.\n"
        more = doc.replace("One.\n", "One.\nTwo.\n\n## More\n\nThree.\n")
        self.files["c1"] = {"README.md": FileDiff("README.md", "M", doc, more, tuple(diff_parts(doc, more)), None, None),
                            "notes.txt": FileDiff("notes.txt", "M", doc, more, tuple(diff_parts(doc, more)), None, None)}
        parts = [line for line in self._listing(["c1"]).split("\n") if line.startswith("    p")]
        self.assertEqual(parts, ["    p1 at line 8: -0 +5 (lines 8-12 after) in: ## Use",  # Markdown: the heading above
                                 "    p1 at line 8: -0 +5 (lines 8-12 after)"])            # other text: no line
        own = doc + "\n## More\n\nThree.\n"
        self.files["c1"] = {"README.md": FileDiff("README.md", "M", doc, own, tuple(diff_parts(doc, own)), None, None)}
        parts = [line for line in self._listing(["c1"]).split("\n") if line.startswith("    p")]
        self.assertEqual(parts, ["    p1 at line 8: -0 +4 (lines 8-11 after)"])  # the part starts a section of its own

    def test_no_ids_lists_only_sections_without_steps(self):
        self.review["sections"][1]["steps"] = []
        out = review_file.parts_listing(self.review, self.files, self.commits)
        self.assertIn("c2 ", out)
        self.assertNotIn("c1 ", out)

    def test_no_ids_when_all_the_sections_have_steps(self):
        self.assertEqual(review_file.parts_listing(self.review, self.files, self.commits),
                         "All the sections have steps.\n")
        self.assertTrue(self._listing(["c4"]).startswith("c4 "))


class TestRenamedFiles(FixtureCase):
    """A review with format 2 shows a file that a commit gives a new path as one file, with the changes from the text
    at its old path. A review with format 1, of version 0.1.7 or earlier, shows it as that version did: the old path
    with all its lines removed, and the new path with all its lines added."""

    def setUp(self):
        super().setUp()
        fixture.add_rename_base(self.repo)  # c5
        fixture.add_renames(self.repo)      # c6
        self.folder = review_file.start(self.repo, branch="feature", name="renames")
        self.review = review_file.load(self.folder)
        self.files = review_file.section_files(self.review, self.repo)
        self.commits = review_file.section_commits(self.review, self.repo)

    def cut_c6(self, files):
        """One step for each file of c6, in the sequence of the sorted paths."""
        steps = [{"id": "c6.s%d" % n, "file": path, "parts": ["p1"], "text": "Step %d." % n}
                 for n, path in enumerate(sorted(files["c6"]), 1)]
        self.review["sections"][5].update(steps=steps, next=len(steps) + 1)
        return {step["file"]: step["id"] for step in steps}

    def test_a_review_of_format_2_or_3_has_the_renamed_files(self):
        self.assertEqual(self.review["format"], 3)
        self.review["format"] = 2
        self.assertEqual(review_file.section_files(self.review, self.repo), self.files)
        self.assertEqual({path: f.old_path for path, f in self.files["c6"].items()}, {
            "copy.txt": None, "moved.txt": "same.txt", "pic2.bin": "pic.bin", "src/new name.py": "lib/old name.py",
            "start.sh": "tool.sh", "thé.md": "café.md"})
        self.cut_c6(self.files)
        self.assertEqual(review_file.check_cut(self.review, self.files, only=["c6"]), ([], []))

    def test_a_review_of_format_1_has_the_files_of_version_0_1_7(self):
        self.review["format"] = 1
        files = review_file.section_files(self.review, self.repo)
        self.assertEqual({path: (f.status, f.old_path) for path, f in files["c6"].items()}, {
            "café.md": ("D", None), "lib/old name.py": ("D", None), "pic.bin": ("D", None), "same.txt": ("D", None),
            "tool.sh": ("D", None), "copy.txt": ("A", None), "moved.txt": ("A", None), "pic2.bin": ("A", None),
            "src/new name.py": ("A", None), "start.sh": ("A", None), "thé.md": ("A", None)})
        # The steps that version 0.1.7 took for these files have no error, and their hashes are those of that version.
        ids = self.cut_c6(files)
        self.assertEqual(review_file.check_cut(self.review, files, only=["c6"])[0], [])
        hashes = review_file.hashes(self.review, files, self.commits)
        new = files["c6"]["src/new name.py"]
        self.assertEqual(len(new.parts[0].new), 87)
        self.assertEqual(hashes[ids["src/new name.py"]], review_file.content_hash({
            "file": "src/new name.py", "pieces": [[0, [], list(new.parts[0].new)]], "summary": None}))
        old = files["c6"]["lib/old name.py"]
        self.assertEqual(hashes[ids["lib/old name.py"]], review_file.content_hash({
            "file": "lib/old name.py", "pieces": [[0, list(old.parts[0].old), []]], "summary": None}))

    # The hashes that the scripts of the tag walkthrough--v0.1.7 gave for the commit item of c6, and for one step for
    # each of its files (the steps of `cut_c6`). An approval of a review of that version stays only while the scripts
    # give the same hash. If `add_rename_base` or `add_renames` of the fixture changes, get these values again with
    # the scripts of that tag.
    HASHES_OF_0_1_7 = {
        "c6": "d4cf107b6d0450d8", "café.md": "6961bdcfc3265ac3", "copy.txt": "f073ace99d65b570",
        "lib/old name.py": "dc156ad1dd05701c", "moved.txt": "6752d090a93fc0f5", "pic.bin": "d887aec4b4cae110",
        "pic2.bin": "477770981a0d0a46", "same.txt": "3d8786b20f23dbb4", "src/new name.py": "3e7ec2e3407f1fe2",
        "start.sh": "0ca27349db6ca0e9", "thé.md": "cbd9bc8f016bcddf", "tool.sh": "3d6effbfd4cbd738"}
    # The same for the tag walkthrough--v0.1.8, the first version with format 2: the steps of the files of c6 that
    # have a new path. The hashes of copy.txt and of the commit item are those of version 0.1.7.
    HASHES_OF_0_1_8 = {
        "moved.txt": "b3bdc9fe2635e045", "pic2.bin": "b56dffbe3e2247c8", "src/new name.py": "d545f6bf7ef35a12",
        "start.sh": "eaf2fcb2cefd40e9", "thé.md": "5adee26e982293ee"}

    def test_a_review_of_format_1_has_the_hashes_of_version_0_1_7(self):
        self.review["format"] = 1
        files = review_file.section_files(self.review, self.repo)
        ids = self.cut_c6(files)
        hashes = review_file.hashes(self.review, files, self.commits)
        self.assertEqual(dict({path: hashes[step] for path, step in ids.items()}, c6=hashes["c6"]), self.HASHES_OF_0_1_7)

    def test_the_parts_listing_of_renamed_files(self):
        out = review_file.parts_listing(self.review, self.files, self.commits, ["c6"]).split("\n")
        for line in ("  src/new name.py (R from lib/old name.py, 1 part)",
                     "    p1 at line 20: -1 +1 (line 20 after) in: def g7():",
                     "         -     return 7",
                     "       1 +     return 70",
                     "  moved.txt (R from same.txt, 1 part, no other changes)",
                     "  start.sh (R from tool.sh, 1 part, mode 100644 → 100755)",
                     "  copy.txt (A, 1 part)"):
            self.assertIn(line, out)
        self.assertEqual(out.count("    p1 (no lines)"), 3)  # moved.txt, pic2.bin, and start.sh

    def test_the_hash_of_a_step_of_a_renamed_file_has_the_old_path(self):
        ids = self.cut_c6(self.files)
        hashes = review_file.hashes(self.review, self.files, self.commits)
        self.assertEqual(hashes[ids["src/new name.py"]], review_file.content_hash({
            "file": "src/new name.py", "pieces": [[19, ["    return 7\n"], ["    return 70\n"]]], "summary": None,
            "old_path": "lib/old name.py"}))
        self.assertEqual(hashes[ids["moved.txt"]], review_file.content_hash({
            "file": "moved.txt", "pieces": [[0, [], []]], "summary": "no other changes", "old_path": "same.txt"}))
        # A file that is not renamed has the hash value of version 0.1.7. Thus, the approvals of that version stay.
        copy_ = self.files["c6"]["copy.txt"]
        self.assertEqual(hashes[ids["copy.txt"]], review_file.content_hash({
            "file": "copy.txt", "pieces": [[0, [], list(copy_.parts[0].new)]], "summary": None}))

    def test_a_review_of_format_2_has_the_hashes_of_version_0_1_8(self):
        ids = self.cut_c6(self.files)
        hashes = review_file.hashes(self.review, self.files, self.commits)
        same = {key: self.HASHES_OF_0_1_7[key] for key in ("copy.txt", "c6")}  # no new path: as in version 0.1.7
        self.assertEqual(dict({path: hashes[step] for path, step in ids.items()}, c6=hashes["c6"]),
                         dict(self.HASHES_OF_0_1_8, **same))

    def test_the_old_path_is_not_a_file_of_the_commit(self):
        self.review["sections"][5]["steps"] = [{"file": "lib/old name.py", "parts": ["p1"], "text": "Step 1."}]
        errors = review_file.check_cut(self.review, self.files, only=["c6"])[0]
        self.assertIn("c6.step1: the commit of c6 does not change lib/old name.py", errors)


class TestGeneratedFilesOfAReview(FixtureCase):
    """A review with format 3 gets its generated files from the `.gitattributes` files of its base. A review with
    format 1 or 2 continues with the names only, as the versions that wrote it."""

    BY_NAME = {"yarn.lock", "kept/yarn.lock", "package-lock.json"}

    def setUp(self):
        super().setUp()
        self.before, self.commit = fixture.add_generated(self.repo)

    def generated(self, review, section):
        files = review_file.section_files(review, self.repo)[section]
        return {path for path, f in files.items() if (f.summary or "").startswith("generated file")}

    def test_format_3_uses_the_attributes_of_the_base_of_the_review(self):
        review = review_file.load(review_file.start(self.repo, branch="feature", base=self.before, name="generated"))
        self.assertEqual(self.generated(review, "c1"), {
            "app.min.js", "sp ace.min.js", "café.min.js", "second.min.js", "new.min.js", "vendor/lib.py", "gen/data.py",
            "yarn.lock"})

    def test_formats_1_and_2_use_only_the_names(self):
        review = review_file.load(review_file.start(self.repo, branch="feature", base=self.before, name="generated"))
        for number in (1, 2):
            review["format"] = number
            self.assertEqual(self.generated(review, "c1"), self.BY_NAME, number)

    def test_the_commits_of_the_review_give_no_attributes(self):
        # The base of this review is the commit before the two commits of `add_generated`. Thus, the `.gitattributes`
        # files are from a commit of the review, and they do not hide a file of the review from the user.
        review = review_file.load(review_file.start(self.repo, branch="feature", name="all"))
        self.assertEqual([section["commit"] for section in review["sections"][-2:]], [self.before, self.commit])
        self.assertEqual(self.generated(review, "c6"), self.BY_NAME)
        self.assertEqual(self.generated(review, "c5"), {"yarn.lock", "kept/yarn.lock"})  # by their names


class TestMovedLinksOfAReview(FixtureCase):
    def test_only_a_review_with_format_3_tells_that_a_moved_link_has_no_other_changes(self):
        # The summary is a part of the hash of a step. Thus, a review with format 1 or 2 keeps the summary of its
        # version, and the approvals of its steps stay.
        before, _ = fixture.add_moved_links(self.repo)
        review = review_file.load(review_file.start(self.repo, branch="feature", base=before, name="links"))

        def summaries():
            files = review_file.section_files(review, self.repo)["c1"]
            return files["links/link2"].summary, files["modules/module2"].summary

        module = self.r["c4"][:7]
        self.assertEqual(summaries(), ("symbolic link, no other changes", "submodule %s, no other changes" % module))
        review["format"] = 2
        self.assertEqual(summaries(), ("symbolic link", "submodule %s → %s" % (module, module)))


class TestNotesOfGit(FixtureCase):
    """git gives a warning, and no error, for a commit that adds and removes too many files. `parts`, `check`, and
    `build` show it, because the files of that commit are different from the files of a commit below the limit."""

    def setUp(self):
        super().setUp()
        before, _ = fixture.add_half_changed(self.repo)
        fixture._write(self.repo, "later.txt", b"later\n")
        fixture._commit(self.repo, "Add a file after the files with a new path")
        self.folder = review_file.start(self.repo, branch="feature", base=before, name="many")
        self.review = review_file.load(self.folder)
        self.commits = review_file.section_commits(self.review, self.repo)

    def files(self, limit):
        notes = {}
        with mock.patch("review_git.FIND_RENAMES", ("--find-renames=50%", limit)):
            return review_file.section_files(self.review, self.repo, notes), notes

    def test_the_note_is_for_the_section_of_the_commit(self):
        files, notes = self.files("-l1")
        self.assertEqual(notes, {"c1": [NOT_COMPARED]})
        self.assertEqual(sorted(files["c1"]), ["least.txt", "least2.txt", "most.txt", "most2.txt"])
        self.assertEqual(self.files("-l1000")[1], {})
        with mock.patch("review_git.FIND_RENAMES", ("--find-renames=50%", "-l1")):
            self.assertEqual(review_file.section_files(self.review, self.repo), files)  # the notes are optional

    def test_parts_shows_the_note_below_the_line_of_the_section(self):
        files, notes = self.files("-l1")
        listing = review_file.parts_listing(self.review, files, self.commits, notes=notes)
        subject = "Give a new path to two files with many different lines"
        self.assertIn("c1 %s %s\n  note: %s\n  least.txt (D, 1 part)\n" % (self.review["sections"][0]["commit"][:7], subject, NOT_COMPARED),
                      listing)
        self.assertEqual(listing.count("note: "), 1)
        self.assertNotIn("note: ", review_file.parts_listing(self.review, files, self.commits))

    def test_check_gives_the_note_as_a_warning(self):
        files, notes = self.files("-l1")
        for section in self.review["sections"]:
            paths = sorted(files[section["id"]])
            section["steps"] = [{"id": "%s.s%d" % (section["id"], n), "file": path, "parts": ["p1"], "text": "Step."}
                                for n, path in enumerate(paths, 1)]
            section["next"] = len(paths) + 1
        self.assertEqual(review_file.check(self.review, files, self.repo, notes), ([], ["c1: " + NOT_COMPARED]))
        self.assertEqual(review_file.check(self.review, files, self.repo), ([], []))


class TestCheck(FixtureCase):
    def setUp(self):
        super().setUp()
        _, self.folder = fixture.make_review(self.tmp, self.r)
        self.review = review_file.load(self.folder)
        self.files = review_file.section_files(self.review, self.repo)

    def section(self, sid):
        return {s["id"]: s for s in self.review["sections"]}[sid]

    def check(self):
        return review_file.check(self.review, self.files, self.repo)

    def set_parts(self, step_id, parts):
        for s in self.review["sections"]:
            for step in s["steps"]:
                if step["id"] == step_id:
                    step["parts"] = parts

    def assertError(self, text):
        errors, _ = self.check()
        self.assertIn(text, errors)

    def test_the_fixture_cut_has_no_errors(self):
        self.assertEqual(self.check(), ([], []))

    def test_a_part_in_two_steps_and_a_part_in_no_step(self):
        self.set_parts("c1.s2", ["p1"])
        errors, _ = self.check()
        self.assertIn("c1: p1 of app.py is in c1.s1 and c1.s2", errors)
        self.assertIn("c1: p2 of app.py is in no step", errors)

    def test_pieces_that_do_not_cover_a_part(self):
        self.set_parts("c2.s1", ["p1:1-30"])
        self.set_parts("c2.s2", ["p1:32-60"])
        errors, _ = self.check()
        self.assertIn("c2: added lines 31-31 of p1 of test_app.py are in no step", errors)
        self.set_parts("c2.s2", ["p1:30-60"])
        errors, _ = self.check()
        self.assertIn("c2: line 30 of p1 of test_app.py is in c2.s1 and c2.s2", errors)
        self.set_parts("c2.s1", ["p1:31-60"])
        self.set_parts("c2.s2", ["p1:1-30"])
        errors, _ = self.check()
        self.assertTrue(any("not in the order of the steps" in e for e in errors), errors)

    def test_bad_refs_and_parts_without_added_lines(self):
        self.set_parts("c1.s1", ["p9"])
        self.assertError('c1.s1: "p9" is not a part of app.py')
        self.set_parts("c1.s1", ["p1:1-5"])
        self.assertError('c1.s1: "p1:1-5" is not a part of app.py')
        self.set_parts("c1.s1", ["x"])
        self.assertError('c1.s1: "x" is not a part of app.py')
        self.set_parts("c1.s1", ["p1"])
        self.section("c3")["steps"][5]["parts"] = ["p1:1-1"]   # old.txt is removed: no added lines
        self.assertError("c3.s6: p1 of old.txt has no added lines; take it whole")

    def test_no_text_no_parts_no_steps(self):
        self.section("c1")["steps"][0]["text"] = ""
        self.section("c1")["steps"][1]["parts"] = []
        self.section("c4")["steps"] = []
        errors, _ = self.check()
        self.assertIn("c1.s1: no text", errors)
        self.assertIn("c1.s2: no parts", errors)
        self.assertIn("c4: no steps", errors)

    def test_a_wrong_file_and_wrong_ids(self):
        step = self.section("c1")["steps"][0]
        step["file"] = "win.txt"
        self.assertError("c1.s1: the commit of c1 does not change win.txt")
        step["file"] = "app.py"
        step["id"] = "c2.s9"
        self.assertError("c2.s9: the ID is not c<k>.s<n> of its section")
        step["id"] = "c1.s3"
        self.assertError("c1.s3: the number is not lower than next (3)")
        step["id"] = "c1.s2"
        self.assertError("c1.s2: two steps have this ID")

    def test_answers_and_versions_of_items(self):
        self.review["items"] = {"c9.s1": {"thread": [{"version": 1, "answer": "no", "note": "x"}]},
                                "c1.s1": {"thread": [{"version": 4, "reply": "x"}]}}
        errors, warnings = self.check()
        self.assertIn("c1.s1: an entry of version 4 is after the version of the review (1)", errors)
        self.assertIn("c9.s1: has answers but is not in the review", warnings)

    def test_warnings(self):
        self.section("c2")["steps"] = [{"id": "c2.s1", "file": "test_app.py", "parts": ["p1"], "text": "All."},
                                       {"id": "c2.s2", "file": "page.html", "parts": ["p1"], "text": "x" * 301}]
        errors, warnings = self.check()
        self.assertEqual(errors, [])
        self.assertIn("c2.s1: changes 60 lines (more than 40)", warnings)
        self.assertIn("c2.s2: the text has 301 characters (more than 300)", warnings)
        old = "".join("l%d\nkeep\n" % i for i in range(21))
        new = "".join("L%d\nkeep\n" % i for i in range(21))
        parts = tuple(diff_parts(old, new))
        self.assertEqual(len(parts), 21)
        self.files["c1"] = {"big.txt": FileDiff("big.txt", "M", old, new, parts, None, None)}
        self.section("c1")["steps"] = [{"id": "c1.s%d" % i, "file": "big.txt", "parts": ["p%d" % i], "text": "t"}
                                       for i in range(1, 22)]
        self.section("c1")["next"] = 22
        errors, warnings = self.check()
        self.assertEqual(errors, [])
        self.assertIn("c1: 21 steps (more than 20)", warnings)


class TestCheckOfOptions(unittest.TestCase):
    """The check of the entries of Claude, on version 2 of the fixture (`fixture.with_options`)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        shas, self.folder, _ = fixture.make_page(os.path.realpath(tmp.name))
        fixture.with_options(self.folder)
        self.repo = shas["repo"]
        self.review = review_file.load(self.folder)
        self.files = review_file.section_files(self.review, self.repo)

    def check(self, change=None):
        """The errors and warnings of a copy of the review, after `change(copy, entries)`, where entries[id] is the
        entry of Claude for item id at version 2."""
        review = copy.deepcopy(self.review)
        if change:
            change(review, {i: item["thread"][-1] for i, item in review["items"].items()})
        return review_file.check(review, self.files, self.repo)

    def test_check_of_options(self):
        self.assertEqual(self.check(), ([], []))

        def old_text(review, entries):
            entries["c1.s1"]["options"][0]["steps"][0]["edits"][0]["old"] = "    return 999\n"
        self.assertEqual(self.check(old_text), (["c1.s1 option 1 step 1: edit 1: the old text occurs 0 times in app.py"], []))

        def four(review, entries):
            entries["c1.s1"]["options"] *= 2
        self.assertEqual(self.check(four), (["c1.s1: 4 options (at most 3)"], []))

        def one(review, entries):
            del entries["c1.s1"]["options"][1]
        self.assertEqual(self.check(one), ([], ["c1.s1: 1 option (give 2 or 3)"]))

        def new_file(review, entries):
            step = entries["c1.s1"]["options"][0]["steps"][0]
            step["new"] = step.pop("edits")[0]["new"]
        self.assertEqual(self.check(new_file), (["c1.s1 option 1 step 1: app.py exists; use edits"], []))

        def branch_name(review, entries):
            entries["branch"]["options"][0]["text"] = "a..b"
        self.assertEqual(self.check(branch_name), (['branch option 1: "a..b" is not a branch name'], []))

    def test_the_form_of_the_entries(self):
        def step(review, entries):
            return entries["c1.s1"]["options"][1]["steps"][0]

        cases = [
            (lambda r, e: e["c1.s1"].update(reply=" "), "c1.s1: the reply is empty"),
            (lambda r, e: e["c1"]["options"][1].update(text=""), "c1 option 2: no text"),
            (lambda r, e: e["branch"]["options"][1].pop("text"), "branch option 2: no text"),
            (lambda r, e: e["c1.s1"]["options"][0].update(steps=[]), "c1.s1 option 1: no steps"),
            (lambda r, e: step(r, e).pop("text"), "c1.s1 option 2 step 1: no text"),
            (lambda r, e: step(r, e).update(new="x\n"), "c1.s1 option 2 step 1: give edits or new, not both"),
            (lambda r, e: step(r, e).pop("edits"), "c1.s1 option 2 step 1: give edits or new"),
            (lambda r, e: step(r, e).update(edits=[]), "c1.s1 option 2 step 1: no edits"),
            (lambda r, e: step(r, e).update(edits=[{"old": "def f1():\n"}]), "c1.s1 option 2 step 1: edit 1 needs old and new texts"),
            (lambda r, e: step(r, e).update(file="../app.py"), 'c1.s1 option 2 step 1: "../app.py" is not a path in the repository'),
            (lambda r, e: step(r, e).update(file="/tmp/app.py"), 'c1.s1 option 2 step 1: "/tmp/app.py" is not a path in the repository'),
            (lambda r, e: step(r, e).update(file="vendor/lib/.git/hooks/pre-commit"),
             'c1.s1 option 2 step 1: "vendor/lib/.git/hooks/pre-commit" is not a path in the repository'),
            (lambda r, e: step(r, e).update(file="sub/.GIT/config"), 'c1.s1 option 2 step 1: "sub/.GIT/config" is not a path in the repository'),
            (lambda r, e: r["items"].update({"c9.s1": {"thread": [{"version": 2, "reply": "Yes."}]}}),
             "c9.s1: not an item of the review"),
        ]
        for change, error in cases:
            with self.subTest(error):
                errors, _ = self.check(change)
                self.assertEqual(errors, [error])

        def older(review, entries):  # only the entries of the current version are checked
            entries["c1.s1"].update(version=1, options=entries["c1.s1"]["options"] * 2)
        self.assertEqual(self.check(older), ([], ["c1.s1: the note of version 1 has no reply"]))

    def test_a_new_note_without_an_entry_of_claude(self):
        def no_entry(review, entries):
            del review["items"]["c1"]["thread"][-1]
        self.assertEqual(self.check(no_entry), ([], ["c1: the note of version 1 has no reply"]))
        self.assertEqual(review_file.new_note(self.review, "c1"), None)
        self.assertEqual(review_file.new_note(self.review, "c2"), None)  # an item without a thread

        def older_note(review, entries):  # the note is not from the last version: the user saw the reply to it
            del review["items"]["c1"]["thread"][-1]
            review["version"] = 3
        self.assertEqual(self.check(older_note), ([], []))

        def approved_after(review, entries):  # the last mark is not a `no`
            review["items"]["c1"]["thread"][-1] = {"version": 1, "answer": "ok", "hash": "x"}
        self.assertEqual(self.check(approved_after), ([], []))

    def test_the_kinds_of_the_items(self):
        kinds = review_file.item_kinds(self.review)
        self.assertEqual((kinds["branch"], kinds["c1"], kinds["c1.s1"], len(kinds)), ("branch", "commit", "step", 21))


class TestIdsAndHashes(FixtureCase):
    def setUp(self):
        super().setUp()
        _, self.folder = fixture.make_review(self.tmp, self.r)
        self.review = review_file.load(self.folder)
        self.files = review_file.section_files(self.review, self.repo)
        self.commits = review_file.section_commits(self.review, self.repo)

    def hashes(self):
        return review_file.hashes(self.review, self.files, self.commits)

    def test_item_ids_in_page_order(self):
        ids = review_file.item_ids(self.review)
        self.assertEqual(ids[:5], ["branch", "c1.s1", "c1.s2", "c1", "c2.s1"])
        self.assertEqual(len(ids), 21)

    def test_assign_ids_never_uses_an_id_again(self):
        section = {"id": "c1", "commit": "x", "next": 4, "steps": [
            {"id": "c1.s1", "file": "a", "parts": ["p1"], "text": "t"},
            {"id": "c1.s3", "file": "a", "parts": ["p2"], "text": "t"},
            {"file": "a", "parts": ["p3"], "text": "t"}]}
        review = {"sections": [section]}
        self.assertEqual(review_file.assign_ids(review), ["c1.s4"])
        self.assertEqual(section["next"], 5)
        self.assertEqual(section["steps"][2]["id"], "c1.s4")

    def test_step_pieces(self):
        files = self.files["c2"]
        step = {"file": "test_app.py", "parts": ["p1", "p1:3-9"]}
        self.assertEqual(review_file.step_pieces(step, files), [(0, 0, 60), (0, 2, 9)])
        with self.assertRaises(ValueError):
            review_file.step_pieces({"file": "test_app.py", "parts": ["p2"]}, files)

    def test_hashes(self):
        before = self.hashes()
        self.assertEqual(set(before), set(review_file.item_ids(self.review)))
        self.assertTrue(all(i in before for i in review_file.item_ids(self.review)))
        c1 = self.review["sections"][0]
        message = self.commits["c1"].message
        self.assertEqual(before["c1"], review_file.content_hash({"message": message}))
        self.assertRegex(before["c1.s1"], r"^[0-9a-f]{16}$")
        c1["steps"][0]["text"] = "New wording."
        self.assertEqual(self.hashes()["c1.s1"], before["c1.s1"])
        c1["steps"][0]["parts"] = ["p1", "p2"]
        self.assertNotEqual(self.hashes()["c1.s1"], before["c1.s1"])
        self.review["branch"]["name"] = "other"
        self.assertNotEqual(self.hashes()["branch"], before["branch"])

    def test_the_content_of_a_step_hash(self):
        part = self.files["c1"]["app.py"].parts[0]
        expected = review_file.content_hash({"file": "app.py", "pieces": [[part.at, list(part.old), list(part.new)]],
                                             "summary": None})
        self.assertEqual(self.hashes()["c1.s1"], expected)
        summary = self.files["c3"]["logo.png"].summary
        expected = review_file.content_hash({"file": "logo.png", "pieces": [[0, [], []]], "summary": summary})
        self.assertEqual(self.hashes()["c3.s4"], expected)
        self.assertEqual(review_file.content_hash({"a": "\u00e9"}), review_file.content_hash({"a": "\u00e9"}))


class TestUpdate(FixtureCase):
    def setUp(self):
        super().setUp()
        _, self.folder = fixture.make_review(self.tmp, self.r)
        self.review = review_file.load(self.folder)

    def test_update_adds_new_commits(self):
        fixture.run_git(self.repo, "commit", "--quiet", "--allow-empty", "-m", "Add more")
        head = fixture.run_git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(review_file.update(self.review, self.repo), ["Added c5: Add more"])
        section = self.review["sections"][-1]
        self.assertEqual((section["id"], section["commit"], section["next"], section["steps"]), ("c5", head, 1, []))
        self.assertEqual(self.review["branch"]["head"], head)
        self.assertEqual(review_file.update(self.review, self.repo), ["No new commits."])

    def test_update_keeps_the_format_of_a_review_of_version_0_1_7(self):
        # In such a review, a new commit also shows a file with a new path as a removed file and a new file.
        self.review["format"] = 1
        fixture.add_rename_base(self.repo)
        fixture.add_renames(self.repo)
        self.assertEqual(review_file.update(self.review, self.repo),
                         ["Added c5: Add files for the renames", "Added c6: Give a new path to five files"])
        self.assertEqual(self.review["format"], 1)
        files = review_file.section_files(self.review, self.repo)["c6"]
        self.assertEqual(sorted(f.status for f in files.values()), ["A"] * 6 + ["D"] * 5)
        self.assertEqual({f.old_path for f in files.values()}, {None})

    def test_update_stops_when_the_branch_was_rewritten(self):
        old = self.review["branch"]["head"]
        fixture.run_git(self.repo, "commit", "--quiet", "--amend", "--allow-empty", "-m", "x")
        before = copy.deepcopy(self.review)
        with self.assertRaisesRegex(review_file.ReviewError, "rewritten: %s is not in it" % old[:7]):
            review_file.update(self.review, self.repo)
        self.assertEqual(self.review, before)

    def test_update_without_a_branch_or_pr(self):
        self.review["branch"]["name"] = "gone"
        with self.assertRaises(review_file.ReviewError):
            review_file.update(self.review, self.repo)

    def test_update_stops_when_the_local_branch_is_behind(self):
        old = self.review["branch"]["head"]
        fixture.run_git(self.repo, "reset", "--quiet", "--hard", self.r["merge"])
        before = copy.deepcopy(self.review)
        with self.assertRaises(review_file.ReviewError) as caught:
            review_file.update(self.review, self.repo)
        self.assertEqual(str(caught.exception),
                         "The local branch feature is behind this review (it is at %s; the review is at %s). Bring it "
                         "to %s first, for example with git pull --ff-only, then run update again."
                         % (self.r["merge"][:7], old[:7], old[:7]))
        self.assertEqual(self.review, before)

    def pr(self, head, base=None):
        """Make the review a review of PR 7, and a fake gh that gives `head` and `base` (default: main) for the PR."""
        self.review["branch"]["pr"] = 7
        gh = fixture.fake_gh(self.tmp, {"headRefName": "feature", "headRefOid": head, "baseRefOid": base or self.r["main"]})
        return mock.patch.dict(os.environ, {"PATH": gh + os.pathsep + os.environ["PATH"]})

    def behind(self, head):
        return ("The local branch feature is behind the PR. Bring it to %s before apply or reword "
                "(for example with git pull --ff-only)." % head[:7])

    def test_update_follows_the_pr_when_the_local_branch_is_behind(self):
        fixture.run_git(self.repo, "commit", "--quiet", "--allow-empty", "-m", "On the PR")
        pr_head = fixture.run_git(self.repo, "rev-parse", "HEAD")
        fixture.run_git(self.repo, "reset", "--quiet", "--hard", self.r["merge"])
        with self.pr(pr_head):
            self.assertEqual(review_file.update(self.review, self.repo), ["Added c5: On the PR", self.behind(pr_head)])
            self.assertEqual(self.review["branch"]["head"], pr_head)
            self.assertEqual(self.review["sections"][-1]["commit"], pr_head)
            self.assertEqual(review_file.update(self.review, self.repo), ["No new commits.", self.behind(pr_head)])

    def test_update_reads_the_pr_when_the_local_branch_is_at_the_review(self):
        # Item 53: a commit on the PR that is not in the local branch yet, which is at the head of the review.
        fixture.run_git(self.repo, "commit", "--quiet", "--allow-empty", "-m", "Pushed from elsewhere")
        pr_head = fixture.run_git(self.repo, "rev-parse", "HEAD")
        fixture.run_git(self.repo, "reset", "--quiet", "--hard", self.r["c4"])
        with self.pr(pr_head):
            self.assertEqual(review_file.update(self.review, self.repo), ["Added c5: Pushed from elsewhere", self.behind(pr_head)])
            self.assertEqual(self.review["branch"]["head"], pr_head)
        with self.pr(pr_head):  # the local branch at the head of the PR
            fixture.run_git(self.repo, "reset", "--quiet", "--hard", pr_head)
            self.assertEqual(review_file.update(self.review, self.repo), ["No new commits."])

    def diverged(self, old):
        return ("The PR does not have %s: the PR was rewritten, or the PR and the local branch have different new "
                "commits." % old[:7])

    def test_update_of_a_pr_that_lost_the_head_of_the_review(self):
        # N5: the PR head was rewritten. The local branch is behind the review, or at its head: the PR tells.
        old = self.review["branch"]["head"]
        fixture.run_git(self.repo, "commit", "--quiet", "--amend", "--allow-empty", "-m", "Amended on the PR")
        amended = fixture.run_git(self.repo, "rev-parse", "HEAD")
        before = copy.deepcopy(self.review)
        for local in (self.r["c3"], old):
            fixture.run_git(self.repo, "reset", "--quiet", "--hard", local)
            with self.subTest(local=local), self.pr(amended):
                with self.assertRaises(review_file.ReviewError) as caught:
                    review_file.update(self.review, self.repo)
                self.assertEqual(str(caught.exception), self.diverged(old))
                self.assertEqual(self.review, dict(before, branch=dict(before["branch"], pr=7)))

    def ahead_of_the_pr(self):
        """A commit on the local branch that the user did not push, as after apply, and an update that adds it.
        The PR stays at c4. Return the new head of the review."""
        fixture.run_git(self.repo, "commit", "--quiet", "--allow-empty", "-m", "Use a constant for f1")
        mine = fixture.run_git(self.repo, "rev-parse", "HEAD")
        with self.pr(self.r["c4"]):
            self.assertEqual(review_file.update(self.review, self.repo), ["Added c5: Use a constant for f1"])
        self.assertEqual(self.review["branch"]["head"], mine)
        return mine

    def test_update_of_a_pr_that_does_not_have_the_commit_of_a_pick_yet(self):
        # N-1: the review is ahead of the PR until the user pushes. Nothing is new.
        self.ahead_of_the_pr()
        with self.pr(self.r["c4"]):
            self.assertEqual(review_file.update(self.review, self.repo), ["No new commits."])

    def test_update_of_a_pr_when_the_local_branch_is_behind_the_review(self):
        # N-1: the PR and the local branch are both behind the review: the local branch is behind, not rewritten.
        mine = self.ahead_of_the_pr()
        fixture.run_git(self.repo, "reset", "--quiet", "--hard", self.r["c4"])
        before = copy.deepcopy(self.review)
        with self.pr(self.r["c4"]):
            with self.assertRaises(review_file.ReviewError) as caught:
                review_file.update(self.review, self.repo)
        self.assertEqual(str(caught.exception),
                         "The local branch feature is behind this review (it is at %s; the review is at %s). Bring it "
                         "to %s first, for example with git pull --ff-only, then run update again."
                         % (self.r["c4"][:7], mine[:7], mine[:7]))
        self.assertEqual(self.review, before)

    def test_update_of_a_pr_that_got_other_commits_than_the_local_branch(self):
        # N-1: a teammate pushed to the PR, and the local branch has a commit that the user did not push.
        mine = self.ahead_of_the_pr()
        c4 = self.r["c4"]
        teammate = fixture.run_git(self.repo, "commit-tree", c4 + "^{tree}", "-p", c4, "-m", "From a teammate")
        before = copy.deepcopy(self.review)
        with self.pr(teammate):
            with self.assertRaises(review_file.ReviewError) as caught:
                review_file.update(self.review, self.repo)
        self.assertEqual(str(caught.exception), self.diverged(mine))
        self.assertEqual(self.review, before)
        fixture.run_git(self.repo, "merge", "--quiet", "--no-ff", teammate, "-m", "Merge the PR")  # as SKILL.md says
        with self.pr(teammate):
            self.assertEqual(review_file.update(self.review, self.repo), ["Added c6: From a teammate"])

    def test_update_of_a_pr_when_gh_fails(self):
        # N-2: offline, or with gh logged out, the local branch still gives the head, and one line tells it.
        folder = os.path.join(self.tmp, "failing-gh")
        os.makedirs(folder)
        with open(os.path.join(folder, "gh"), "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\necho 'error connecting to api.github.com' >&2\nexit 1\n")
        os.chmod(os.path.join(folder, "gh"), 0o755)
        self.review["branch"]["pr"] = 7
        unread = ("PR 7 could not be read (gh pr view 7 failed: error connecting to api.github.com), "
                  "so update used only the local branch.")
        fixture.run_git(self.repo, "commit", "--quiet", "--allow-empty", "-m", "Add more")
        with mock.patch.dict(os.environ, {"PATH": folder + os.pathsep + os.environ["PATH"]}):
            self.assertEqual(review_file.update(self.review, self.repo), ["Added c5: Add more", unread])
            self.assertEqual(review_file.update(self.review, self.repo), ["No new commits.", unread])
            fixture.run_git(self.repo, "reset", "--quiet", "--hard", self.r["c4"])  # now only the PR could give a head
            before = copy.deepcopy(self.review)
            with self.assertRaisesRegex(GitError, "^gh pr view 7 failed: error connecting to api.github.com$"):
                review_file.update(self.review, self.repo)
            self.assertEqual(self.review, before)

    def merge_new_commits(self, base):
        """Make 3 commits on the branch `base`, from main, and merge `base` into feature. Return the merge."""
        fixture.run_git(self.repo, "checkout", "--quiet", "-B", base, "main")
        for i in range(3):
            with open(os.path.join(self.repo, "%s%d.txt" % (base, i)), "w", encoding="utf-8") as f:
                f.write("%s %d\n" % (base, i))
            fixture.run_git(self.repo, "add", "-A")
            fixture.run_git(self.repo, "commit", "--quiet", "-m", "Commit %d of %s" % (i, base))
        fixture.run_git(self.repo, "checkout", "--quiet", "feature")
        fixture.run_git(self.repo, "merge", "--quiet", "--no-ff", base, "-m", "Merge %s into feature" % base)
        return fixture.run_git(self.repo, "rev-parse", "HEAD")

    def test_update_adds_no_section_for_the_commits_that_a_merge_of_main_brings(self):
        # I2: the commits of the base branch (here main, the default branch) are not commits of the branch.
        merge = self.merge_new_commits("main")
        self.assertEqual(review_file.update(self.review, self.repo), ["No new commits."])
        self.assertEqual(self.review["branch"]["head"], merge)
        self.assertEqual(len(self.review["sections"]), 4)
        fixture.run_git(self.repo, "commit", "--quiet", "--allow-empty", "-m", "After the merge")
        self.assertEqual(review_file.update(self.review, self.repo), ["Added c5: After the merge"])

    def test_update_of_a_pr_adds_no_section_for_the_commits_of_its_base(self):
        # I2: the base of the PR is the branch release, not the default branch main.
        self.merge_new_commits("release")
        release = fixture.run_git(self.repo, "rev-parse", "release")
        fixture.run_git(self.repo, "commit", "--quiet", "--allow-empty", "-m", "After the merge")
        head = fixture.run_git(self.repo, "rev-parse", "HEAD")
        with self.pr(head, base=release):
            self.assertEqual(review_file.update(self.review, self.repo), ["Added c5: After the merge"])
        self.assertEqual(self.review["branch"]["head"], head)

    def test_update_of_a_branch_in_its_base_branch(self):
        # A branch that is in the default branch (here: a review of main itself) gets a section for each new commit,
        # also for a commit that is on origin/main already (N-3).
        folder = review_file.start(self.repo, branch="main", base=self.r["base"], name="main")
        review = review_file.load(folder)
        fixture.run_git(self.repo, "checkout", "--quiet", "main")
        fixture.run_git(self.repo, "commit", "--quiet", "--allow-empty", "-m", "More on main")
        self.assertEqual(review_file.update(review, self.repo), ["Added c2: More on main"])
        fixture.run_git(self.repo, "commit", "--quiet", "--allow-empty", "-m", "Pushed to origin")
        fixture.run_git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        fixture.run_git(self.repo, "commit", "--quiet", "--allow-empty", "-m", "Only local")
        self.assertEqual(review_file.update(review, self.repo), ["Added c3: Pushed to origin", "Added c4: Only local"])

    def test_update_stops_when_the_local_branch_diverged(self):
        old = self.review["branch"]["head"]
        fixture.run_git(self.repo, "reset", "--quiet", "--hard", self.r["merge"])
        fixture.run_git(self.repo, "commit", "--quiet", "--allow-empty", "-m", "Another way")
        before = copy.deepcopy(self.review)
        with self.assertRaisesRegex(review_file.ReviewError, "rewritten: %s is not in it" % old[:7]):
            review_file.update(self.review, self.repo)
        self.assertEqual(self.review, before)


if __name__ == "__main__":
    unittest.main()
