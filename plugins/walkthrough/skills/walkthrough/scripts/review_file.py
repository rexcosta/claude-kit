"""The review folder of the walkthrough skill: start a review, load and save review.json, list the parts.
Python 3.9, standard library only."""
import datetime
import hashlib
import json
import os
import posixpath
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from review_diff import EditError, lines, parse_piece
from review_git import (Commit, FileDiff, GitError, commit_files, commits, default_base_ref, git, ignore_reviews,
                        is_ancestor, is_branch_name, merge_base, option_result, pr_info, resolve, toplevel)

# The format of review.json that `start` writes. The steps of a review name the files and the parts that the scripts
# gave when the review started. Thus, the scripts read each review with the rules of its own format:
# - Format 1, a review of version 0.1.7 or earlier: a file that a commit gives a new path is a removed file and a new
#   file. Only the name of a file tells that it is a generated file.
# - Format 2, a review of the versions 0.1.8 to 0.1.11: such a file is one file (FileDiff.old_path).
# - Format 3: the `.gitattributes` files of the base of the review also tell which files are generated files. The
#   summary of a link or of a submodule with only a new path tells that it has no other changes.
FORMAT = 3
REVIEWS_DIR = os.path.join("docs", "superpowers", "reviews")
# A name of a review: one folder, and one word in the first line of the answers (m10)
_NAME = re.compile(r"[^\s/\\]+")
# A full commit hash, as git gives it: 40 characters, or 64 in a repository with SHA-256
_HASH = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_SECTION = re.compile(r"c[1-9][0-9]*")


class ReviewError(RuntimeError):
    pass


def folder_name(day: datetime.date, branch: str) -> str:
    return "%s-%s" % (day.isoformat(), branch.replace("/", "-"))


def start(repo: str, branch: Optional[str] = None, pr: Optional[int] = None, base: Optional[str] = None,
          name: Optional[str] = None, day: Optional[datetime.date] = None) -> str:
    """Make the folder and review.json for a branch or a PR. Return the absolute folder."""
    if name is not None and (not _NAME.fullmatch(name) or ".." in name or name.startswith(".")):
        raise ReviewError('"%s" is not a name for a review. Give a name with no spaces, "/", "\\", or "..", '
                          'and with no "." at the start.' % name)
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
    name = name if name is not None else folder_name(day or datetime.date.today(), branch)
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


def _not_a_review(review: Any) -> Optional[str]:
    """Why `review` is not a review file that the scripts wrote, or None. The hashes, the branch name, and the PR
    number of the file go into commands of git and gh, where a value that starts with "-" is an option: with
    `--output=FILE` as the commit of a section, `git diff-tree` made FILE empty. Thus the scripts take only full
    commit hashes, a branch name that does not start with "-", and a number for the PR."""
    branch = review.get("branch") if isinstance(review, dict) else None
    if not isinstance(branch, dict):
        return "it has no branch"
    for key in ("base", "head"):
        if not (isinstance(branch.get(key), str) and _HASH.fullmatch(branch[key])):
            return "branch.%s is not a full commit hash" % key
    name, pr = branch.get("name"), branch.get("pr")
    if not isinstance(name, str) or not name or name.startswith("-"):
        return "branch.name is not a branch name"
    if pr is not None and (type(pr) is not int or pr < 1):  # not True, which is an int in Python
        return "branch.pr is not the number of a PR"
    sections = review.get("sections")
    if not isinstance(sections, list):
        return "it has no sections"
    for n, section in enumerate(sections, 1):
        if not (isinstance(section, dict) and isinstance(section.get("id"), str) and _SECTION.fullmatch(section["id"])):
            return "section %d has no ID c<k>" % n
        if not (isinstance(section.get("commit"), str) and _HASH.fullmatch(section["commit"])):
            return "the commit of %s is not a full commit hash" % section["id"]
    if type(review.get("format")) is not int or not 1 <= review["format"] <= FORMAT:  # not True, and not 2.0
        return "its format is not a number from 1 to %d" % FORMAT  # a subsequent version can have other rules
    return None


