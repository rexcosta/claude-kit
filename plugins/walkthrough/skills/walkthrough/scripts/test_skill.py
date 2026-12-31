"""Tests of the text of the skill: the script commands of SKILL.md agree with its `allowed-tools` rules.

Claude Code replaces ${CLAUDE_SKILL_DIR} in the text of the skill and in the rules with the folder of the skill. A
command that starts with the text of a rule needs no approval in the turn that starts the skill. Thus a command of the
text that does not agree with its rule brings the question for approval back, with no error.

The rules are only for the commands that read git and write into the review folder. `try` does a command that
Claude gives, `apply` writes into the files of the branch, and `reword` makes new commits: these three commands
must have no rule, and no rule can end with the script and `*` only.

Run them from the repository folder:
    python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
"""
import argparse
import os
import re
import unittest

import walkthrough

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.join(HERE, "..", "SKILL.md")
WALKTHROUGH = 'python3 -I "${CLAUDE_SKILL_DIR}/scripts/walkthrough.py"'
CHECK_PAGE = 'python3 "${CLAUDE_SKILL_DIR}/scripts/check_page.py"'
# The commands of walkthrough.py that need no approval in the turn that starts the skill, and the commands that
# always obey the settings of the user
FREE = ["start", "parts", "steps", "build", "answers", "update", "reply", "status", "show", "check"]
ASK = ["apply", "try", "reword"]
# A python3 command of the text that names one of the two scripts, to the end of the name of the script
COMMAND = re.compile(r'python3 [^\n`]*?(?:walkthrough|check_page)\.py"?')


def front_and_body():
    """The frontmatter of SKILL.md (the text between the two `---` lines) and the text after it."""
    with open(SKILL, encoding="utf-8") as f:
        text = f.read()
    _, front, body = text.split("---\n", 2)
    return front, body


class SkillTextTest(unittest.TestCase):
    def test_each_script_command_agrees_with_an_allowed_tool(self):
        front, body = front_and_body()
        rules = re.search(r"^allowed-tools:\n((?:  - .*\n)+)", front, re.M)
        self.assertIsNotNone(rules, "no allowed-tools list in the frontmatter")
        self.assertEqual(rules.group(1).splitlines(),
                         ["  - Bash(%s %s *)" % (WALKTHROUGH, name) for name in FREE] + ["  - Bash(%s *)" % CHECK_PAGE])
        self.assertNotIn("<skill>", body)
        commands = COMMAND.findall(body)
        self.assertEqual([c for c in commands if c not in (WALKTHROUGH, CHECK_PAGE)], [])
        self.assertEqual((commands.count(WALKTHROUGH), commands.count(CHECK_PAGE)), (26, 2))

    def test_each_command_of_the_script_has_a_rule_or_asks(self):
        # Each command of walkthrough.py is in FREE or in ASK: a new command gets a decision. The text of the skill
        # uses each of these commands, and no other command.
        parser = walkthrough.make_parser()
        names = next(list(action.choices) for action in parser._actions if isinstance(action, argparse._SubParsersAction))
        self.assertEqual(sorted(names), sorted(FREE + ASK))
        _, body = front_and_body()
        used = re.findall(re.escape(WALKTHROUGH) + r" ([a-z]+)", body)
        self.assertEqual(sorted(set(used)), sorted(FREE + ASK))


if __name__ == "__main__":
    unittest.main()
