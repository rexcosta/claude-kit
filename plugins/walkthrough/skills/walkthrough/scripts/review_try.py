"""Run a command, for example the tests of the project, on each option that Claude wrote for a step.
Python 3.9, standard library only."""
import os
import signal
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Sequence, Tuple

import review_file
from review_diff import EditError
from review_file import ReviewError, _option_step_errors
from review_git import GitError, git_bytes, option_result

SHOWN = 15  # the last lines of the output of a command that failed, or that did not end
SHOWN_OK = 3  # the last lines of the output of a command with exit code 0, for example "Ran 13 tests" and "OK"
LIMIT = 600  # the seconds that each run of the command gets, if `try` gets no other time limit


def _stop(proc: "subprocess.Popen[bytes]") -> None:
    """Stop the command, and each program that it started: a test program can start other programs, and they use
    the copy of the files. The programs are in the process group of this script, as before there was a time limit.
    Thus, a program that stops the process group of this script also stops them, and `ps` finds them here."""
    try:
        listed = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL).stdout.decode("ascii", "replace")
    except OSError:
        listed = ""
    started = {}  # type: Dict[int, List[int]]
    for row in listed.split("\n"):
        fields = row.split()
        if len(fields) == 2 and fields[0].isdigit() and fields[1].isdigit():
            started.setdefault(int(fields[1]), []).append(int(fields[0]))
    found, todo = [], list(started.get(proc.pid, []))
    while todo:
        pid = todo.pop()
        found.append(pid)
        todo.extend(started.get(pid, []))
    proc.kill()  # first the command, so that it starts no other program
    for pid in found:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass  # the program ended


def _run(repo: str, head: str, files: Optional[Dict[str, str]], command: Sequence[str],
         limit: Optional[int] = None) -> Tuple[Optional[int], List[str]]:
    """Run `command` in a new folder that has the files of `head`, with `files` written on top of them.
    Return the exit code and the lines of the output. If the command does not end in `limit` seconds, stop it:
    then the exit code is None, and the lines are its output until then. With 0 or None, there is no time limit."""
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
            proc = subprocess.Popen(list(command), cwd=tree, env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        except OSError as e:
            raise ReviewError("Cannot run %s: %s" % (command[0], e))
        code = None  # type: Optional[int]
        try:
            output, _ = proc.communicate(timeout=limit or None)
            code = proc.returncode
        except subprocess.TimeoutExpired:
            _stop(proc)
            try:
                output, _ = proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:  # a program that `ps` did not give keeps the output open
                output = b""
    return code, output.decode("utf-8", "replace").rstrip("\n").split("\n")


def _result(name: str, code: Optional[int], output: List[str], limit: Optional[int] = None) -> List[str]:
    lines = [line for line in output if line.strip()]
    if code is None:
        result = "no result after %d second%s" % (limit or 0, "" if limit == 1 else "s")
    else:
        result = "exit code %d" % code
    return ["%s: %s" % (name, result)] + ["  " + line for line in lines[-(SHOWN_OK if code == 0 else SHOWN):]]


def try_options(review: Dict[str, Any], repo: str, new: Any, command: Sequence[str],
                limit: Optional[int] = LIMIT) -> Tuple[List[str], bool]:
    """Run `command` on the last commit of the branch, and then on each option with steps in `new` (a file for
    `reply`). Each run has its own copy of the files: the worktree of the branch does not change.
    Each run gets `limit` seconds (refer to `_run`). If the run on the last commit of the branch does not end, the
    command does not run on the options.
    Return (lines, True if a run of an option failed, or if a run did not end)."""
    command = [word for word in command if word != "--"] if command[:1] == ["--"] else list(command)
    if not command:
        raise ReviewError("Give the command after --, for example: try FOLDER FILE -- python3 -m unittest discover -s tests")
    if not isinstance(new, dict) or not new:
        raise ReviewError('The file must be an object with the entry of each item: {"c1.s1": {"options": […]}}.')
    head = review["branch"]["head"]
    kinds = review_file.item_kinds(review)
    code, output = _run(repo, head, None, command, limit)
    lines = _result("The last commit of the branch (%s)" % head[:7], code, output, limit)
    if code is None:
        lines.append("The command does not end before the options. Correct the command, or give a larger time limit.")
        return lines, True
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
            run_code, run_output = _run(repo, head, files, command, limit)
            lines.extend(_result(name, run_code, run_output, limit))
            failed = failed or run_code != 0
    if not count:
        lines.append("The file has no options with steps.")
    return lines, failed