def load(folder: str) -> Dict[str, Any]:
    """Read review.json. Raise ReviewError for a file that the scripts did not write: each command reads the review
    with this function, before it gives a value of the file to git or gh."""
    path = os.path.join(folder, "review.json")
    try:
        with open(path, encoding="utf-8") as f:
            review = json.load(f)
    except (OSError, ValueError) as e:
        raise ReviewError("Cannot read %s: %s" % (path, e))
    why = _not_a_review(review)
    if why:
        raise ReviewError("%s is not a review file of this skill: %s." % (path, why))
    return review


def save(folder: str, review: Dict[str, Any]) -> None:
    path = os.path.join(folder, "review.json")
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(review, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(temp, path)


def repo_of(folder: str) -> str:
    return toplevel(folder)


def section_files(review: Dict[str, Any], repo: str,
                  notes: Optional[Dict[str, List[str]]] = None) -> Dict[str, Dict[str, FileDiff]]:
    """The files of the commit of each section, by path, with the rules of the format of the review (refer to
    FORMAT): from format 2, a file with a new path is one file at that path. From format 3, the `.gitattributes`
    files of the base of the review tell which files are generated files, and a link or a submodule with only a new
    path tells it in its summary.
    If `notes` is a dict, add the notes of git about the files of a commit to it, by the ID of the section (refer
    to NOT_COMPARED of review_git.py)."""
    number = review.get("format", 1)
    base = review["branch"]["base"] if number >= 3 else None
    found = {}  # type: Dict[str, Dict[str, FileDiff]]
    for section in review["sections"]:
        sha = section["commit"]
        parent = git(repo, "rev-parse", sha + "^1").strip()
        lines_ = []  # type: List[str]
        found[section["id"]] = {f.path: f for f in commit_files(repo, parent, sha, number >= 2, base, lines_)}
        if notes is not None and lines_:
            notes[section["id"]] = lines_
    return found


def section_commits(review: Dict[str, Any], repo: str) -> Dict[str, Commit]:
    by_sha = {c.sha: c for c in commits(repo, review["branch"]["base"], review["branch"]["head"])}
    try:
        return {s["id"]: by_sha[s["commit"]] for s in review["sections"]}
    except KeyError as e:
        raise ReviewError("Commit %s is not between the base and the head of the review." % e.args[0])


def _text(line: str) -> str:
    return re.sub(r"\r?\n\Z", "", line)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


def part_starts(diff: FileDiff) -> List[int]:
    """For each part of a file, the index (from 0) in the lines after the commit where its added lines start, or
    where its removed lines were."""
    starts, shift = [], 0  # type: List[int], int
    for part in diff.parts:
        starts.append(part.at + shift)
        shift += len(part.new) - len(part.old)
    return starts


def part_context(path: str, after: List[str], start: int, part: Any) -> Optional[str]:
    """The line that a part is in, for the reader of the listing: the nearest line above the part that has less
    indentation than the first changed line (the `def`, the `class`, or the rule of the block). For a Markdown file,
    whose text has no indentation, the nearest heading above the part. None for a part at the top level."""
    changed = [line for line in (part.new or part.old) if line.strip()]
    if not changed:
        return None
    depth = _indent(changed[0])
    markdown = path.lower().endswith((".md", ".markdown", ".mdx"))
    if not depth and (not markdown or changed[0].startswith("#")):
        return None  # at the top level, or the part starts a section of its own
    for line in reversed(after[:start]):
        if not line.strip():
            continue
        if depth and _indent(line) < depth:
            return _text(line).strip()
        if not depth and line.startswith("#"):
            return _text(line).strip()
    return None


def parts_listing(review: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]], commits: Dict[str, Commit],
                  ids: Sequence[str] = (), notes: Optional[Dict[str, List[str]]] = None) -> str:
    """The text of `parts`: the files and the parts of each section that has no steps, or of the sections `ids`.
    `notes` are the notes of `section_files`: each is one line below the line of its section."""
    by_id = {s["id"]: s for s in review["sections"]}
    if not ids:
        ids = [s["id"] for s in review["sections"] if not s["steps"]]
        if not ids:
            return "All the sections have steps.\n"
    out = []  # type: List[str]
    for sid in ids:
        if sid not in by_id:
            raise ReviewError("There is no section %s." % sid)
        out.append("%s %s %s" % (sid, by_id[sid]["commit"][:7], commits[sid].subject))
        out.extend("  note: " + line for line in (notes or {}).get(sid, ()))
        for path, f in files[sid].items():
            n = len(f.parts)
            mode = f.mode if f.mode and not (f.summary or "").startswith("mode ") else None  # not two times for a mode change
            status = "R from %s" % f.old_path if f.old_path else f.status
            out.append("  %s (%s, %d part%s" % (path, status, n, "" if n == 1 else "s")
                       + (", %s" % f.summary if f.summary else "") + (", mode %s" % mode if mode else "") + ")")
            starts = part_starts(f)  # where each part is in the file after the commit (S2)
            new_lines = lines(f.new or "")
            for i, part in enumerate(f.parts, 1):
                if f.summary:
                    out.append("    p%d (no lines)" % i)
                    continue
                first, last = starts[i - 1] + 1, starts[i - 1] + len(part.new)
                after = "" if not part.new else " (line %d after)" % first if first == last else " (lines %d-%d after)" % (first, last)
                inside = part_context(path, new_lines, starts[i - 1], part)
                out.append("    p%d at line %d: -%d +%d%s%s" % (i, part.at + 1, len(part.old), len(part.new), after,
                                                              " in: " + inside[:80] if inside else ""))
                out.extend(" " * 9 + "- " + _text(line) for line in part.old)
                out.extend("    %4d + %s" % (k, _text(line)) for k, line in enumerate(part.new, 1))
    return "\n".join(out) + "\n"


