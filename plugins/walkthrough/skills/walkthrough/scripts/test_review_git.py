"""Tests of review_git.py, on the test repository of fixture.py. They use a fake `gh` and no network.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import collections
import os
import subprocess
import tempfile
import unittest
from unittest import mock

import fixture
import review_git
from review_diff import EditError, Part, apply_parts, lines


class FixtureCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = os.path.realpath(self._tmp.name)
        self.r = fixture.make_repo(self.tmp)
        self.repo = self.r["repo"]


class TestEnv(FixtureCase):
    def test_env_is_added_to_the_environment_of_git(self):
        env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "x.y", "GIT_CONFIG_VALUE_0": "from env"}
        self.assertEqual(review_git.git(self.repo, "config", "x.y", env=env), "from env\n")
        with self.assertRaises(review_git.GitError):
            review_git.git(self.repo, "config", "x.y")


class TestCommits(FixtureCase):
    def test_the_user_config_does_not_change_the_commits_read(self):
        before = review_git.commits(self.repo, self.r["base"], self.r["c4"])
        config = os.path.join(self.tmp, "user-gitconfig")
        with open(config, "w") as f:
            f.write("[log]\n\tshowSignature = true\n[i18n]\n\tlogOutputEncoding = ISO-8859-1\n")
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": config}):
            self.assertEqual(review_git.commits(self.repo, self.r["base"], self.r["c4"]), before)

    def test_commits_of_the_fixture(self):
        found = review_git.commits(self.repo, self.r["main"], self.r["c4"])
        self.assertEqual([c.subject for c in found], [
            "Change app.py in two places", "Add a big test file and a script tag",
            "Change the logo, the notes, and other files", "Merge main into feature",
            "Change app.py after the merge"])
        self.assertEqual(len(found[3].parents), 2)
        self.assertEqual(found[0].message,
                         "Change app.py in two places\n\nf1 returns 100, and a new function extra() returns 0.")
        self.assertEqual(found[4].sha, self.r["c4"])


class TestCommitFiles(FixtureCase):
    def test_the_files_of_c1(self):
        files = review_git.commit_files(self.repo, self.r["base"], self.r["c1"])
        self.assertEqual([f.path for f in files], ["app.py"])
        self.assertEqual(files[0].status, "M")
        self.assertEqual(len(files[0].parts), 2)
        self.assertEqual(files[0].parts[0], Part(1, ("    return 1\n",), ("    return 100\n",)))

    def test_the_files_of_c3(self):
        files = review_git.commit_files(self.repo, self.r["c2"], self.r["c3"])
        self.assertEqual([f.path for f in files], [
            "docs/café.md", "docs/read me.md", "empty.txt", "logo.png", "notes.txt", "old.txt",
            "package-lock.json", "page.html", "run.sh", "win.txt"])
        by = {f.path: f for f in files}
        self.assertEqual(by["logo.png"].summary, "binary, 16 bytes → 20 bytes")
        self.assertEqual(by["package-lock.json"].summary, "generated file, +1 −0 lines")
        self.assertEqual(by["run.sh"].summary, "mode 100644 → 100755")
        self.assertEqual(by["empty.txt"].summary, "new empty file")
        for path in ("logo.png", "package-lock.json", "run.sh", "empty.txt"):
            self.assertEqual(by[path].parts, (Part(0, (), ()),))
        self.assertIsNone(by["notes.txt"].summary)
        self.assertEqual(by["old.txt"].status, "D")
        self.assertEqual(by["old.txt"].parts, (Part(0, ("x\n", "y\n", "z\n"), ()),))
        for path in ("notes.txt", "win.txt", "page.html", "docs/café.md", "docs/read me.md"):
            f = by[path]
            rebuilt = apply_parts(lines(f.old or ""), f.parts, {i: len(p.new) for i, p in enumerate(f.parts)})
            self.assertEqual("".join(rebuilt), f.new)
            self.assertEqual(f.new, review_git.blob_at(self.repo, self.r["c3"], path).decode("utf-8"))

    def test_blob_at(self):
        self.assertIsNone(review_git.blob_at(self.repo, self.r["c3"], "old.txt"))
        self.assertEqual(review_git.blob_at(self.repo, self.r["base"], "old.txt"), b"x\ny\nz\n")
        self.assertEqual(review_git.blob_at(self.repo, self.r["c3"], "docs/read me.md"), b"# Read me\n")


class TestRenamedFiles(FixtureCase):
    def setUp(self):
        super().setUp()
        self.before = fixture.add_rename_base(self.repo)
        self.commit = fixture.add_renames(self.repo)

    def files(self, **options):
        return {f.path: f for f in review_git.commit_files(self.repo, self.before, self.commit, **options)}

    def test_a_renamed_file_is_one_file_with_its_changes(self):
        by = self.files(renames=True)
        # The old paths are not files of the commit. git does not look for copies: copy.txt is a new file.
        self.assertEqual({path: f.status for path, f in by.items()}, {
            "copy.txt": "A", "moved.txt": "R", "pic2.bin": "R", "src/new name.py": "R", "start.sh": "R", "thé.md": "R"})
        self.assertIsNone(by["copy.txt"].old_path)
        f = by["src/new name.py"]
        self.assertEqual((f.old_path, f.summary, f.mode), ("lib/old name.py", None, None))
        self.assertEqual(f.parts, (Part(19, ("    return 7\n",), ("    return 70\n",)),))
        self.assertEqual(f.old, review_git.blob_at(self.repo, self.before, "lib/old name.py").decode("utf-8"))
        self.assertEqual(f.new, review_git.blob_at(self.repo, self.commit, "src/new name.py").decode("utf-8"))
        g = by["thé.md"]
        self.assertEqual((g.old_path, g.summary), ("café.md", None))
        self.assertEqual(g.parts, (Part(6, ("line 5\n",), ("LINE 5\n",)),))

    def test_a_file_with_the_same_content_is_a_summary_file(self):
        by = self.files(renames=True)
        for path, old_path, summary, mode in (("moved.txt", "same.txt", "no other changes", None),
                                              ("pic2.bin", "pic.bin", "no other changes", None),
                                              ("start.sh", "tool.sh", "mode 100644 → 100755", "100644 → 100755")):
            with self.subTest(path):
                f = by[path]
                self.assertEqual((f.status, f.old_path, f.summary, f.mode), ("R", old_path, summary, mode))
                self.assertEqual(f.parts, (Part(0, (), ()),))
                self.assertIsNone(f.old)
                self.assertIsNone(f.new)

    def test_without_renames_the_files_are_as_before(self):
        by = self.files()
        self.assertEqual({path: f.status for path, f in by.items()}, {
            "café.md": "D", "lib/old name.py": "D", "pic.bin": "D", "same.txt": "D", "tool.sh": "D",
            "copy.txt": "A", "moved.txt": "A", "pic2.bin": "A", "src/new name.py": "A", "start.sh": "A", "thé.md": "A"})
        self.assertEqual({f.old_path for f in by.values()}, {None})
        self.assertEqual(len(by["src/new name.py"].parts[0].new), 87)  # all the lines of the file are added lines
        self.assertEqual(self.files(renames=False), by)

    def test_the_config_of_the_user_does_not_change_the_renamed_files(self):
        # Without -l, diff.renameLimit = 1 stops the search for the two files that also change a line.
        expected = self.files(renames=True)
        config = os.path.join(self.tmp, "user-gitconfig")
        with open(config, "w") as f:
            f.write("[diff]\n\trenames = false\n\trenameLimit = 1\n")
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": config}):
            self.assertEqual(self.files(renames=True), expected)

    def test_an_entry_with_a_status_that_the_scripts_do_not_know_stops_the_command(self):
        # The scripts do not ask git for copies. When git looks for them, copy.txt has the status C, and two paths as
        # a file with a new path has. With a number of paths that is not known, the paths of each later entry are in
        # the wrong fields: the files of the commit would not all be in the review, with no error.
        with mock.patch.object(review_git, "FIND_RENAMES", review_git.FIND_RENAMES + ("--find-copies-harder",)):
            with self.assertRaisesRegex(review_git.GitError, r"^git diff-tree gave an entry that the scripts cannot "
                                                             r"read, for commit %s: :100644 100644 [0-9a-f]{40} "
                                                             r"[0-9a-f]{40} C100$" % self.commit[:7]):
                self.files(renames=True)

    def test_output_of_git_that_is_not_a_list_of_entries_stops_the_command(self):
        entry = b":100644 100644 " + b"1" * 40 + b" " + b"2" * 40 + b" M\x00"
        for name, out in (("an entry with no path", entry),
                          ("an entry with one path of two", entry.replace(b" M\x00", b" R090\x00") + b"a.txt\x00"),
                          ("a line that is not an entry", b"warning: too many files\x00"),
                          ("an entry with four values", b":100644 100644 " + b"1" * 40 + b" M\x00a.txt\x00"),
                          ("an entry with no status", entry.replace(b" M\x00", b" \x00") + b"a.txt\x00"),
                          ("text after the last path", entry + b"a.txt\x00more")):
            done = subprocess.CompletedProcess([], 0, out, b"")
            with self.subTest(name), mock.patch.object(review_git, "_done", return_value=done):
                with self.assertRaisesRegex(review_git.GitError, "^git diff-tree gave an entry that the scripts cannot read"):
                    review_git.commit_files(self.repo, self.before, self.commit, renames=True)


class TestTheSearchForNewPaths(FixtureCase):
    """Which files git finds at a new path with the two values of FIND_RENAMES, and the other kinds of entries."""

    def test_a_file_has_a_new_path_when_half_of_its_text_stays(self):
        before, commit = fixture.add_half_changed(self.repo)
        files = review_git.commit_files(self.repo, before, commit, renames=True)
        self.assertEqual({f.path: (f.status, f.old_path) for f in files}, {
            "most2.txt": ("R", "most.txt"), "least.txt": ("D", None), "least2.txt": ("A", None)})
        self.assertEqual([len(part.new) for part in files[-1].parts], [19])  # most2.txt: only its different lines

    def test_the_scripts_keep_the_warning_of_git_about_too_many_files(self):
        # Two removed files and two new files, with a limit of one file: git compares no texts. Then most2.txt is a
        # new file, and not the new path of most.txt. git gives a warning and no error.
        before, commit = fixture.add_half_changed(self.repo)
        notes = []
        with mock.patch("review_git.FIND_RENAMES", ("--find-renames=50%", "-l1")):
            files = review_git.commit_files(self.repo, before, commit, renames=True, notes=notes)
            self.assertEqual({f.path: f.status for f in files},
                             {"most.txt": "D", "most2.txt": "A", "least.txt": "D", "least2.txt": "A"})
            self.assertEqual(notes, [review_git.NOT_COMPARED])
            review_git.commit_files(self.repo, before, commit, renames=True)  # a list for the notes is optional
            without = []
            review_git.commit_files(self.repo, before, commit, renames=False, notes=without)
            self.assertEqual(without, [], "with no search for new paths, git compares no texts and gives no warning")
        review_git.commit_files(self.repo, before, commit, renames=True, notes=without)
        self.assertEqual(without, [], "the limit of the scripts is 1000 files")
        self.assertIn("too many files", review_git.NOT_COMPARED)

    def test_git_gives_its_warning_in_english(self):
        # A git with translations writes the warning in the language of the user. The scripts find the warning by
        # its English text. Thus, diff-tree gets LC_ALL=C.
        before, commit = fixture.add_half_changed(self.repo)
        with mock.patch("review_git._run", wraps=review_git._run) as run:
            review_git.commit_files(self.repo, before, commit, renames=True)
        diff_tree = [call for call in run.call_args_list if call.args[1][0] == "diff-tree"]
        self.assertEqual([call.kwargs.get("env") for call in diff_tree], [{"LC_ALL": "C"}])

    def test_git_compares_the_texts_of_1000_files_with_1000_files_and_not_of_more(self):
        # commit_files reads the text of each file, which is slow for 2000 files. Thus this test reads the entries.
        before, at_limit, above = fixture.add_many_renames(self.repo, 1000)

        notes = []

        def entries(commit):
            found = review_git._raw_entries(self.repo, before, commit, True, notes)
            return collections.Counter(e[1] for e in found), {e[0]: e[6] for e in found if e[1] == "R"}

        self.assertEqual(entries(at_limit)[0], {"R": 1002})
        self.assertEqual(notes, [])
        # Above the limit, git compares no texts, and gives a warning but no error. A file that keeps its text has a
        # new path. Each other file is a removed file and a new file, as in a review with format 1.
        statuses, old_paths = entries(above)
        self.assertEqual(statuses, {"R": 2, "A": 1001, "D": 1001})
        self.assertEqual(old_paths, {"more/g0000.txt": "many/f0000.txt", "more/g0001.txt": "many/f0001.txt"})
        self.assertEqual(notes, [review_git.NOT_COMPARED])

    def test_a_link_and_a_submodule_with_a_new_path_and_a_file_that_becomes_a_link(self):
        before, commit = fixture.add_moved_links(self.repo)
        module = self.r["c4"][:7]
        files = review_git.commit_files(self.repo, before, commit, renames=True)
        self.assertEqual({f.path: (f.status, f.old_path, f.summary, f.mode) for f in files}, {
            "links/link2": ("R", "link", "symbolic link", None),
            "modules/module2": ("R", "module", "submodule %s → %s" % (module, module), None),
            "plain.txt": ("T", None, "symbolic link", "100644 → 120000")})
        self.assertEqual({f.parts for f in files}, {(Part(0, (), ()),)})

    def test_a_link_and_a_submodule_with_only_a_new_path_tell_it_in_a_review_with_format_3(self):
        # Without these words, the user cannot know that the link goes to the same file, and that the submodule is at
        # the same commit. plain.txt is a new link, not a link with a new path.
        before, commit = fixture.add_moved_links(self.repo)
        files = review_git.commit_files(self.repo, before, commit, renames=True, base=before)
        self.assertEqual({f.path: (f.status, f.old_path, f.summary, f.mode) for f in files}, {
            "links/link2": ("R", "link", "symbolic link, no other changes", None),
            "modules/module2": ("R", "module", "submodule %s, no other changes" % self.r["c4"][:7], None),
            "plain.txt": ("T", None, "symbolic link", "100644 → 120000")})

    def test_a_file_that_becomes_a_link_with_the_same_bytes_has_an_other_change(self):
        # git keeps a link as its target text. Thus, a file with the text `app.py` and a link to app.py are the same
        # bytes for git, and only the mode is different. The summary must not tell `no other changes`.
        fixture._write(self.repo, "pointer", b"app.py")
        before = fixture._commit(self.repo, "Add a file with the name of a file as its text")
        os.remove(os.path.join(self.repo, "pointer"))
        os.symlink("app.py", os.path.join(self.repo, "pointer"))
        commit = fixture._commit(self.repo, "Make the file a link")
        files = review_git.commit_files(self.repo, before, commit, renames=True, base=before)
        self.assertEqual([(f.path, f.status, f.summary, f.mode) for f in files],
                         [("pointer", "T", "symbolic link", "100644 → 120000")])


class TestGeneratedFiles(FixtureCase):
    """The generated files of a review with format 3. The `.gitattributes` files of the base of the review tell it
    with `linguist-generated`. For a file with no value of this attribute, the name of the file tells it."""

    GENERATED = "generated file, +1 −1 lines"

    def setUp(self):
        super().setUp()
        self.before, self.commit = fixture.add_generated(self.repo)

    def summaries(self, **more):
        files = review_git.commit_files(self.repo, self.before, self.commit, renames=True, **more)
        return {f.path: f.summary for f in files}

    def test_the_attributes_of_the_base_tell_which_files_are_generated(self):
        self.assertEqual(self.summaries(base=self.before), {
            ".gitattributes": None,             # a file of the commit as each other file
            "app.min.js": self.GENERATED,       # *.min.js linguist-generated
            "sp ace.min.js": self.GENERATED,
            "café.min.js": self.GENERATED,
            "second.min.js": self.GENERATED,    # the new path of first.min.js
            "new.min.js": "generated file, +1 −0 lines",
            "vendor/lib.py": self.GENERATED,    # linguist-generated=true
            "gen/data.py": self.GENERATED,      # from the `.gitattributes` file of its folder
            "yarn.lock": self.GENERATED,        # no value: the name tells it
            "kept/yarn.lock": None,             # linguist-generated=false
            "package-lock.json": None,          # -linguist-generated
            "x.odd": None,                      # `yes` is not a value of the attribute
            "own.py": None})                    # only the commit of the review gives it the attribute
        files = {f.path: f for f in review_git.commit_files(self.repo, self.before, self.commit, True, self.before)}
        self.assertEqual((files["second.min.js"].status, files["second.min.js"].old_path), ("R", "first.min.js"))
        self.assertEqual(files["app.min.js"].parts, (Part(0, (), ()),))
        self.assertEqual([len(part.new) for part in files["package-lock.json"].parts], [1])

    def test_without_a_base_only_the_names_tell_it(self):
        # A review with format 1 or 2: as in version 0.1.11 and the versions before it.
        self.assertEqual({path for path, summary in self.summaries().items() if summary},
                         {"yarn.lock", "kept/yarn.lock", "package-lock.json"})

    def test_the_files_of_the_worktree_do_not_tell_it(self):
        with open(os.path.join(self.repo, ".gitattributes"), "a", encoding="utf-8") as f:
            f.write("x.odd linguist-generated\n*.min.js -linguist-generated\n")
        found = self.summaries(base=self.before)
        self.assertEqual((found["x.odd"], found["app.min.js"]), (None, self.GENERATED))

    def test_the_attributes_file_of_the_repository_also_tells_it(self):
        # info/attributes is a file of the user on this computer. git reads it before each `.gitattributes` file.
        info = fixture.run_git(self.repo, "rev-parse", "--path-format=absolute", "--git-path", "info/attributes")
        os.makedirs(os.path.dirname(info), exist_ok=True)
        with open(info, "w", encoding="utf-8") as f:
            f.write("own.py linguist-generated\napp.min.js -linguist-generated\n")
        found = self.summaries(base=self.before)
        self.assertEqual((found["own.py"], found["app.min.js"]), (self.GENERATED, None))

    def test_marked_generated(self):
        paths = ["app.min.js", "sp ace.min.js", "café.min.js", "vendor/lib.py", "gen/data.py", "kept/yarn.lock",
                 "package-lock.json", "x.odd", "own.py", "yarn.lock", "not/a file.min.js"]
        self.assertEqual(review_git.marked_generated(self.repo, self.before, paths), {
            "app.min.js": True, "sp ace.min.js": True, "café.min.js": True, "vendor/lib.py": True, "gen/data.py": True,
            "not/a file.min.js": True, "kept/yarn.lock": False, "package-lock.json": False})
        self.assertEqual(review_git.marked_generated(self.repo, self.commit, ["own.py"]), {"own.py": True})
        self.assertEqual(review_git.marked_generated(self.repo, self.r["base"], paths), {})  # no attributes there
        with mock.patch("review_git._run", side_effect=AssertionError("git must not start")):
            self.assertEqual(review_git.marked_generated(self.repo, self.before, []), {})

    def test_a_git_that_cannot_read_the_attributes_of_a_commit_gives_no_value(self):
        # `git check-attr --source` is from git 2.40. An older git stops with its exit code for an option that it
        # does not know, and then only the names tell which files are generated.
        old_git = subprocess.CompletedProcess([], 129, b"", b"error: unknown option `source=0123'\n")
        with mock.patch("review_git._run", return_value=old_git):
            self.assertEqual(review_git.marked_generated(self.repo, self.before, ["app.min.js"]), {})

    def test_an_error_of_git_for_the_attributes_stops_the_command(self):
        failed = subprocess.CompletedProcess([], 128, b"", b"fatal: bad thing\n")
        with mock.patch("review_git._run", return_value=failed):
            with self.assertRaisesRegex(review_git.GitError, r"^git check-attr failed: fatal: bad thing$"):
                review_git.marked_generated(self.repo, self.before, ["app.min.js"])


class TestOptions(FixtureCase):
    def test_option_steps_start_at_the_revision(self):
        # A later step on the same file starts from the result of the earlier step. A new file starts from None.
        option = {"text": "Add a constant.", "steps": [
            {"file": "app.py", "text": "Add ONE.", "edits": [{"old": "def f1():\n", "new": "ONE = 100\n\n\ndef f1():\n"}]},
            {"file": "docs/new.md", "text": "Add a file.", "new": "# New\n"},
            {"file": "app.py", "text": "Use ONE.", "edits": [{"old": "ONE = 100\n\n\ndef f1():\n    return 100\n",
                                                             "new": "ONE = 100\n\n\ndef f1():\n    return ONE\n"}]}]}
        head = review_git.blob_at(self.repo, self.r["c4"], "app.py").decode("utf-8")
        first = head.replace("def f1():\n", "ONE = 100\n\n\ndef f1():\n")
        last = first.replace("    return 100\n", "    return ONE\n")
        self.assertEqual(review_git.option_steps(self.repo, self.r["c4"], option),
                         [("app.py", head, first), ("docs/new.md", None, "# New\n"), ("app.py", first, last)])
        self.assertEqual(review_git.option_result(self.repo, self.r["c4"], option), {"app.py": last, "docs/new.md": "# New\n"})

    def test_option_errors(self):
        cases = [
            ({"file": "app.py", "edits": [{"old": "    return 999\n", "new": "x"}]},
             "step 1: edit 1: the old text occurs 0 times in app.py"),
            ({"file": "logo.png", "edits": [{"old": "PNG", "new": "x"}]}, "step 1: logo.png is not a text file"),
            ({"file": "app.py", "new": "x\n"}, "step 1: app.py exists; use edits"),
            ({"file": "old.txt", "edits": [{"old": "x\n", "new": "y\n"}]}, "step 1: old.txt does not exist; use new"),
        ]
        for step, message in cases:
            with self.subTest(message):
                with self.assertRaises(EditError) as caught:
                    review_git.option_result(self.repo, self.r["c4"], {"text": "t", "steps": [dict(step, text="t")]})
                self.assertEqual(str(caught.exception), message)
        new_twice = {"text": "t", "steps": [{"file": "a.txt", "text": "t", "new": "a\n"}, {"file": "a.txt", "text": "t", "new": "b\n"}]}
        with self.assertRaisesRegex(EditError, "^step 2: a.txt exists; use edits$"):
            review_git.option_steps(self.repo, self.r["c4"], new_twice)

    def test_branch_names(self):
        for name in ("f1-and-extra", "team/x", "café"):
            self.assertTrue(review_git.is_branch_name(self.repo, name), name)
        # "@{-1}" is the branch before the last checkout: git expands it, so it is not a name.
        for name in ("a..b", "", "a b", "-x", "HEAD", "x.lock", "@{-1}"):
            self.assertFalse(review_git.is_branch_name(self.repo, name), name)


class TestRefs(FixtureCase):
    def test_default_base_ref(self):
        self.assertEqual(review_git.default_base_ref(self.repo), "main")
        fixture.run_git(self.repo, "update-ref", "refs/remotes/origin/main", self.r["main"])
        self.assertEqual(review_git.default_base_ref(self.repo), "origin/main")
        fixture.run_git(self.repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        self.assertEqual(review_git.default_base_ref(self.repo), "origin/main")

    def test_resolve_and_ancestors(self):
        self.assertEqual(review_git.resolve(self.repo, "feature"), self.r["c4"])
        self.assertTrue(review_git.is_ancestor(self.repo, self.r["base"], self.r["c4"]))
        self.assertFalse(review_git.is_ancestor(self.repo, self.r["c4"], self.r["base"]))
        self.assertEqual(review_git.merge_base(self.repo, self.r["main"], self.r["c4"]), self.r["main"])
        self.assertEqual(review_git.toplevel(os.path.join(self.repo, "docs")), self.repo)

    def test_git_error_has_the_message_of_git(self):
        with self.assertRaises(review_git.GitError) as ctx:
            review_git.git(self.repo, "rev-parse", "--verify", "no-such-ref")
        self.assertIn("no-such-ref", str(ctx.exception))

    def test_the_config_of_the_user_changes_nothing(self):
        home = os.path.join(self.tmp, "home")
        os.mkdir(home)
        with open(os.path.join(home, ".gitconfig"), "w") as f:
            f.write("[diff]\n\texternal = false\n\tnoprefix = true\n[core]\n\tquotePath = true\n")
        with mock.patch.dict(os.environ, {"HOME": home}):
            files = review_git.commit_files(self.repo, self.r["c2"], self.r["c3"])
        self.assertIn("docs/café.md", [f.path for f in files])


class TestPr(FixtureCase):
    def _gh(self):
        payload = {"headRefName": "feature", "headRefOid": self.r["c4"], "baseRefOid": self.r["main"]}
        folder = fixture.fake_gh(self.tmp, payload)
        return mock.patch.dict(os.environ, {"PATH": folder + os.pathsep + os.environ["PATH"]})

    def test_pr_info_with_a_fake_gh(self):
        with self._gh():
            info = review_git.pr_info(self.repo, 5)
        self.assertEqual(info, {"branch": "feature", "head": self.r["c4"], "base_oid": self.r["main"],
                                "base": review_git.merge_base(self.repo, self.r["main"], self.r["c4"])})

    def test_pr_info_fetches_a_head_that_is_not_here(self):
        origin = os.path.join(self.tmp, "origin.git")
        work = os.path.join(self.tmp, "work")
        fixture.run_git(self.tmp, "clone", "--bare", "--quiet", self.repo, origin)
        fixture.run_git(origin, "update-ref", "refs/pull/7/head", self.r["c4"])
        # A file:// URL, so that git sends only what --single-branch asks for (a path would copy all objects).
        fixture.run_git(self.tmp, "clone", "--quiet", "--branch", "main", "--single-branch", "file://" + origin, work)
        with self.assertRaises(subprocess.CalledProcessError):
            fixture.run_git(work, "cat-file", "-e", self.r["c4"])
        with self._gh():
            info = review_git.pr_info(work, 7)
        self.assertEqual(info["head"], self.r["c4"])
        fixture.run_git(work, "cat-file", "-e", self.r["c4"])

    def test_pr_info_raises_when_the_head_stays_missing(self):
        origin = os.path.join(self.tmp, "origin.git")
        work = os.path.join(self.tmp, "work")
        fixture.run_git(self.tmp, "clone", "--bare", "--quiet", self.repo, origin)
        fixture.run_git(self.tmp, "clone", "--quiet", "--branch", "main", "--single-branch", "file://" + origin, work)
        with self._gh():
            with self.assertRaises(review_git.GitError):
                review_git.pr_info(work, 7)

    def _path(self, folder):
        """The environment with the `gh` of `folder` before the other programs."""
        return mock.patch.dict(os.environ, {"PATH": folder + os.pathsep + os.environ["PATH"]})

    def test_pr_state_with_a_fake_gh(self):
        for state in ("OPEN", "CLOSED", "MERGED"):
            with self.subTest(state), self._path(fixture.fake_gh(self.tmp, {"state": state})):
                self.assertEqual(review_git.pr_state(self.repo, 5), state)

    def test_pr_state_raises_when_gh_gives_no_state(self):
        # gh stops with an error (offline, or the user is not logged in), there is no gh, and gh gives an output
        # that is not the state of a PR.
        with self._path(fixture.failing_gh(self.tmp)):
            with self.assertRaisesRegex(review_git.GitError, "^gh pr view 5 failed: error connecting to api.github.com$"):
                review_git.pr_state(self.repo, 5)
        empty = os.path.join(self.tmp, "no-gh")
        os.makedirs(empty)
        with mock.patch.dict(os.environ, {"PATH": empty}):
            with self.assertRaisesRegex(review_git.GitError, "^cannot run gh: "):
                review_git.pr_state(self.repo, 5)
        for payload in ({}, {"state": "DRAFT"}, {"state": None}, {"state": ["MERGED"]}, "MERGED", ["MERGED"], None):
            with self.subTest(payload=payload), self._path(fixture.fake_gh(self.tmp, payload)):
                with self.assertRaisesRegex(review_git.GitError, "^gh pr view 5 failed: its output has no state of the PR$"):
                    review_git.pr_state(self.repo, 5)
        not_json = subprocess.CompletedProcess([], 0, b"not JSON", b"")
        with mock.patch.object(review_git.subprocess, "run", return_value=not_json):
            for read in (review_git.pr_state, review_git.pr_info):
                with self.subTest(read=read.__name__):
                    with self.assertRaisesRegex(review_git.GitError, "^gh pr view 5 failed: its output is not JSON$"):
                        read(self.repo, 5)


class TestWorktree(FixtureCase):
    def test_worktree_of_and_is_clean(self):
        self.assertEqual(review_git.worktree_of(self.repo, "feature"), os.path.realpath(self.repo))
        self.assertIsNone(review_git.worktree_of(self.repo, "main"))
        self.assertTrue(review_git.is_clean(self.repo))
        with open(os.path.join(self.repo, "new.txt"), "w") as f:
            f.write("untracked\n")
        self.assertTrue(review_git.is_clean(self.repo))
        with open(os.path.join(self.repo, "app.py"), "a") as f:
            f.write("# more\n")
        self.assertFalse(review_git.is_clean(self.repo))


class TestIgnoreReviews(FixtureCase):
    def _exclude(self):
        return fixture.run_git(self.repo, "rev-parse", "--path-format=absolute", "--git-path", "info/exclude")

    @staticmethod
    def _read(path):
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_ignore_reviews(self):
        exclude = self._exclude()
        self.assertTrue(review_git.ignore_reviews(self.repo))
        fixture.run_git(self.repo, "check-ignore", "-q", "docs/superpowers/reviews/x")
        self.assertFalse(os.path.exists(os.path.join(self.repo, ".gitignore")))
        with open(exclude, encoding="utf-8") as f:
            content = f.read()
        self.assertEqual(content.splitlines()[-1], "/docs/superpowers/reviews/")
        self.assertFalse(review_git.ignore_reviews(self.repo))
        with open(exclude, encoding="utf-8") as f:
            self.assertEqual(f.read(), content)

    def test_a_file_without_a_final_newline(self):
        exclude = self._exclude()
        os.makedirs(os.path.dirname(exclude), exist_ok=True)
        with open(exclude, "w", encoding="utf-8") as f:
            f.write("*.log")
        self.assertTrue(review_git.ignore_reviews(self.repo))
        with open(exclude, encoding="utf-8") as f:
            self.assertEqual(f.read(), "*.log\n/docs/superpowers/reviews/\n")

    def test_already_ignored_by_the_gitignore(self):
        with open(os.path.join(self.repo, ".gitignore"), "w", encoding="utf-8") as f:
            f.write("/docs/superpowers/\n")
        exclude = self._exclude()
        before = self._read(exclude)
        self.assertFalse(review_git.ignore_reviews(self.repo))
        self.assertEqual(self._read(exclude), before)


if __name__ == "__main__":
    unittest.main()
