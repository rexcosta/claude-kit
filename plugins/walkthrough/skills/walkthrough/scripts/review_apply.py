"""Write the option the user picked into the worktree of the review's branch. Python 3.9, standard library only."""
import copy
import os
from typing import Any, Dict, List

from review_diff import EditError
from review_file import ReviewError, _in_repo
from review_git import blob_at, is_clean, option_result, resolve, worktree_of


def apply_pick(review: Dict[str, Any], repo: str, item_id: str) -> List[str]:
    """Write the files of the picked option of a step item into the worktree of the branch. Return the paths.
    Nothing is written if a check fails. The user commits the files, and `update` links the commit."""
    item = review.get("items", {}).get(item_id, {})
    answers = [e for e in item.get("thread", []) if "answer" in e]
    if not answers or answers[-1]["answer"] != "pick":
        raise ReviewError("%s has no picked option" % item_id)
    if item_id == "branch" or "." not in item_id:
        raise ReviewError("%s is a commit message or the branch name: use reword" % item_id)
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
    targets = {}
    for path, text in result.items():
        target = os.path.join(worktree, *path.split("/"))
        if os.path.commonpath([worktree, os.path.realpath(target)]) != worktree:  # a link that leads out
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