def item_ids(review: Dict[str, Any]) -> List[str]:
    """The IDs of the items in page order: branch, then each section's steps and its commit item."""
    ids = ["branch"]
    for section in review["sections"]:
        ids.extend(step["id"] for step in section["steps"] if step.get("id"))
        ids.append(section["id"])
    return ids


def assign_ids(review: Dict[str, Any]) -> List[str]:
    """Give an ID to each step that has none. An ID is never used again. Return the new IDs."""
    new = []  # type: List[str]
    for section in review["sections"]:
        for step in section["steps"]:
            if not step.get("id"):
                step["id"] = "%s.s%d" % (section["id"], section["next"])
                section["next"] += 1
                new.append(step["id"])
    return new


def step_pieces(step: Dict[str, Any], files: Dict[str, FileDiff]) -> List[Tuple[int, int, int]]:
    """The pieces of a step as (part from 0, lines before the piece, last line). Raise ValueError for a bad ref."""
    found = []  # type: List[Tuple[int, int, int]]
    diff = files.get(step["file"])
    if diff is None:
        raise ValueError("the commit does not change %s" % step["file"])
    for ref in step["parts"]:
        if not isinstance(ref, str):
            raise ValueError("not a piece: %r" % (ref,))
        part, a, b = parse_piece(ref)
        if part >= len(diff.parts):
            raise ValueError("%s has no part %d" % (step["file"], part + 1))
        size = len(diff.parts[part].new)
        if a is None:
            found.append((part, 0, size))
        else:
            if b > size:
                raise ValueError("%s has no line %d in part %d" % (step["file"], b, part + 1))
            found.append((part, a - 1, b))
    return found


def _names(section: Dict[str, Any]) -> List[str]:
    return [step.get("id") or "%s.step%d" % (section["id"], n) for n, step in enumerate(section["steps"], 1)]


def _id_errors(section: Dict[str, Any], names: List[str], seen: set) -> List[str]:
    errors = []  # type: List[str]
    k = section["id"][1:]
    for name, step in zip(names, section["steps"]):
        if not step.get("id"):
            continue
        m = re.fullmatch(r"c(\d+)\.s(\d+)", name)
        if not m or m.group(1) != k:
            errors.append("%s: the ID is not c<k>.s<n> of its section" % name)
        elif int(m.group(2)) >= section["next"]:
            errors.append("%s: the number is not lower than next (%d)" % (name, section["next"]))
        if name in seen:
            errors.append("%s: two steps have this ID" % name)
        seen.add(name)
    return errors


