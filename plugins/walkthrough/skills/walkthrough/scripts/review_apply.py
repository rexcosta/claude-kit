"""Write the option the user picked into the worktree of the review's branch. Python 3.9, standard library only."""
import copy
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from review_diff import EditError
from review_file import ReviewError, _in_repo
from review_git import (GitError, blob_at, git, git_bytes, is_branch_name, is_clean, option_result, pr_state,
                        resolve, worktree_of)


def _pr_lines(review: Dict[str, Any], repo: str, command: str) -> List[str]:
    """For the review of a PR, before `command` (apply or reword) changes its branch: raise ReviewError if the PR is
    merged or closed, because a change of the branch does not go into such a PR. If gh cannot give the state (offline,
    or the user is not logged in), return one line that tells it: the command continues, as `update` does (N-2).
    Return no line for an open PR, and for the review of a branch."""
    number = review["branch"].get("pr")
    if number is None:
        return []
    try:
        state = pr_state(repo, number)
    except GitError as e:
        return ["PR %d could not be read (%s), so %s did not get its state." % (number, e, command)]
    if state != "OPEN":
        raise ReviewError("PR %d is %s, so %s does not change its branch." % (number, state.lower(), command))
    return []


def apply_pick(review: Dict[str, Any], repo: str, item_id: str, notes: Optional[List[str]] = None) -> List[str]:
    """Write the files of the picked option of a step item into the worktree of the branch. Return the paths.
    Nothing is written if a check fails. The user commits the files, and `update` links the commit. For the review
    of a PR, the command stops if the PR is merged or closed. If `notes` is a list, add the line of a PR that gh
    cannot read to it."""
    item = review.get("items", {}).get(item_id, {})
    answers = [e for e in item.get("thread", []) if "answer" in e]
    if not answers or answers[-1]["answer"] != "pick":
        raise ReviewError("%s has no picked option" % item_id)
    if item_id == "branch" or "." not in item_id:
        raise ReviewError("%s is a commit message or the branch name: use reword" % item_id)
    found = _pr_lines(review, repo, "apply")  # before the checks of the worktree: a merged PR needs no worktree
    if notes is not None:
        notes.extend(found)
    pick = answers[-1]
    picked = pick["picked"]
    branch = review["branch"]
    worktree = worktree_of(repo, branch["name"])
    if worktree is None:
        raise ReviewError("Check out %s in a worktree first." % branch["name"])
    if not is_clean(worktree):
        raise ReviewError("%s has changes. Commit or stash them first." % worktree)
    head = resolve(worktree, "HEAD")
    if head != branch["head"]:
        raise ReviewError("The branch is at %s, not at %s. Run update first." % (head[:7], branch["head"][:7]))
    for step in picked["steps"]:
        if not _in_repo(step["file"]):
            raise ReviewError('"%s" is not a path in the repository' % step["file"])
    try:
        result = option_result(repo, head, picked)
    except EditError as e:
        raise ReviewError("The option does not apply to the head any more: %s. Write the option again." % e)
    git_dirs = set()  # the git folder of the worktree and the common git folder, as real paths (m7)
    for flag in ("--absolute-git-dir", "--git-common-dir"):
        found = git(worktree, "rev-parse", flag).strip()
        git_dirs.add(os.path.realpath(os.path.join(worktree, found)))  # join keeps a path that is absolute
    targets = {}
    for path, text in result.items():
        target = os.path.join(worktree, *path.split("/"))
        real = os.path.realpath(target)
        if (os.path.commonpath([worktree, real]) != worktree  # a link that leads out
                or any(os.path.commonpath([folder, real]) == folder for folder in git_dirs)):  # or into .git
            raise ReviewError('"%s" is not a path in the repository' % path)
        if os.path.lexists(target) and blob_at(worktree, head, path) is None:  # an untracked file or folder
            raise ReviewError("%s exists in %s but not in git. Move it away first." % (path, worktree))
        folder = worktree
        for part in path.split("/")[:-1]:
            folder = os.path.join(folder, part)
            if os.path.lexists(folder) and not os.path.isdir(folder):
                raise ReviewError("%s is a file in %s, not a folder. Move it away first." % (os.path.relpath(folder, worktree), worktree))
        targets[path] = (target, text)
    for path, (target, text) in targets.items():
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        except OSError as e:
            raise ReviewError("Cannot write %s: %s" % (path, e))
    item["applied"] = {"version": review["version"], "option": pick["option"], "head": head,
                       "picked": copy.deepcopy(picked)}
    return list(targets)


