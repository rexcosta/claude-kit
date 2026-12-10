"""The page of the walkthrough skill: the page data (Shared Formats D), the Python rebuild, and review.html.
Python 3.9, standard library only."""
import html
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import review_file
from review_diff import lines
from review_file import ReviewError
from review_git import FileDiff

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "walkthrough-template.html")
_DATA_BLOCK = re.compile(r'(<script type="application/json" id="review">).*?(</script>)', re.S)
_TITLE = re.compile(r"<title>.*?</title>", re.S)


def states(review: Dict[str, Any], item_hashes: Dict[str, str]) -> Dict[str, Tuple[str, str]]:
    """The state and the label of each item in `item_hashes`, from its last answer."""
    by_commit = {s["commit"]: s["id"] for s in review["sections"]}
    found = {}  # type: Dict[str, Tuple[str, str]]
    for item_id, current in item_hashes.items():
        item = review.get("items", {}).get(item_id, {})
        answers = [e for e in item.get("thread", []) if "answer" in e]
        if not answers:
            found[item_id] = ("open", "Open")
            continue
        last = answers[-1]
        kind = last["answer"]
        if kind in ("ok", "auto"):
            if last.get("hash") != current:
                found[item_id] = ("changed", "Changed since you approved: look again")
            elif kind == "auto":
                found[item_id] = ("approved", "Approved: you picked this code")
            else:
                found[item_id] = ("approved", "Approved")
        elif kind == "pick":
            label = "Approved: option %s" % last.get("option")
            section = by_commit.get(item.get("applied", {}).get("commit"))
            if section:
                label += " (in %s)" % section
            found[item_id] = ("approved", label)
        else:
            found[item_id] = ("disapproved", "Disapproved")
    return found


def _thread(review: Dict[str, Any], item_id: str) -> List[Dict[str, Any]]:
    shown = []  # type: List[Dict[str, Any]]
    for entry in review.get("items", {}).get(item_id, {}).get("thread", []):
        version = entry.get("version")
        answer = entry.get("answer")
        if answer == "no":
            shown.append({"version": version, "who": "you", "note": entry.get("note", "")})
        elif answer == "pick":
            shown.append({"version": version, "who": "you", "option": entry.get("option")})
        elif answer == "auto":
            shown.append({"version": version, "who": "auto", "item": entry.get("item", item_id),
                          "option": entry.get("option")})
        elif "reply" in entry:
            shown.append({"version": version, "who": "claude", "reply": entry["reply"]})
    return shown


def rebuild(data: Dict[str, Any], section_id: str, path: str, upto: Optional[int] = None) -> List[str]:
    """The lines of `path` after the first `upto` steps of the section (None = all)."""
    section = next(s for s in data["sections"] if s["id"] == section_id)
    file = section["files"][path]
    start = file["start"]
    if start is None:
        current = []  # type: List[str]
    elif "text" in start:
        current = lines(data["texts"][start["text"]])
    else:
        current = rebuild(data, start["after"], path)
    taken = {}  # type: Dict[int, int]
    for step in section["steps"][:upto]:
        if step["file"] != path:
            continue
        for p, _, b in step["pieces"]:
            taken[p] = max(taken.get(p, 0), b)
    for p in sorted(taken, key=lambda i: file["parts"][i]["at"], reverse=True):
        part = file["parts"][p]
        current[part["at"]:part["at"] + part["del"]] = part["add"][:taken[p]]
    return current


def _item(review: Dict[str, Any], item_id: str, item_hash: str, state: Tuple[str, str]) -> Dict[str, Any]:
    return {"hash": item_hash, "state": state[0], "label": state[1], "thread": _thread(review, item_id),
            "options": None}