def _coverage(sid: str, path: str, i: int, pieces: List[Tuple[str, int, int, bool]], size: int) -> List[str]:
    """Errors for the pieces of part i (from 1). A piece is (step, lines before, last line, whole)."""
    where = "p%d of %s" % (i, path)
    if not pieces:
        return ["%s: %s is in no step" % (sid, where)]
    if len(pieces) > 1 and any(p[3] for p in pieces):
        whole = next(p for p in pieces if p[3])
        other = next(p for p in pieces if p is not whole)
        first, second = sorted((whole, other), key=lambda p: pieces.index(p))
        return ["%s: %s is in %s and %s" % (sid, where, first[0], second[0])]
    errors = []  # type: List[str]
    owners = {}  # type: Dict[int, str]
    for step, a, b, _ in pieces:
        for line in range(a + 1, b + 1):
            if line in owners:
                errors.append("%s: line %d of %s is in %s and %s" % (sid, line, where, owners[line], step))
            else:
                owners[line] = step
    line = 1
    while line <= size:
        if line in owners:
            line += 1
            continue
        end = line
        while end + 1 <= size and end + 1 not in owners:
            end += 1
        errors.append("%s: added lines %d-%d of %s are in no step" % (sid, line, end, where))
        line = end + 1
    starts = [p[1] for p in pieces]
    if not errors and starts != sorted(starts):
        errors.append("%s: the pieces of %s are not in the order of the steps" % (sid, where))
    return errors


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _in_repo(path: str) -> bool:
    """True for a plain path in the repository: relative, normalized, with no "..", and in no .git folder."""
    parts = path.split("/")
    return (posixpath.normpath(path) == path and path != "." and not path.startswith("/")
            and ".." not in parts and ".git" not in (part.lower() for part in parts) and "\x00" not in path)


def _option_step_errors(name: str, option: Dict[str, Any]) -> List[str]:
    """The errors of the form of the steps of an option of a step item."""
    steps = option.get("steps")
    if not isinstance(steps, list) or not steps:
        return ["%s: no steps" % name]
    errors = []  # type: List[str]
    for k, step in enumerate(steps, 1):
        where = "%s step %d" % (name, k)
        if not isinstance(step, dict):
            errors.append("%s: not an object" % where)
            continue
        if not _has_text(step.get("file")):
            errors.append("%s: no file" % where)
        elif not _in_repo(step["file"]):
            errors.append('%s: "%s" is not a path in the repository' % (where, step["file"]))
        if not _has_text(step.get("text")):
            errors.append("%s: no text" % where)
        if ("edits" in step) == ("new" in step):
            errors.append("%s: give edits or new%s" % (where, ", not both" if "new" in step else ""))
        elif "new" in step:
            if not isinstance(step["new"], str):
                errors.append("%s: new is not a text" % where)
        elif not isinstance(step["edits"], list) or not step["edits"]:
            errors.append("%s: no edits" % where)
        else:
            errors.extend("%s: edit %d needs old and new texts" % (where, e) for e, edit in enumerate(step["edits"], 1)
                          if not (isinstance(edit, dict) and all(isinstance(edit.get(key), str) for key in ("old", "new"))))
    return errors


