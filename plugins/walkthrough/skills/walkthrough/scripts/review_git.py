"""Read a git repository for the walkthrough skill: commits, files of a commit, PRs. Python 3.9, standard library only."""
import json
import os
import subprocess
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from review_diff import EditError, Part, apply_edits, diff_parts

# The names of the generated files. In a review with format 3, the attribute ATTRIBUTE of a file tells it first.
GENERATED = frozenset({"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "Cargo.lock", "poetry.lock",
                       "Gemfile.lock", "go.sum", "composer.lock", "Podfile.lock", "Package.resolved"})
# The attribute of `.gitattributes` that tells GitHub which files are generated files
ATTRIBUTE = "linguist-generated"
REVIEWS_PATH = "docs/superpowers/reviews/"
# How diff-tree finds the files that a commit gives a new path. The two values are the defaults of git. They are in
# the command, because diff.renameLimit in the config of the user changes the files that git finds.
FIND_RENAMES = ("--find-renames=50%", "-l1000")
# The number of paths of an entry of diff-tree, for each status that the commands of the scripts can get: a file with
# a new path (R) has its old path and its new path. C (a copy) also has two paths, but no command asks for copies.
_PATHS = {"A": 1, "D": 1, "M": 1, "T": 1, "R": 2}
_ZERO = "0" * 40
# What `parts`, `check`, and `build` tell for a commit when git gave its warning about too many files (_SKIPPED)
NOT_COMPARED = ("git did not compare the texts of the files of this commit, because the commit adds and removes too "
                "many files. A file with a new path and a different text shows as a removed file and a new file.")
# A part of that warning of git: "exhaustive rename detection was skipped due to too many files." An older git wrote
# "inexact" as the first word. The warning is in English only with LC_ALL=C.
_SKIPPED = b"rename detection was skipped"
# The states of a PR that gh gives. The branch of a merged or closed PR gets no changes from a review.
PR_STATES = ("OPEN", "CLOSED", "MERGED")


class GitError(RuntimeError):
    pass


@dataclass(frozen=True)
class Commit:
    sha: str
    parents: Tuple[str, ...]
    subject: str
    message: str            # the whole message, without the newline at the end


@dataclass(frozen=True)
class FileDiff:
    path: str
    status: str             # "A", "M", "D" or "T", from diff-tree; "R" for a file with a new path
    old: Optional[str]      # the text before; None when there is no file, or for a summary file
    new: Optional[str]
    parts: Tuple[Part, ...]  # a summary file has one empty part: (Part(0, (), ()),)
    summary: Optional[str]
    mode: Optional[str]     # "100644 → 100755" when both the mode and the text change
    old_path: Optional[str] = None  # for status R: the path before the commit, where `old` comes from


