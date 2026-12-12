"""Run a command, for example the tests of the project, on each option that Claude wrote for a step.
Python 3.9, standard library only."""
import os
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Sequence, Tuple

import review_file
from review_diff import EditError
from review_file import ReviewError, _option_step_errors
from review_git import GitError, git_bytes, option_result

SHOWN = 15  # the last lines of the output of a command that failed
SHOWN_OK = 3  # the last lines of the output of a command with exit code 0, for example "Ran 13 tests" and "OK"


def _run(repo: str, head: str, files: Optional[Dict[str, str]], command: Sequence[str]) -> Tuple[int, List[str]]:
    """Run `command` in a new folder that has the files of `head`, with `files` written on top of them.
    Return the exit code and the lines of the output."""
    with tempfile.TemporaryDirectory() as tmp:
        tree = os.path.join(tmp, "tree")
        os.makedirs(tree)
        archive = git_bytes(repo, "archive", "--format=tar", head)
        subprocess.run(["tar", "-xf", "-"], cwd=tree, input=archive, check=True)
        for path, text in (files or {}).items():
            full = os.path.join(tree, *path.split("/"))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        try:
            run = subprocess.run(list(command), cwd=tree, env=env, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        except OSError as e:
            raise ReviewError("Cannot run %s: %s" % (command[0], e))
    return run.returncode, run.stdout.decode("utf-8", "replace").rstrip("\n").split("\n")


def _result(name: str, code: int, output: List[str]) -> List[str]:
    lines = [line for line in output if line.strip()]
    return ["%s: exit code %d" % (name, code)] + ["  " + line for line in lines[-(SHOWN_OK if code == 0 else SHOWN):]]


def try_options(review: Dict[str, Any], repo: str, new: Any, command: Sequence[str]) -> Tuple[List[str], bool]:
    """Run `command` on the last commit of the branch, and then on each option with steps in `new` (a file for
    `reply`). Each run has its own copy of the files: the worktree of the branch does not change.
    Return (lines, True if a run of an option failed)."""
    command = [word for word in command if word != "--"] if command[:1] == ["--"] else list(command)
    if not command:
        raise ReviewError("Give the command after --, for example: try FOLDER FILE -- python3 -m unittest discover -s tests")
    if not isinstance(new, dict) or not new:
        raise ReviewError('The file must be an object with the entry of each item: {"c1.s1": {"options": […]}}.')
    head = review["branch"]["head"]
    kinds = review_file.item_kinds(review)
    code, output = _run(repo, head, None, command)
    lines = _result("The last commit of the branch (%s)" % head[:7], code, output)
    if code != 0:
        lines.append("The command fails before the options. Correct the command, or tell the user.")
    failed, count = False, 0
    for item_id, entry in new.items():
        options = entry.get("options") if isinstance(entry, dict) else None
        if kinds.get(item_id) != "step" or not isinstance(options, list):
            continue
        for n, option in enumerate(options, 1):
            name = "%s option %d" % (item_id, n)
            count += 1
            errors = ["%s: not an object" % name] if not isinstance(option, dict) else _option_step_errors(name, option)
            if not errors:
                try:
                    files = option_result(repo, head, option)
                except EditError as e:
                    errors = ["%s %s" % (name, e)]
            if errors:
                lines.extend("error: " + line for line in errors)
                failed = True
                continue
            run_code, run_output = _run(repo, head, files, command)
            lines.extend(_result(name, run_code, run_output))
            failed = failed or run_code != 0
    if not count:
        lines.append("The file has no options with steps.")
    return lines, failed