def _entry_errors(review: Dict[str, Any], repo: str, item_id: str, kind: Optional[str],
                  entry: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """The errors and warnings of an entry of Claude at the current version: its reply and its options.
    `kind` is the kind of the item (branch, commit, or step), or None if the review has no such item."""
    if kind is None:
        return ["%s: not an item of the review" % item_id], []
    errors, warnings = [], []  # type: Tuple[List[str], List[str]]
    if "reply" in entry and not _has_text(entry["reply"]):
        errors.append("%s: the reply is empty" % item_id)
    options = entry.get("options") or []
    if not isinstance(options, list):
        return errors + ["%s: the options are not a list" % item_id], warnings
    if len(options) > 3:
        errors.append("%s: %d options (at most 3)" % (item_id, len(options)))
    elif len(options) == 1:
        warnings.append("%s: 1 option (give 2 or 3)" % item_id)
    for n, option in enumerate(options, 1):
        name = "%s option %d" % (item_id, n)
        if not isinstance(option, dict):
            errors.append("%s: not an object" % name)
            continue
        if not _has_text(option.get("text")):
            errors.append("%s: no text" % name)
        elif kind == "branch" and not is_branch_name(repo, option["text"]):
            errors.append('%s: "%s" is not a branch name' % (name, option["text"]))
        if kind == "step":
            form = _option_step_errors(name, option)
            errors.extend(form)
            if not form:
                try:
                    option_result(repo, review["branch"]["head"], option)
                except EditError as e:
                    errors.append("%s %s" % (name, e))
    return errors, warnings


def check(review: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]], repo: str,
          notes: Optional[Dict[str, List[str]]] = None) -> Tuple[List[str], List[str]]:
    """Check the cut of a review, and the entries of Claude at the current version. Return (errors, warnings).
    The notes of `section_files` are the last warnings."""
    errors, warnings = check_cut(review, files)
    more_errors, more_warnings = check_entries(review, repo)
    of_git = ["%s: %s" % (sid, line) for sid, found in (notes or {}).items() for line in found]
    return errors + more_errors, warnings + more_warnings + of_git


def check_cut(review: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]],
              only: Optional[Sequence[str]] = None) -> Tuple[List[str], List[str]]:
    """Check the cut of a review: the steps of each section, or of the sections in `only`. Return (errors, warnings)."""
    errors = []  # type: List[str]
    warnings = []  # type: List[str]
    seen = set()  # type: set
    for section in review["sections"]:
        sid = section["id"]
        if only is not None and sid not in only:
            continue
        section_files_ = files[sid]
        names = _names(section)
        errors.extend(_id_errors(section, names, seen))
        if not section["steps"]:
            if section_files_:
                errors.append("%s: no steps" % sid)
            continue
        if len(section["steps"]) > 20:
            warnings.append("%s: %d steps (more than 20)" % (sid, len(section["steps"])))
        used = {}  # type: Dict[Tuple[str, int], List[Tuple[str, int, int, bool]]]
        for name, step in zip(names, section["steps"]):
            if not step.get("text"):
                errors.append("%s: no text" % name)
            elif len(step["text"]) > 300:
                warnings.append("%s: the text has %d characters (more than 300)" % (name, len(step["text"])))
            if not step.get("parts"):
                errors.append("%s: no parts" % name)
            path = step.get("file")
            diff = section_files_.get(path)
            if diff is None:
                errors.append("%s: the commit of %s does not change %s" % (name, sid, path))
                continue
            changed = 0
            for ref in step.get("parts") or []:
                try:
                    part, a, b = parse_piece(ref)
                    if part >= len(diff.parts):
                        raise ValueError(ref)
                except (ValueError, TypeError):
                    errors.append('%s: "%s" is not a part of %s' % (name, ref, path))
                    continue
                size = len(diff.parts[part].new)
                if a is not None and size == 0:
                    errors.append("%s: p%d of %s has no added lines; take it whole" % (name, part + 1, path))
                    continue
                if a is not None and b > size:
                    errors.append('%s: "%s" is not a part of %s' % (name, ref, path))
                    continue
                first, last = (0, size) if a is None else (a - 1, b)
                changed += (len(diff.parts[part].old) if first == 0 else 0) + last - first
                used.setdefault((path, part), []).append((name, first, last, a is None))
            if changed > 40:
                warnings.append("%s: changes %d lines (more than 40)" % (name, changed))
        for path, diff in section_files_.items():
            for part in range(len(diff.parts)):
                errors.extend(_coverage(sid, path, part + 1, used.get((path, part), []), len(diff.parts[part].new)))
    return errors, warnings


def item_kinds(review: Dict[str, Any]) -> Dict[str, str]:
    """The kind of each item of the review that has an ID: branch, commit, or step."""
    kinds = {"branch": "branch"}
    for section in review["sections"]:
        kinds.update((step["id"], "step") for step in section["steps"] if step.get("id"))
        kinds[section["id"]] = "commit"
    return kinds


