"""The review folder of the walkthrough skill: start a review, load and save review.json, list the parts.
Python 3.9, standard library only."""
import datetime
import json
import os
import re
from typing import Any, Dict, List, Optional, Sequence

from review_git import (Commit, FileDiff, GitError, commit_files, commits, default_base_ref, git, ignore_reviews,
                        is_ancestor, merge_base, pr_info, resolve, toplevel)

FORMAT = 1
REVIEWS_DIR = os.path.join("docs", "superpowers", "reviews")


class ReviewError(RuntimeError):
    pass


def folder_name(day: datetime.date, branch: str) -> str:
    return "%s-%s" % (day.isoformat(), branch.replace("/", "-"))


def start(repo: str, branch: Optional[str] = None, pr: Optional[int] = None, base: Optional[str] = None,
          name: Optional[str] = None, day: Optional[datetime.date] = None) -> str:
    """Make the folder and review.json for a branch or a PR. Return the absolute folder."""
    repo = toplevel(repo)
    if pr is not None:
        info = pr_info(repo, pr)
        branch, head, base_sha = info["branch"], info["head"], info["base"]
        if base is not None:
            base_sha = _own_base(repo, base, branch, head)
    elif branch is not None:
        try:
            head = resolve(repo, "refs/heads/" + branch)
        except GitError:
            head = ""
        if not head:
            raise ReviewError("There is no branch %s." % branch)
        if base is not None:
            base_sha = _own_base(repo, base, branch, head)
        else:
            base_sha = merge_base(repo, default_base_ref(repo), head)
    else:
        raise ReviewError("Give a branch or --pr.")
    sections = [{"id": "c%d" % k, "commit": c.sha, "next": 1, "steps": []}
                for k, c in enumerate((c for c in commits(repo, base_sha, head) if len(c.parents) < 2), 1)]
    if not sections:
        raise ReviewError("%s has no commits after its base %s" % (branch, base_sha[:7]))
    name = name or folder_name(day or datetime.date.today(), branch)
    folder = os.path.join(repo, REVIEWS_DIR, name)
    if os.path.exists(folder):
        raise ReviewError("%s exists. Give --name for a second review." % folder)
    ignore_reviews(repo)
    review = {"format": FORMAT, "name": name, "kind": "branch", "version": 1,
              "branch": {"name": branch, "base": base_sha, "head": head, "pr": pr},
              "sections": sections, "items": {}, "pages": {}, "rounds": []}  # type: Dict[str, Any]
    os.makedirs(folder)
    save(folder, review)
    return folder


def _own_base(repo: str, rev: str, branch: str, head: str) -> str:
    try:
        sha = resolve(repo, rev)
    except GitError:
        sha = ""
    if not sha:
        raise ReviewError("There is no revision %s." % rev)
    if not is_ancestor(repo, sha, head):
        raise ReviewError("%s is not an ancestor of %s" % (rev, branch))
    return sha


def load(folder: str) -> Dict[str, Any]:
    path = os.path.join(folder, "review.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise ReviewError("Cannot read %s: %s" % (path, e))


def save(folder: str, review: Dict[str, Any]) -> None:
    path = os.path.join(folder, "review.json")
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(review, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(temp, path)


def repo_of(folder: str) -> str:
    return toplevel(folder)


def section_files(review: Dict[str, Any], repo: str) -> Dict[str, Dict[str, FileDiff]]:
    found = {}  # type: Dict[str, Dict[str, FileDiff]]
    for section in review["sections"]:
        sha = section["commit"]
        parent = git(repo, "rev-parse", sha + "^1").strip()
        found[section["id"]] = {f.path: f for f in commit_files(repo, parent, sha)}
    return found


def section_commits(review: Dict[str, Any], repo: str) -> Dict[str, Commit]:
    by_sha = {c.sha: c for c in commits(repo, review["branch"]["base"], review["branch"]["head"])}
    try:
        return {s["id"]: by_sha[s["commit"]] for s in review["sections"]}
    except KeyError as e:
        raise ReviewError("Commit %s is not between the base and the head of the review." % e.args[0])


def _text(line: str) -> str:
    return re.sub(r"\r?\n\Z", "", line)


def parts_listing(review: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]],
                  commits: Dict[str, Commit], ids: Sequence[str] = ()) -> str:
    by_id = {s["id"]: s for s in review["sections"]}
    if not ids:
        ids = [s["id"] for s in review["sections"] if not s["steps"]]
    out = []  # type: List[str]
    for sid in ids:
        if sid not in by_id:
            raise ReviewError("There is no section %s." % sid)
        out.append("%s %s %s" % (sid, by_id[sid]["commit"][:7], commits[sid].subject))
        for path, f in files[sid].items():
            n = len(f.parts)
            out.append("  %s (%s, %d part%s" % (path, f.status, n, "" if n == 1 else "s")
                       + (", %s" % f.summary if f.summary else "") + (", mode %s" % f.mode if f.mode else "") + ")")
            for i, part in enumerate(f.parts, 1):
                if f.summary:
                    out.append("    p%d (no lines)" % i)
                    continue
                out.append("    p%d at line %d: -%d +%d" % (i, part.at + 1, len(part.old), len(part.new)))
                out.extend(" " * 9 + "- " + _text(line) for line in part.old)
                out.extend("    %4d + %s" % (k, _text(line)) for k, line in enumerate(part.new, 1))
    return "\n".join(out) + "\n"