def _picked_now(review: Dict[str, Any], item_id: str) -> Optional[Dict[str, Any]]:
    """The pick of an item that `reword` has not done yet, or None."""
    item = review.get("items", {}).get(item_id, {})
    answers = [e for e in item.get("thread", []) if "answer" in e]
    if not answers or answers[-1]["answer"] != "pick":
        return None
    applied = item.get("applied")
    if applied is not None and applied["version"] > answers[-1]["version"]:
        return None
    return answers[-1]["picked"]


def _raw_commit(repo: str, sha: str) -> Tuple[bytes, bytes]:
    """The header and the message of a commit, exactly as stored: the message is what follows the first empty line."""
    raw = git_bytes(repo, "cat-file", "commit", sha)
    header, _, message = raw.partition(b"\n\n")
    return header, message


def _author_env(header: bytes) -> Dict[str, str]:
    found = re.search(rb"^author (.*) <(.*)> (-?[0-9]+) ([+-][0-9]{4})$", header, re.M)
    if not found:
        raise ReviewError("Cannot read the author of a commit.")
    name, email, stamp, zone = (g.decode("utf-8", "surrogateescape") for g in found.groups())
    return {"GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": email, "GIT_AUTHOR_DATE": "@%s %s" % (stamp, zone)}


def _name_clash(repo: str, name: str, old_name: str) -> Optional[str]:
    """A branch, other than the one to rename, that stops git from creating `name`: the name itself, a prefix of it,
    or a name below it."""
    parts = name.split("/")
    for i in range(1, len(parts) + 1):
        prefix = "/".join(parts[:i])
        if prefix == old_name:
            continue
        try:
            resolve(repo, "refs/heads/" + prefix)
        except GitError:
            continue
        return prefix
    below = git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads/" + name + "/").split()
    below = [b for b in below if b != old_name]
    return below[0] if below else None


def _undo(repo: str, old_name: str, new_name: str, tip: str, new_tip: str, error: GitError) -> None:
    """After a failed `branch -m`: put the name and the tip back, then raise an error that has git's own error."""
    try:
        if _sha_of(repo, new_name) == new_tip and _sha_of(repo, old_name) is None:  # git moved the ref, then failed
            try:
                git(repo, "branch", "-m", new_name, old_name)
            except GitError:
                pass  # it may fail on the same step again; the check below shows what is left
        if new_tip != tip and _sha_of(repo, old_name) == new_tip:
            git(repo, "update-ref", "refs/heads/" + old_name, tip, new_tip)
    except GitError:
        pass
    if _sha_of(repo, old_name) == tip and _sha_of(repo, new_name) is None:
        raise ReviewError("Cannot rename the branch %s: %s. The branch is as it was." % (old_name, error))
    raise ReviewError("Cannot rename the branch %s: %s. The branch may be changed: check %s and %s."
                      % (old_name, error, old_name, new_name))


def _sha_of(repo: str, name: str) -> Optional[str]:
    try:
        return resolve(repo, "refs/heads/" + name)
    except GitError:
        return None