def new_note(review: Dict[str, Any], item_id: str) -> Optional[int]:
    """The version of the note of an item that Claude has not answered: its last answer is a `no` of the last
    version, and no entry of Claude has the current version. None if there is no such note."""
    thread = review.get("items", {}).get(item_id, {}).get("thread", [])
    answers = [entry for entry in thread if "answer" in entry]
    if (not answers or answers[-1]["answer"] != "no" or answers[-1].get("version") != review["version"] - 1
            or any("answer" not in entry and entry.get("version") == review["version"] for entry in thread)):
        return None
    return answers[-1]["version"]


def check_entries(review: Dict[str, Any], repo: str) -> Tuple[List[str], List[str]]:
    """Check the entries of Claude at the current version, and that each new note has one. Return (errors, warnings)."""
    errors = []  # type: List[str]
    warnings = []  # type: List[str]
    kinds = item_kinds(review)
    for item_id, item in review.get("items", {}).items():
        thread = item.get("thread", [])
        for entry in thread:
            if entry.get("version", 0) > review["version"]:
                errors.append("%s: an entry of version %d is after the version of the review (%d)"
                              % (item_id, entry["version"], review["version"]))
            elif "answer" not in entry and entry.get("version") == review["version"]:
                more_errors, more_warnings = _entry_errors(review, repo, item_id, kinds.get(item_id), entry)
                errors.extend(more_errors)
                warnings.extend(more_warnings)
        if item_id not in kinds and any("answer" in entry for entry in thread):
            warnings.append("%s: has answers but is not in the review" % item_id)
        elif item_id in kinds and new_note(review, item_id) is not None:
            warnings.append("%s: the note of version %d has no reply" % (item_id, new_note(review, item_id)))
    return errors, warnings


def content_hash(content: object) -> str:
    text = json.dumps(content, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def hashes(review: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]],
           commits: Dict[str, Commit]) -> Dict[str, str]:
    """The hash of each item of the review, as Shared Formats B says. The cut must be free of errors.
    `commits` comes from `section_commits`."""
    branch = review["branch"]
    found = {"branch": content_hash({"name": branch["name"], "base": branch["base"]})}
    for section in review["sections"]:
        sid = section["id"]
        for step in section["steps"]:
            if not step.get("id"):
                continue
            diff = files[sid][step["file"]]
            pieces = []  # type: List[List[Any]]
            for part, a, b in step_pieces(step, files[sid]):
                p = diff.parts[part]
                pieces.append([p.at, list(p.old) if a == 0 else [], list(p.new[a:b])])
            content = {"file": step["file"], "pieces": pieces, "summary": diff.summary}  # type: Dict[str, Any]
            if diff.old_path:  # only for a file with a new path: the hash of each other step is as in format 1
                content["old_path"] = diff.old_path
            found[step["id"]] = content_hash(content)
        found[sid] = content_hash({"message": commits[sid].message})
    return found


def _picked_by(review: Dict[str, Any], repo: str, parent: str, commit: str) -> Optional[Tuple[str, Dict[str, Any]]]:
    """The item, and its `applied`, whose picked option is exactly what `commit` changes from `parent`."""
    for item_id, item in review.get("items", {}).items():
        applied = item.get("applied")
        if not applied or applied.get("head") != parent or "commit" in applied:
            continue
        try:  # the option that `apply` wrote, not a later pick
            result = option_result(repo, parent, applied["picked"])
        except (EditError, KeyError):
            continue
        # The files without renamed files, also in a review with format 2: an option removes no file, so a commit
        # that removes a file (as a commit that gives a file a new path does) is not the commit of an option.
        if {f.path: f.new for f in commit_files(repo, parent, commit)} == result:
            return item_id, applied
    return None


