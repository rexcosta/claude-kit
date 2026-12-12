"""The parts of a text change, and the edits of a text. Python 3.9, standard library only."""
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from typing import List, Mapping, Optional, Sequence, Tuple

DIFF_OPTIONS = ("--no-color", "--no-ext-diff", "--no-textconv", "-U0", "--inter-hunk-context=0", "--diff-algorithm=histogram", "--indent-heuristic")
# Git settings in the environment that change the diff of two texts: config from `git -c` and GIT_CONFIG_COUNT, and
# GIT_DIFF_OPTS, which replaces -U0. diff_parts removes them (I1).
_USER_SETTINGS = ("GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT", "GIT_DIFF_OPTS")

_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_PIECE = re.compile(r"p([1-9]\d*)(?::([1-9]\d*)-([1-9]\d*))?")


@dataclass(frozen=True)
class Part:
    at: int                 # index (from 0) in the old lines where the change starts
    old: Tuple[str, ...]    # removed lines, with their line ends
    new: Tuple[str, ...]    # added lines, with their line ends


class EditError(ValueError):
    pass


def lines(text: str) -> List[str]:
    """Split after each "\\n" only, and keep the line ends."""
    out = []  # type: List[str]
    start = 0
    while True:
        end = text.find("\n", start)
        if end < 0:
            break
        out.append(text[start:end + 1])
        start = end + 1
    if start < len(text):
        out.append(text[start:])
    return out


def diff_parts(old: str, new: str) -> List[Part]:
    """The runs of changed lines of two texts, sorted by `at`."""
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in (("a", old), ("b", new)):
            with open(os.path.join(tmp, name), "wb") as f:
                f.write(text.encode("utf-8"))
        # No config and no attributes of the user: core.autocrlf or "eol=lf", for example, change the line ends
        # before the diff (I1). Git also does not look for a repository, and its config, above the temporary folder.
        env = {key: value for key, value in os.environ.items() if key not in _USER_SETTINGS}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ATTR_NOSYSTEM="1",
                   GIT_CEILING_DIRECTORIES=os.path.dirname(os.path.realpath(tmp)))
        run = subprocess.run(
            ["git", "--no-pager", "-c", "core.attributesFile=" + os.devnull, "diff", "--no-index", *DIFF_OPTIONS, "a", "b"],
            cwd=tmp, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
    if run.returncode not in (0, 1):
        raise RuntimeError("git diff failed: " + run.stderr.decode("utf-8", "replace").strip())
    old_lines, new_lines = lines(old), lines(new)
    parts = []  # type: List[Part]
    for raw in run.stdout.decode("utf-8", "replace").split("\n"):
        m = _HUNK.match(raw)
        if not m:
            continue
        a, b = int(m.group(1)), int(m.group(2) or "1")
        c, d = int(m.group(3)), int(m.group(4) or "1")
        at = a if b == 0 else a - 1
        n = c if d == 0 else c - 1
        parts.append(Part(at, tuple(old_lines[at:at + b]), tuple(new_lines[n:n + d])))
    parts.sort(key=lambda p: p.at)
    rebuilt = apply_parts(old_lines, parts, {i: len(p.new) for i, p in enumerate(parts)})
    if "".join(rebuilt) != new:
        raise AssertionError("the parts do not rebuild the new text")
    return parts


def apply_parts(old: List[str], parts: Sequence[Part], upto: Mapping[int, int]) -> List[str]:
    """Apply the parts in `upto`; part i keeps only its first upto[i] added lines."""
    out = list(old)
    for i in sorted(upto, key=lambda j: parts[j].at, reverse=True):
        p = parts[i]
        out[p.at:p.at + len(p.old)] = p.new[:upto[i]]
    return out


def parse_piece(ref: str) -> Tuple[int, Optional[int], Optional[int]]:
    """"p3" gives (2, None, None); "p3:5-20" gives (2, 5, 20)."""
    m = _PIECE.fullmatch(ref)
    if not m:
        raise ValueError("not a piece: %r" % (ref,))
    part = int(m.group(1)) - 1
    if m.group(2) is None:
        return part, None, None
    a, b = int(m.group(2)), int(m.group(3))
    if b < a:
        raise ValueError("not a piece: %r" % (ref,))
    return part, a, b


def apply_edits(text: str, edits: Sequence[Mapping[str, str]]) -> str:
    """Replace each `old` text, which must occur exactly once, by its `new` text, in order."""
    for n, edit in enumerate(edits, 1):
        old = edit["old"]
        if old == "":
            raise EditError("edit %d: the old text is empty" % n)
        count, pos = 0, text.find(old)
        while pos >= 0:  # count overlapping matches too
            count += 1
            pos = text.find(old, pos + 1)
        if count != 1:
            raise EditError("edit %d: the old text occurs %d times" % (n, count))
        text = text.replace(old, edit["new"])
    return text