def reword(review: Dict[str, Any], repo: str) -> List[str]:
    """Make the picked commit messages and the picked branch name real: new commits with the same trees, and a
    renamed branch. Nothing changes in git or in the review if a check fails. Nothing is pushed. For the review of
    a PR, the command stops if the PR is merged or closed, and the line of a PR that gh cannot read is its first
    line."""
    branch = review["branch"]
    picked = {}  # type: Dict[str, str]
    for section in review["sections"]:
        pick = _picked_now(review, section["id"])
        if pick is not None:
            picked[section["commit"]] = pick["text"]
    new_name = None  # type: Optional[str]
    name_pick = _picked_now(review, "branch")
    if name_pick is not None and name_pick["text"] != branch["name"]:
        new_name = name_pick["text"]
    if not picked and new_name is None:
        return ["Nothing to reword."]
    lines = _pr_lines(review, repo, "reword")
    old_name = branch["name"]
    worktree = worktree_of(repo, old_name)
    if worktree is not None and not is_clean(worktree):
        raise ReviewError("%s has changes. Commit or stash them first." % worktree)
    try:
        tip = resolve(repo, "refs/heads/" + old_name)
    except GitError:
        raise ReviewError("There is no local branch %s. Check it out first." % old_name)
    if tip != branch["head"]:
        raise ReviewError("The branch is not at %s. Run update first." % branch["head"][:7])
    if new_name is not None:
        if not is_branch_name(repo, new_name):
            raise ReviewError('"%s" is not a name for a branch.' % new_name)
        clash = _name_clash(repo, new_name, old_name)
        if clash is not None:
            raise ReviewError("The branch %s stops git from making the branch %s. Choose another name."
                              % (clash, new_name))
    try:  # commit-tree does not read commit.gpgSign
        sign = git(repo, "config", "--type=bool", "commit.gpgSign").strip() == "true"
    except GitError:
        sign = False
    new_of = {}  # type: Dict[str, str]
    for sha in git(repo, "rev-list", "--reverse", "--topo-order", branch["base"] + ".." + tip).split():
        parents = git(repo, "rev-parse", sha + "^@").split()
        mapped = [new_of.get(p, p) for p in parents]
        header, old_message = _raw_commit(repo, sha)
        message = old_message
        encoding = re.search(rb"^encoding (.+)$", header, re.M)
        encoding_name = encoding.group(1).decode("ascii", "replace") if encoding else "UTF-8"
        if sha in picked:
            text = picked[sha].encode("utf-8")
            message = text if text.endswith(b"\n") else text + b"\n"
            encoding_name = "UTF-8"  # the picked text is UTF-8
        if mapped == parents and message == old_message:
            new_of[sha] = sha
            continue
        env = _author_env(header)
        args = ["-c", "i18n.commitEncoding=" + encoding_name, "commit-tree"] + (["-S"] if sign else []) + [sha + "^{tree}"]
        for p in mapped:
            args += ["-p", p]
        new = git(repo, *args, "-F", "-", data=message, env=env).strip()
        if git(repo, "rev-parse", new + "^{tree}") != git(repo, "rev-parse", sha + "^{tree}"):
            raise ReviewError("The new commit for %s has another tree. Nothing was changed." % sha[:7])
        new_of[sha] = new
    for section in review["sections"]:
        if section["commit"] not in new_of:
            raise ReviewError("Commit %s is not between the base and the head of the review." % section["commit"][:7])
    new_tip = new_of.get(tip, tip)
    if new_tip != tip:
        git(repo, "update-ref", "-m", "walkthrough reword", "refs/heads/" + old_name, new_tip, tip)
    if new_name is not None:
        try:
            git(repo, "branch", "-m", old_name, new_name)
        except GitError as e:
            _undo(repo, old_name, new_name, tip, new_tip, e)
    for section in review["sections"]:  # the review changes only now, after every git step worked
        old = section["commit"]
        if old in picked:
            review["items"][section["id"]]["applied"] = {"version": review["version"], "commit": new_of[old]}
        if new_of[old] != old:
            lines.append("%s: %s \u2192 %s" % (section["id"], old[:7], new_of[old][:7]))
            section["commit"] = new_of[old]
    for item in review.get("items", {}).values():
        applied = item.get("applied", {})
        for key in ("commit", "head"):
            if applied.get(key) in new_of:
                applied[key] = new_of[applied[key]]
    branch["head"] = new_tip
    if new_name is not None:
        branch["name"] = new_name
        review["items"]["branch"]["applied"] = {"version": review["version"], "name": new_name}
        lines.append("Renamed the branch %s to %s." % (old_name, new_name))
    lines.append("Not pushed.")
    return lines