def _new_head(branch: Dict[str, Any], repo: str, pr_head: Optional[str]) -> Tuple[str, List[str]]:
    """The head that `update` goes to, and lines about the local branch (Ruling R17). First, the local branch when it
    has commits after the review's head. Then, for a PR review (`pr_head` is the head of the PR): the PR head when it
    is at the review's head or after it (also when the local branch is at the review's head: item 53), and an error
    when neither of the two has the other (N5). A PR that is behind the review's head, as after the commit of a pick
    that the user did not push, has nothing new (N-1). Then the local branch when it is at the review's head; else an
    error that tells why."""
    name, old = branch["name"], branch["head"]
    try:
        local = resolve(repo, "refs/heads/" + name)
    except GitError:
        local = ""
    if local and local != old and is_ancestor(repo, old, local):
        return local, []
    if pr_head is not None and is_ancestor(repo, old, pr_head):  # a commit is its own ancestor
        behind = bool(local) and local != pr_head and is_ancestor(repo, local, pr_head)
        note = ("The local branch %s is behind the PR. Bring it to %s before apply or reword "
                "(for example with git pull --ff-only).")
        return pr_head, ([note % (name, pr_head[:7])] if behind else [])
    if pr_head is not None and not is_ancestor(repo, pr_head, old):
        raise ReviewError("The PR does not have %s: the PR was rewritten, or the PR and the local branch have "
                          "different new commits." % old[:7])
    if local == old:
        return old, []
    if local and is_ancestor(repo, local, old):
        raise ReviewError("The local branch %s is behind this review (it is at %s; the review is at %s). "
                          "Bring it to %s first, for example with git pull --ff-only, then run update again."
                          % (name, local[:7], old[:7], old[:7]))
    if not local:
        raise ReviewError("There is no branch %s, and the review has no PR." % name if pr_head is None
                          else "There is no branch %s, and the PR does not have %s." % (name, old[:7]))
    raise ReviewError("The branch was rewritten: %s is not in it. Start a new review." % old[:7])


def _base_side(repo: str, old: str, pr: Optional[Dict[str, str]]) -> List[str]:
    """The commit whose history gets no section in `update` (I2), as a list: the base of the PR for a PR review, else
    the default branch, as for `start`. Thus, a merge of the base branch into the branch adds no section. The list is
    empty when there is no default branch, or when the base branch has the review's head `old` (the branch is in it,
    as in a review of the default branch): then each new commit gets a section (N-3)."""
    if pr is not None:
        side = pr["base_oid"]
    else:
        try:
            side = resolve(repo, default_base_ref(repo))
        except GitError:
            return []
    return [] if is_ancestor(repo, old, side) else [side]


def update(review: Dict[str, Any], repo: str) -> List[str]:
    """Add a section for each new commit of the branch that is not a merge and not a commit of the base branch.
    The review does not change if this raises."""
    branch = review["branch"]
    pr, unread = None, None  # type: Optional[Dict[str, str]], Optional[GitError]
    if branch.get("pr") is not None:
        try:
            pr = pr_info(repo, branch["pr"])
        except GitError as e:  # offline, or gh is not logged in: the local branch can still give the head (N-2)
            unread = e
    try:
        head, notes = _new_head(branch, repo, pr["head"] if pr else None)
    except ReviewError:
        if unread is not None:  # only the PR could give the head
            raise unread from None
        raise
    if unread is not None:
        notes.append("PR %d could not be read (%s), so update used only the local branch." % (branch["pr"], unread))
    old = branch["head"]
    if head == old:
        return ["No new commits."] + notes
    lines = []  # type: List[str]
    links = []  # type: List[Tuple[Dict[str, Any], str]]
    sections = list(review["sections"])
    for commit in commits(repo, old, head, _base_side(repo, old, pr)):
        if len(commit.parents) < 2:
            sid = "c%d" % (len(sections) + 1)
            section = {"id": sid, "commit": commit.sha, "next": 1, "steps": []}  # type: Dict[str, Any]
            sections.append(section)
            lines.append("Added %s: %s" % (sid, commit.subject))
            applied = _picked_by(review, repo, commit.parents[0], commit.sha)
            if applied:
                item_id, option = applied[0], applied[1]["option"]
                section["from"] = {"item": item_id, "option": option}
                links.append((applied[1], commit.sha))
                lines.append("%s is option %d of %s." % (sid, option, item_id))
    for applied_item, sha in links:
        applied_item["commit"] = sha
    review["sections"] = sections
    branch["head"] = head
    return (lines or ["No new commits."]) + notes