def _run(repo: str, args: Tuple[str, ...], data: Optional[bytes] = None,
         literal: bool = True, env: Optional[Mapping[str, str]] = None) -> "subprocess.CompletedProcess[bytes]":
    magic = ["--literal-pathspecs"] if literal else []  # check-ignore rejects pathspec magic
    try:
        return subprocess.run(
            ["git", *magic, "-c", "core.quotePath=false", "-C", repo, *args],
            input=data if data is not None else b"", env=dict(os.environ, **env) if env else None, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as e:
        raise GitError("cannot run git: %s" % e)


def _done(repo: str, args: Tuple[str, ...], data: Optional[bytes] = None,
          env: Optional[Mapping[str, str]] = None) -> "subprocess.CompletedProcess[bytes]":
    """Run git, and raise GitError with the message of git if its exit code is not 0."""
    run = _run(repo, args, data, env=env)
    if run.returncode != 0:
        raise GitError("git %s failed: %s" % (" ".join(args), run.stderr.decode("utf-8", "replace").strip()))
    return run


def git_bytes(repo: str, *args: str, env: Optional[Mapping[str, str]] = None) -> bytes:
    return _done(repo, args, env=env).stdout


def git(repo: str, *args: str, data: Optional[bytes] = None, env: Optional[Mapping[str, str]] = None) -> str:
    """Run git in `repo`; return stdout as text (the newline at the end stays). `env` is added to the environment."""
    return _done(repo, args, data, env).stdout.decode("utf-8", "replace")


def _ok(repo: str, *args: str, literal: bool = True) -> bool:
    return _run(repo, args, literal=literal).returncode == 0


def toplevel(path: str) -> str:
    return os.path.realpath(git(path, "rev-parse", "--show-toplevel").strip())


def resolve(repo: str, rev: str) -> str:
    return git(repo, "rev-parse", "--verify", "--quiet", rev + "^{commit}").strip()


def is_ancestor(repo: str, a: str, b: str) -> bool:
    return _ok(repo, "merge-base", "--is-ancestor", a, b)


def merge_base(repo: str, a: str, b: str) -> str:
    return git(repo, "merge-base", a, b).strip()


def default_base_ref(repo: str) -> str:
    candidates = []  # type: List[str]
    run = _run(repo, ("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD"))
    if run.returncode == 0:
        candidates.append(run.stdout.decode("utf-8").strip())
    candidates += ["origin/main", "origin/master", "main", "master"]
    for name in candidates:
        if name and _ok(repo, "rev-parse", "--verify", "--quiet", name + "^{commit}"):
            return name
    raise GitError("no base branch found (tried origin/HEAD, origin/main, origin/master, main, master)")


def commits(repo: str, base: str, head: str, exclude: Sequence[str] = ()) -> List[Commit]:
    """The commits of base..head that are not in the history of a commit of `exclude`, oldest first, merges included."""
    out = git(repo, "-c", "i18n.logOutputEncoding=UTF-8", "log", "--no-show-signature", "--reverse", "--topo-order", "--format=%H%x00%P%x00%B%x01", base + ".." + head,
              *("^" + sha for sha in exclude))
    found = []  # type: List[Commit]
    for record in out.split("\x01"):
        record = record.lstrip("\n")
        if not record:
            continue
        sha, parents, body = record.split("\x00", 2)
        message = body.rstrip("\n")
        found.append(Commit(sha, tuple(parents.split()), message.split("\n", 1)[0], message))
    return found


def blob_at(repo: str, rev: str, path: str) -> Optional[bytes]:
    """The bytes of a file at a revision, or None if the file does not exist there."""
    run = _run(repo, ("cat-file", "blob", "%s:%s" % (rev, path)))
    return run.stdout if run.returncode == 0 else None


def _raw_entries(repo: str, parent: str, commit: str, renames: bool,
                 notes: Optional[List[str]] = None) -> List[Tuple[str, str, str, str, str, str, Optional[str]]]:
    """The entries of diff-tree: (path, status, old mode, new mode, old sha, new sha, old path). The old path is
    None, but not for a file with a new path (status R), which diff-tree gives only with `renames`.
    Raise GitError for an entry with a status that is not in _PATHS, or with no paths.
    If `notes` is a list, add NOT_COMPARED to it when git gave its warning about too many files: above the limit of
    FIND_RENAMES, git compares no texts, and gives only the files that keep all their text as files with a new path."""
    find = FIND_RENAMES if renames else ("--no-renames",)
    run = _done(repo, ("diff-tree", "-r", "-z", *find, "--raw", parent, commit), env={"LC_ALL": "C"})
    if notes is not None and _SKIPPED in run.stderr:
        notes.append(NOT_COMPARED)
    out = run.stdout.decode("utf-8", "replace")
    fields = out.split("\x00")
    if fields[-1] == "":  # a NUL ends each field
        fields.pop()
    entries = []  # type: List[Tuple[str, str, str, str, str, str, Optional[str]]]
    i = 0
    while i < len(fields):
        meta = fields[i].split(" ")
        status = meta[4][:1] if len(meta) == 5 and meta[0].startswith(":") else ""
        paths = _PATHS.get(status, 0)
        if not paths or i + paths >= len(fields):
            # With a number of paths that is not known, each later entry would come from the wrong fields, or not at
            # all: a file of the commit would not be in the review, and no check of the scripts can find that.
            raise GitError("git diff-tree gave an entry that the scripts cannot read, for commit %s: %s"
                           % (commit[:7], fields[i]))
        om, nm, osha, nsha = meta[0][1:], meta[1], meta[2], meta[3]
        if paths == 2:  # "R098", then two paths: the old path and the new path
            entries.append((fields[i + 2], status, om, nm, osha, nsha, fields[i + 1]))
        else:
            entries.append((fields[i + 1], status, om, nm, osha, nsha, None))
        i += 1 + paths
    return entries


def _blob(repo: str, sha: str) -> Optional[bytes]:
    return None if sha == _ZERO else git_bytes(repo, "cat-file", "blob", sha)


def _text(data: bytes) -> Optional[str]:
    if b"\x00" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def marked_generated(repo: str, source: str, paths: Sequence[str]) -> Dict[str, bool]:
    """What the `.gitattributes` files of the commit `source` tell about each path with ATTRIBUTE: True for a
    generated file, and False for a file that is not a generated file. A path with no value is not in the result.
    The files of the worktree give no value. `info/attributes` of the repository and the attributes file of the user
    give values, as for each command of git.
    `git check-attr --source` is from git 2.40. With an older git, the result is empty."""
    if not paths:
        return {}
    data = b"".join(path.encode("utf-8") + b"\x00" for path in paths)
    run = _run(repo, ("check-attr", "--source=" + source, "-z", "--stdin", ATTRIBUTE), data)
    if run.returncode == 129:  # the exit code of git for an option that it does not know
        return {}
    if run.returncode != 0:
        raise GitError("git check-attr failed: %s" % run.stderr.decode("utf-8", "replace").strip())
    fields = run.stdout.decode("utf-8", "replace").split("\x00")  # path, attribute, value, for each path
    found = {}  # type: Dict[str, bool]
    for path, value in zip(fields[0::3], fields[2::3]):
        if value in ("set", "true"):
            found[path] = True
        elif value in ("unset", "false"):
            found[path] = False
    return found


def commit_files(repo: str, parent: str, commit: str, renames: bool = False, base: Optional[str] = None,
                 notes: Optional[List[str]] = None) -> List[FileDiff]:
    """The files that `commit` changes from `parent`, sorted by path, with parts or a summary.
    With `renames`, a file that git finds at a new path is one file (status R, with `old_path`): its parts are the
    changes from the text at the old path, and the old path is not a file of the commit. Without `renames`, it is
    two files: the old path with all its lines removed (D), and the new path with all its lines added (A).
    With `base`, the base commit of a review with format 3, the `.gitattributes` files of that commit tell which
    text files are generated files (refer to `marked_generated`). The commits of the review cannot change them.
    With `base`, the summary of a link or of a submodule that has only a new path also tells `no other changes`.
    If `notes` is a list, add the notes about the files of the commit to it (refer to `_raw_entries`)."""
    entries = sorted(_raw_entries(repo, parent, commit, renames, notes), key=lambda e: e[0])
    marked = marked_generated(repo, base, [e[0] for e in entries]) if base else {}
    files = []  # type: List[FileDiff]
    for path, status, om, nm, osha, nsha, old_path in entries:
        has_old, has_new = om != "000000", nm != "000000"
        mode = "%s → %s" % (om, nm) if has_old and has_new and om != nm else None

        def summary_file(summary: str) -> None:
            files.append(FileDiff(path, status, None, None, (Part(0, (), ()),), summary, mode, old_path))

        moved = bool(base) and has_old and osha == nsha and om == nm  # only a new path, in a review with format 3
        if "120000" in (om, nm):
            summary_file("symbolic link, no other changes" if moved else "symbolic link")
        elif "160000" in (om, nm) and moved:
            summary_file("submodule %s, no other changes" % nsha[:7])
        elif "160000" in (om, nm):
            summary_file("submodule %s → %s" % (osha[:7] if has_old else "none", nsha[:7] if has_new else "none"))
        elif has_old and has_new and osha == nsha:  # the same content: a new mode, or only a new path
            summary_file("mode %s → %s" % (om, nm) if om != nm else "no other changes")
        else:
            old_bytes = _blob(repo, osha) if has_old else None
            new_bytes = _blob(repo, nsha) if has_new else None
            old = _text(old_bytes) if old_bytes is not None else None
            new = _text(new_bytes) if new_bytes is not None else None
            if (old_bytes is not None and old is None) or (new_bytes is not None and new is None):
                if old_bytes is not None and new_bytes is not None:
                    summary_file("binary, {:,} bytes → {:,} bytes".format(len(old_bytes), len(new_bytes)))
                elif new_bytes is not None:
                    summary_file("new binary file, {:,} bytes".format(len(new_bytes)))
                else:
                    summary_file("binary file removed, {:,} bytes".format(len(old_bytes or b"")))
            elif not has_old and new == "":
                summary_file("new empty file")
            elif not has_new and old == "":
                summary_file("empty file removed")
            else:
                parts = tuple(diff_parts(old or "", new or ""))
                if marked.get(path, path.rsplit("/", 1)[-1] in GENERATED):
                    added = sum(len(p.new) for p in parts)
                    removed = sum(len(p.old) for p in parts)
                    summary_file("generated file, +%d −%d lines" % (added, removed))
                else:
                    files.append(FileDiff(path, status, old, new, parts, None, mode, old_path))
    return files


def option_steps(repo: str, rev: str, option: Dict[str, Any]) -> List[Tuple[str, Optional[str], str]]:
    """For each step of an option of a step item: (path, the text before the step or None, the text after it).
    The files start as they are at `rev`, and a later step on a file starts from the result of the earlier steps.
    Raise EditError when a step does not apply."""
    texts = {}  # type: Dict[str, Optional[str]]
    found = []  # type: List[Tuple[str, Optional[str], str]]
    for k, step in enumerate(option["steps"], 1):
        path = step["file"]
        if path not in texts:
            data = blob_at(repo, rev, path)
            texts[path] = None if data is None else _text(data)
            if data is not None and texts[path] is None:
                raise EditError("step %d: %s is not a text file" % (k, path))
        before = texts[path]
        if "new" in step:
            if before is not None:
                raise EditError("step %d: %s exists; use edits" % (k, path))
            after = step["new"]
        elif before is None:
            raise EditError("step %d: %s does not exist; use new" % (k, path))
        else:
            try:
                after = apply_edits(before, step["edits"])
            except EditError as e:
                raise EditError("step %d: %s in %s" % (k, e, path)) from None
        texts[path] = after
        found.append((path, before, after))
    return found


def option_result(repo: str, rev: str, option: Dict[str, Any]) -> Dict[str, str]:
    """The text of each file of an option after all its steps, from `rev`. Raise EditError as option_steps."""
    return {path: after for path, _, after in option_steps(repo, rev, option)}


def is_branch_name(repo: str, name: str) -> bool:
    """True if git takes `name` as it is for a branch name (check-ref-format --branch, which also expands @{-N})."""
    if "\x00" in name:  # no argument of a command can hold a NUL
        return False
    run = _run(repo, ("check-ref-format", "--branch", name))
    return run.returncode == 0 and run.stdout == (name + "\n").encode("utf-8")


def worktree_of(repo: str, branch: str) -> Optional[str]:
    """The real path of the worktree that has `branch` checked out, or None."""
    current = None  # type: Optional[str]
    for raw in git(repo, "worktree", "list", "--porcelain").split("\n"):
        if raw.startswith("worktree "):
            current = raw[len("worktree "):]
        elif raw == "branch refs/heads/" + branch and current is not None:
            return os.path.realpath(current)
    return None


def is_clean(worktree: str) -> bool:
    """True if no tracked file has a change (untracked files do not count)."""
    return git(worktree, "status", "--porcelain", "--untracked-files=no").strip() == ""


def _gh_pr(repo: str, number: int, fields: str) -> Any:
    """The JSON that `gh pr view` gives for `fields` of a PR. Raise GitError if gh does not give JSON: offline, or
    when the user is not logged in, gh stops with an error."""
    try:
        run = subprocess.run(["gh", "pr", "view", str(number), "--json", fields],
                             cwd=repo, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as e:
        raise GitError("cannot run gh: %s" % e)
    if run.returncode != 0:
        raise GitError("gh pr view %d failed: %s" % (number, run.stderr.decode("utf-8", "replace").strip()))
    try:
        return json.loads(run.stdout.decode("utf-8"))
    except ValueError:
        raise GitError("gh pr view %d failed: its output is not JSON" % number)


def pr_state(repo: str, number: int) -> str:
    """The state of a PR, as gh gives it: OPEN, CLOSED, or MERGED."""
    data = _gh_pr(repo, number, "state")
    state = data.get("state") if isinstance(data, dict) else None
    if state not in PR_STATES:  # a list is not in a tuple of strings, and it cannot be a key
        raise GitError("gh pr view %d failed: its output has no state of the PR" % number)
    return state


def pr_info(repo: str, number: int) -> Dict[str, str]:
    """The head branch and the head commit of a PR, the commit of its base branch (base_oid, the baseRefOid of gh),
    and the merge base of the two commits (base)."""
    data = _gh_pr(repo, number, "headRefName,headRefOid,baseRefOid")
    head, base = data["headRefOid"], data["baseRefOid"]
    if not (_has_commit(repo, head) and _has_commit(repo, base)):
        git(repo, "fetch", "--quiet", "origin")
        git(repo, "fetch", "--quiet", "origin", "pull/%d/head" % number)
        for sha in (head, base):
            if not _has_commit(repo, sha):
                raise GitError("commit %s of PR %d is not in the repository, and a fetch did not get it" % (sha, number))
    return {"branch": data["headRefName"], "head": head, "base_oid": base, "base": merge_base(repo, base, head)}


def _has_commit(repo: str, sha: str) -> bool:
    return _ok(repo, "cat-file", "-e", sha + "^{commit}")


def ignore_reviews(repo: str) -> bool:
    """Make git ignore docs/superpowers/reviews/. Return True if it added the line to info/exclude."""
    if _ok(repo, "check-ignore", "-q", REVIEWS_PATH + "x", literal=False):
        return False
    exclude = git(repo, "rev-parse", "--git-path", "info/exclude").strip()
    if not os.path.isabs(exclude):
        exclude = os.path.join(repo, exclude)
    existing = ""
    if os.path.exists(exclude):
        with open(exclude, encoding="utf-8") as f:
            existing = f.read()
    os.makedirs(os.path.dirname(exclude), exist_ok=True)
    with open(exclude, "a", encoding="utf-8") as f:
        if existing and not existing.endswith("\n"):
            f.write("\n")
        f.write("/" + REVIEWS_PATH + "\n")
    return True
