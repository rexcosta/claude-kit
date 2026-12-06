"""Tests of the page template. These tests do not open a browser.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/flow-tree/skills/flow-tree/scripts
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "flow-tree-template.html")

# A tag that loads a file from a server (a link <a> does not load a file), a CSS @import,
# or a CSS url() to a server.
LOAD = re.compile(r"<(?!a\b)[a-z]+\b[^>\n]*\b(?:href|src)\s*=\s*[\"']?(?:https?:)?//[^\s\"'>]*"
                  r"|@import\b[^;\n]*"
                  r"|url\(\s*[\"']?(?:https?:)?//[^)\n]*", re.I)


class TemplateTest(unittest.TestCase):
    def test_the_template_loads_nothing_from_the_network(self):
        with open(TEMPLATE, encoding="utf-8") as f:
            loads = LOAD.findall(f.read())
        self.assertEqual(loads, [])


if __name__ == "__main__":
    unittest.main()