def page_data(review: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]], repo: str) -> Dict[str, Any]:
    """The page data of Shared Formats D. The cut must be free of errors."""
    commits = review_file.section_commits(review, repo)
    item_hashes = review_file.hashes(review, files, commits)
    labels = states(review, item_hashes)
    branch = review["branch"]
    texts = []  # type: List[str]

    def text_index(text: str) -> int:
        if text not in texts:
            texts.append(text)
        return texts.index(text)

    data = {"format": review["format"], "name": review["name"], "kind": review["kind"],
            "version": review["version"], "texts": texts,
            "branch": {"id": "branch", "type": "branch", "name": branch["name"], "base": branch["base"],
                       "head": branch["head"], "pr": branch.get("pr"),
                       "commits": [[s["id"], s["commit"], commits[s["id"]].subject] for s in review["sections"]],
                       **_item(review, "branch", item_hashes["branch"], labels["branch"])},
            "sections": []}  # type: Dict[str, Any]
    total = len(review["sections"])
    touched = {}  # type: Dict[str, str]
    for n, section in enumerate(review["sections"], 1):
        sid = section["id"]
        out = {"id": sid, "n": n, "of": total, "sha": section["commit"], "subject": commits[sid].subject,
               "from": None, "files": {}, "steps": []}  # type: Dict[str, Any]
        count = len(section["steps"])
        for k, step in enumerate(section["steps"], 1):
            out["steps"].append({
                "id": step["id"], "type": "step", "n": k, "of": count, "file": step["file"], "text": step["text"],
                "pieces": [list(p) for p in review_file.step_pieces(step, files[sid])],
                **_item(review, step["id"], item_hashes[step["id"]], labels[step["id"]])})
        data["sections"].append(out)
        stat = []  # type: List[List[Any]]
        for path, diff in files[sid].items():
            if diff.summary:
                start = None  # type: Optional[Dict[str, Any]]
            elif diff.old is None:
                start = None
            elif path in touched and "".join(rebuild(data, touched[path], path)) == diff.old:
                start = {"after": touched[path]}
            else:
                start = {"text": text_index(diff.old)}
            out["files"][path] = {
                "start": start,
                "parts": [{"at": p.at, "del": len(p.old), "add": list(p.new)} for p in diff.parts],
                "summary": diff.summary, "mode": diff.mode, "status": diff.status}
            stat.append([path, sum(len(p.new) for p in diff.parts), sum(len(p.old) for p in diff.parts), diff.summary])
            if not diff.summary:
                touched[path] = sid
        out["commit"] = {"id": sid, "type": "commit", "n": n, "of": total, "sha": section["commit"],
                         "message": commits[sid].message, "stat": stat,
                         **_item(review, sid, item_hashes[sid], labels[sid])}
    return data


def verify(data: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]]) -> None:
    """Check that the steps of each section give the file of its commit. Raise ReviewError if not."""
    for section in data["sections"]:
        sid = section["id"]
        for path, diff in files[sid].items():
            if diff.summary:
                continue
            if "".join(rebuild(data, sid, path)) != (diff.new or ""):
                raise ReviewError("%s %s: the steps do not give the file of the commit" % (sid, path))


def write_page(folder: str, data: Dict[str, Any]) -> str:
    with open(TEMPLATE, encoding="utf-8") as f:
        template = f.read()
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    text = text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    title = "<title>%s</title>" % html.escape("Walkthrough: %s v%s" % (data["name"], data["version"]))
    page = _DATA_BLOCK.sub(lambda m: m.group(1) + text + m.group(2), template)
    page = _TITLE.sub(lambda m: title, page, count=1)
    path = os.path.join(folder, "review.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return path


def build(folder: str) -> Tuple[str, int]:
    """Write review.html for the current version. Return its path and its size in bytes."""
    review = review_file.load(folder)
    repo = review_file.repo_of(folder)
    review_file.assign_ids(review)
    review_file.save(folder, review)
    files = review_file.section_files(review, repo)
    errors, _ = review_file.check(review, files, repo)
    if errors:
        raise ReviewError("\n".join(errors))
    data = page_data(review, files, repo)
    verify(data, files)
    hashes = {data["branch"]["id"]: data["branch"]["hash"]}
    for section in data["sections"]:
        for item in section["steps"] + [section["commit"]]:
            hashes[item["id"]] = item["hash"]
    review.setdefault("pages", {})[str(review["version"])] = {"hashes": hashes}
    review_file.save(folder, review)
    path = write_page(folder, data)
    return path, os.path.getsize(path)
