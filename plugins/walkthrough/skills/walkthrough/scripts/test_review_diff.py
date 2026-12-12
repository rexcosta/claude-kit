"""Tests of review_diff.py: the parts of a text change, and the edits of a text. These tests need git.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts -p test_review_diff.py
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fixture  # noqa: E402
from review_diff import EditError, Part, apply_edits, apply_parts, diff_parts, lines, parse_piece  # noqa: E402

TEN_OLD = "".join("%d\n" % i for i in range(1, 11))
TEN_NEW = TEN_OLD.replace("2\n", "two\n", 1).replace("4\n", "4\n4a\n4b\n", 1).replace("8\n", "", 1)
TEN_PARTS = [Part(1, ("2\n",), ("two\n",)), Part(4, (), ("4a\n", "4b\n")), Part(7, ("8\n",), ())]


class ReviewDiffTest(unittest.TestCase):
    def test_lines_split_only_after_newline(self):
        self.assertEqual(lines("a\r\nb c\x0cd\ne"), ["a\r\n", "b c\x0cd\n", "e"])
        self.assertEqual(lines(""), [])
        self.assertEqual(lines("\n"), ["\n"])
        self.assertEqual(lines("a\u2028b\n"), ["a\u2028b\n"])

    def test_the_parts_of_a_change(self):
        self.assertEqual(diff_parts(TEN_OLD, TEN_NEW), TEN_PARTS)

    def test_parts_rebuild_the_new_text_exactly(self):
        pairs = [("a\nb", "a\nc"), ("a\r\nb\r\n", "a\r\nB\r\n"), ("x\ty\n", "x\t\ty\n"),
                 ("", "new\n"), ("gone\n", ""), ("one\ntwo\u2028two\x0c\tthree", "one\nTWO\u2028two\x0c\tthree")]
        for old, new in pairs:
            with self.subTest(old=old, new=new):
                ps = diff_parts(old, new)
                upto = {i: len(p.new) for i, p in enumerate(ps)}
                self.assertEqual("".join(apply_parts(lines(old), ps, upto)), new)

    def test_the_same_text_has_no_parts(self):
        self.assertEqual(diff_parts("a\n", "a\n"), [])

    def test_a_prefix_of_the_added_lines(self):
        old = "a\nb\nc\n"
        ps = diff_parts(old, "a\n1\n2\n3\nc\n")
        self.assertEqual(apply_parts(lines(old), ps, {0: 2}), ["a\n", "1\n", "2\n", "c\n"])
        self.assertEqual(apply_parts(lines(old), ps, {0: 0}), ["a\n", "c\n"])
        self.assertEqual(apply_parts(lines(old), ps, {}), lines(old))

    def test_parse_piece(self):
        self.assertEqual(parse_piece("p1"), (0, None, None))
        self.assertEqual(parse_piece("p3:5-20"), (2, 5, 20))
        self.assertEqual(parse_piece("p2:4-4"), (1, 4, 4))
        for bad in ["p0", "p1:0-3", "p1:4-3", "x1", "p1:2", "p1:2-"]:
            with self.subTest(ref=bad):
                with self.assertRaises(ValueError):
                    parse_piece(bad)

    def test_apply_edits(self):
        self.assertEqual(apply_edits("a b a", [{"old": "b", "new": "c"}]), "a c a")
        self.assertEqual(apply_edits("a", [{"old": "a", "new": "b"}, {"old": "b", "new": "c"}]), "c")
        with self.assertRaises(EditError) as cm:
            apply_edits("a b a", [{"old": "a", "new": "x"}])
        self.assertEqual(str(cm.exception), "edit 1: the old text occurs 2 times")
        with self.assertRaises(EditError) as cm:
            apply_edits("aaa", [{"old": "aa", "new": "b"}])
        self.assertEqual(str(cm.exception), "edit 1: the old text occurs 2 times")
        with self.assertRaises(EditError) as cm:
            apply_edits("a b a", [{"old": "z", "new": "x"}])
        self.assertEqual(str(cm.exception), "edit 1: the old text occurs 0 times")
        with self.assertRaises(EditError) as cm:
            apply_edits("a b a", [{"old": "b", "new": "c"}, {"old": "", "new": "x"}])
        self.assertEqual(str(cm.exception), "edit 2: the old text is empty")

    def test_the_git_config_of_the_user_changes_nothing(self):
        # No config, attributes, or git setting of the user changes the parts (I1). With core.autocrlf, for example,
        # git makes CRLF into LF before the diff: a change of line ends is lost, and the parts do not rebuild the text.
        pairs = [(TEN_OLD, TEN_NEW, TEN_PARTS),
                 ("a\r\nb\r\n", "a\nb\n", [Part(0, ("a\r\n", "b\r\n"), ("a\n", "b\n"))]),
                 ("x\n", "x\r\n", [Part(0, ("x\n",), ("x\r\n",))]),
                 ("a\r\nb\r\nc\r\n", "a\nb\r\nc\r\n", [Part(0, ("a\r\n",), ("a\n",))])]
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp)

            def write(name, text):
                path = os.path.join(tmp, name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w") as f:
                    f.write(text)
                return path

            diff = "[diff]\n\talgorithm = myers\n\tinterHunkContext = 10\n\tnoprefix = true\n\texternal = false\n[color]\n\tdiff = always\n"
            empty = write("empty", "")
            write("xdg/git/attributes", "* text eol=lf\n")
            repo = os.path.join(tmp, "repo")  # a repository around the temporary folder of the diff
            os.makedirs(os.path.join(repo, "tmp"))
            fixture.run_git(repo, "init", "--quiet")
            fixture.run_git(repo, "config", "core.autocrlf", "true")
            settings = [
                ("diff and color", {"GIT_CONFIG_GLOBAL": write("diff", diff)}, None),
                ("core.autocrlf=input", {"GIT_CONFIG_GLOBAL": write("input", diff + "[core]\n\tautocrlf = input\n")}, None),
                ("core.autocrlf=true", {"GIT_CONFIG_GLOBAL": write("true", "[core]\n\tautocrlf = true\n")}, None),
                ("core.attributesFile", {"GIT_CONFIG_GLOBAL": write("attributes", "[core]\n\tattributesFile = %s\n"
                                                                    % write("lf", "* text eol=lf\n"))}, None),
                ("the default attributes file", {"GIT_CONFIG_GLOBAL": empty, "XDG_CONFIG_HOME": os.path.join(tmp, "xdg")}, None),
                ("GIT_CONFIG_COUNT", {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.autocrlf", "GIT_CONFIG_VALUE_0": "true"}, None),
                ("GIT_CONFIG_PARAMETERS", {"GIT_CONFIG_PARAMETERS": "'core.autocrlf'='true'"}, None),
                ("GIT_DIFF_OPTS", {"GIT_DIFF_OPTS": "--unified=3"}, None),
                ("a repository around the temporary folder", {"GIT_CONFIG_GLOBAL": empty}, os.path.join(repo, "tmp")),
            ]
            for name, env, temp in settings:
                with self.subTest(name), mock.patch.dict(os.environ, env), \
                        mock.patch.object(tempfile, "tempdir", temp or tempfile.gettempdir()):
                    for old, new, parts in pairs:
                        self.assertEqual(diff_parts(old, new), parts, repr((old, new)))


if __name__ == "__main__":
    unittest.main()
