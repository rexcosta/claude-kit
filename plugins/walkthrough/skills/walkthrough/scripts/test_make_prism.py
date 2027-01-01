"""Tests of make_prism.py, which makes assets/prism.js from the npm package of Prism.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts

The last test compares assets/prism.js with the output of make_prism.py. It runs only when the environment variable
PRISM_TGZ gives the path of the package (prismjs-<version>.tgz, with VERSION of make_prism.py).
"""
import contextlib
import io
import json
import os
import re
import tarfile
import tempfile
import unittest

import make_prism

PARTS = {"package/components/prism-core.min.js": "var Prism={};",
         "package/components/prism-markup.min.js": "Prism.languages.markup={};"}
LICENSE = "MIT LICENSE\n\nCopyright (c) Test\n"
WRONG = "sha512-" + "A" * 86 + "=="


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def fake_tarball(folder, version="9.9.9", files=None):
    """Write a small package of Prism into `folder`. `files` adds members or replaces them (a value of None removes
    a member). Return the path of the package and its sha512 integrity."""
    members = {"package/package.json": json.dumps({"version": version}), "package/LICENSE": LICENSE, **PARTS}
    for name, text in (files or {}).items():
        if text is None:
            members.pop(name, None)
        else:
            members[name] = text
    path = os.path.join(folder, "prismjs-%s.tgz" % version)
    with tarfile.open(path, "w:gz") as tar:
        for name, text in members.items():
            data = text.encode("utf-8")
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    with open(path, "rb") as f:
        return path, make_prism.integrity(f.read())


class MakePrismTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def test_integrity_is_the_sha512_in_base64(self):
        self.assertEqual(make_prism.integrity(b""), "sha512-z4PhNX7vuL3xVChQ1m2AB9Yg5AULVxXcg/SpIdNs6c5H0NE8XYXysP+DGNKHfuwvY7kxvUdBeoGlODJ6+SfaPg==")

    def test_make_joins_the_parts_after_the_header(self):
        path, sha = fake_tarball(self.tmp)
        text = make_prism.make(path, "9.9.9", sha, ("core", "markup"))
        self.assertTrue(text.startswith("/*! Prism 9.9.9"))
        self.assertIn(sha, text)
        self.assertIn("Copyright (c) Test", text)
        self.assertIn("core, markup.", text)
        self.assertTrue(text.endswith("*/\nvar Prism={};\nPrism.languages.markup={};\n"))

    def test_make_keeps_the_sequence_of_the_parts(self):
        path, sha = fake_tarball(self.tmp)
        text = make_prism.make(path, "9.9.9", sha, ("markup", "core"))
        self.assertIn("markup, core.", text)
        self.assertTrue(text.endswith("*/\nPrism.languages.markup={};\nvar Prism={};\n"))

    def test_make_refuses_another_sha512(self):
        path, _ = fake_tarball(self.tmp)
        with self.assertRaises(ValueError) as cm:
            make_prism.make(path, "9.9.9", WRONG, ("core", "markup"))
        self.assertIn("sha512", str(cm.exception))

    def test_make_refuses_another_version(self):
        path, sha = fake_tarball(self.tmp, version="9.9.8")
        with self.assertRaises(ValueError) as cm:
            make_prism.make(path, "9.9.9", sha, ("core", "markup"))
        self.assertIn("version", str(cm.exception))

    def test_make_needs_each_part(self):
        path, sha = fake_tarball(self.tmp)
        with self.assertRaises(ValueError) as cm:
            make_prism.make(path, "9.9.9", sha, ("core", "python"))
        self.assertIn("prism-python.min.js", str(cm.exception))

    def test_make_refuses_a_comment_end_in_the_license(self):
        path, sha = fake_tarball(self.tmp, files={"package/LICENSE": "MIT */ LICENSE\n"})
        with self.assertRaises(ValueError) as cm:
            make_prism.make(path, "9.9.9", sha, ("core", "markup"))
        self.assertIn("*/", str(cm.exception))

    def test_main_writes_the_asset(self):
        path, sha = fake_tarball(self.tmp)
        out = os.path.join(self.tmp, "prism.js")
        old = (make_prism.ASSET, make_prism.VERSION, make_prism.INTEGRITY, make_prism.PARTS)
        make_prism.ASSET, make_prism.VERSION, make_prism.INTEGRITY, make_prism.PARTS = out, "9.9.9", sha, ("core",)
        stdout, stderr = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                self.assertEqual(make_prism.main([path]), 0)
                self.assertEqual(make_prism.main([os.path.join(self.tmp, "none.tgz")]), 1)
        finally:
            make_prism.ASSET, make_prism.VERSION, make_prism.INTEGRITY, make_prism.PARTS = old
        self.assertTrue(read(out).endswith("*/\nvar Prism={};\n"))
        self.assertTrue(stdout.getvalue().startswith("Wrote %s (" % out))
        self.assertTrue(stderr.getvalue().startswith("Error: "))

    def test_the_asset_is_the_prism_of_make_prism(self):
        # The version and the sha512 are only in make_prism.py: for a new version of Prism, this test does not change.
        text = read(make_prism.ASSET)
        self.assertRegex(make_prism.VERSION, r"^\d+\.\d+\.\d+$")
        self.assertTrue(text.startswith("/*! Prism %s: made by make_prism.py from the npm package prismjs %s\n"
                                        % (make_prism.VERSION, make_prism.VERSION)))
        for words in ("(prismjs-%s.tgz, %s)." % (make_prism.VERSION, make_prism.INTEGRITY),
                      "The files components/prism-<part>.min.js, without changes, in this sequence:\n    %s.\n" % ", ".join(make_prism.PARTS),
                      "Copyright (c) 2012 Lea Verou"):
            self.assertIn(words, text)
        self.assertGreater(len(text), 65000)

    def test_the_yaml_part_is_before_the_markdown_part(self):
        # The Markdown part makes its rule for the YAML at the start of a file when it loads, from the YAML rules
        # that are there at that time. With the YAML part after it, that YAML had no colors.
        parts = make_prism.PARTS
        self.assertLess(parts.index("yaml"), parts.index("markdown"))
        text = read(make_prism.ASSET)
        self.assertLess(text.index(".languages.yaml="), text.index(".languages.markdown="))

    def test_the_texts_of_the_plugin_name_the_version_of_the_asset(self):
        # README.md and SKILL.md tell the version of Prism to a person. After a new version in make_prism.py, this
        # test fails until the two texts have the new version.
        plugin = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")
        for path in (os.path.join(plugin, "README.md"), os.path.join(plugin, "skills", "walkthrough", "SKILL.md")):
            with self.subTest(os.path.basename(path)):
                versions = set(re.findall(r"Prism (\d+\.\d+\.\d+)", read(path)))
                self.assertEqual(versions, {make_prism.VERSION})

    @unittest.skipUnless(os.environ.get("PRISM_TGZ"), "PRISM_TGZ is not set")
    def test_the_asset_is_the_output_of_make(self):
        self.assertEqual(make_prism.make(os.environ["PRISM_TGZ"]), read(make_prism.ASSET))


if __name__ == "__main__":
    unittest.main()
