"""The page of the walkthrough skill: the page data, the Python rebuild, and review.html.
Python 3.9, standard library only."""
import html
import json
import os
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

import review_file
from review_diff import Part, diff_parts, lines
from review_file import ReviewError
from review_git import FileDiff, option_steps

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "walkthrough-template.html")
# The copy of Prism (made by make_prism.py) that colors the code of the page
PRISM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "prism.js")
_DATA_BLOCK = re.compile(r'(<script type="application/json" id="review">).*?(</script>)', re.S)
_PRISM_BLOCK = re.compile(r'(<script id="prism" data-manual>)(</script>)')
_SCRIPT_TAG = re.compile(r"</?script", re.I)  # in the code of a script element, it can end the element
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
        elif kind == "pick" and "." in item_id and last.get("item_hash", current) != current:
            # The code of a step changed after the pick. A commit message or a branch name changes when reword
            # makes its pick real, so the pick of a commit item or of the branch item stays approved.
            found[item_id] = ("changed", "Changed since you approved: look again")
        elif kind == "pick":
            label = "Approved: option %s" % last.get("option")
            section = by_commit.get(item.get("applied", {}).get("commit"))
            if section and "." in item_id:  # a step item; a commit item is not "in" its own commit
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


def current_options(review: Dict[str, Any], item_id: str) -> Optional[List[Dict[str, Any]]]:
    """The options of the last entry of Claude at the current version of the review, or None."""
    entries = [e for e in review.get("items", {}).get(item_id, {}).get("thread", [])
               if "answer" not in e and e.get("version") == review["version"]]
    return (entries[-1].get("options") or None) if entries else None


def items_of(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The items of the page data in page order: the branch, then each section's steps and its commit."""
    found = [data["branch"]]
    for section in data["sections"]:
        found.extend(section["steps"] + [section["commit"]])
    return found


def _start(data: Dict[str, Any], start: Optional[Dict[str, Any]], path: str) -> List[str]:
    """The lines of a start that is null, {"text": i}, or {"after": "<section id>"}."""
    if start is None:
        return []
    if "text" in start:
        return lines(data["texts"][start["text"]])
    return rebuild(data, start["after"], path)


def rebuild(data: Dict[str, Any], section_id: str, path: str, upto: Optional[int] = None) -> List[str]:
    """The lines of `path` after the first `upto` steps of the section (None = all)."""
    section = next(s for s in data["sections"] if s["id"] == section_id)
    file = section["files"][path]
    current = _start(data, file["start"], path)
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


def _option(data: Dict[str, Any], item_id: str, n: int) -> Dict[str, Any]:
    return next(o for o in next(i for i in items_of(data) if i["id"] == item_id)["options"] if o["n"] == n)


def option_before(data: Dict[str, Any], item_id: str, n: int, k: int) -> List[str]:
    """The lines of the file of step k (from 1) of option n of an item, before the step. The parts of the step
    replace lines of this list, and its removed lines are from this list."""
    option = _option(data, item_id, n)
    step = option["steps"][k - 1]
    if step["start"] is not None and step["start"].get("prev"):  # after the previous step of the option on this file
        previous = max(j for j in range(1, k) if option["steps"][j - 1]["file"] == step["file"])
        return rebuild_option(data, item_id, n, previous)
    return _start(data, step["start"], step["file"])


def rebuild_option(data: Dict[str, Any], item_id: str, n: int, k: int) -> List[str]:
    """The lines of the file after step k (from 1) of option n of an item, with all the parts of the step."""
    step = _option(data, item_id, n)["steps"][k - 1]
    current = option_before(data, item_id, n, k)
    for part in sorted(step["parts"], key=lambda p: p["at"], reverse=True):
        current[part["at"]:part["at"] + part["del"]] = part["add"]
    return current


def _parts(parts: List[Part]) -> List[Dict[str, Any]]:
    return [{"at": p.at, "del": len(p.old), "add": list(p.new)} for p in parts]


def _item(review: Dict[str, Any], item_id: str, item_hash: str, state: Tuple[str, str]) -> Dict[str, Any]:
    return {"hash": item_hash, "state": state[0], "label": state[1], "thread": _thread(review, item_id),
            "options": None}


def _options(review: Dict[str, Any], item: Dict[str, Any], repo: str, data: Dict[str, Any], touched: Dict[str, str],
             text_index: Callable[[str], int]) -> Optional[List[Dict[str, Any]]]:
    """The options of an item in the page data. An option of a step has steps that start at the head of the branch:
    after the last section that touches the file when its rebuild is the head's text, after the previous step of
    the option on the same file, from a text, or from nothing (a new file)."""
    options = current_options(review, item["id"])
    if not options:
        return None
    found = []  # type: List[Dict[str, Any]]
    for n, option in enumerate(options, 1):
        shown = {"n": n, "text": option["text"], "hash": review_file.content_hash(option)}  # type: Dict[str, Any]
        if item["type"] == "step":
            shown["steps"] = []
            seen = set()  # type: set
            for step, (path, before, after) in zip(option["steps"], option_steps(repo, review["branch"]["head"], option)):
                if before is None:
                    start = None  # type: Optional[Dict[str, Any]]
                elif path in seen:
                    start = {"prev": True}
                elif path in touched and "".join(rebuild(data, touched[path], path)) == before:
                    start = {"after": touched[path]}
                else:
                    start = {"text": text_index(before)}
                seen.add(path)
                shown["steps"].append({"file": path, "text": step["text"], "start": start,
                                       "parts": _parts(diff_parts(before or "", after)), "summary": None})
        found.append(shown)
    return found


def page_data(review: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]], repo: str) -> Dict[str, Any]:
    """The page data: the object that the template reads as `data`. The cut must be free of errors."""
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
               "from": section.get("from"), "files": {}, "steps": []}  # type: Dict[str, Any]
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
            # For a file with a new path, diff.old is the text at the old path, so the start is that text.
            out["files"][path] = {"start": start, "parts": _parts(list(diff.parts)), "summary": diff.summary,
                                  "mode": diff.mode, "status": diff.status, "old_path": diff.old_path}
            stat.append([path, sum(len(p.new) for p in diff.parts), sum(len(p.old) for p in diff.parts), diff.summary])
            if not diff.summary:
                touched[path] = sid
        out["commit"] = {"id": sid, "type": "commit", "n": n, "of": total, "sha": section["commit"],
                         "message": commits[sid].message, "stat": stat,
                         **_item(review, sid, item_hashes[sid], labels[sid])}
    for item in items_of(data):  # after all the sections: an option starts at the head of the branch
        item["options"] = _options(review, item, repo, data, touched, text_index)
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


def prism_code(path: Optional[str] = None) -> str:
    """The code of Prism for the script element of the page (`path`, else PRISM). Raise ReviewError if the code has
    <script or </script: the HTML parser can then end or extend the element at the wrong place."""
    with open(path or PRISM, encoding="utf-8") as f:
        code = f.read()
    if _SCRIPT_TAG.search(code):
        raise ReviewError("assets/prism.js has <script or </script. Make it again with make_prism.py.")
    return code


def page_text(data: Dict[str, Any]) -> str:
    """The text of review.html for the page data: the template, with the data, the code of Prism, and the title.
    Two pages of one version of the skill are different only in their data and in their title. The text of the data
    is the same after json.loads: check_page.py finds with this function if `build` wrote a file."""
    code = prism_code()  # first: if the code of Prism is not correct, no page is written
    with open(TEMPLATE, encoding="utf-8") as f:
        template = f.read()
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    text = text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    title = "<title>%s</title>" % html.escape("Walkthrough: %s v%s" % (data["name"], data["version"]))
    page = _DATA_BLOCK.sub(lambda m: m.group(1) + text + m.group(2), template)
    # A function, not a replacement string: re.sub would change each "\" of the code in a replacement string.
    page = _PRISM_BLOCK.sub(lambda m: m.group(1) + code + m.group(2), page, count=1)
    return _TITLE.sub(lambda m: title, page, count=1)


def write_page(folder: str, data: Dict[str, Any]) -> str:
    page = page_text(data)
    path = os.path.join(folder, "review.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return path


def add_auto_answers(review: Dict[str, Any], hashes: Dict[str, str]) -> None:
    """Approve each step without an answer of a section that is a picked option (`from`)."""
    for section in review["sections"]:
        source = section.get("from")
        for step in section["steps"] if source else []:
            item = review.setdefault("items", {}).setdefault(step["id"], {})
            thread = item.setdefault("thread", [])
            if not any("answer" in e for e in thread):
                thread.append({"version": review["version"], "answer": "auto", "item": source["item"],
                               "option": source["option"], "hash": hashes[step["id"]]})


def build(folder: str, warnings: Optional[List[str]] = None) -> Tuple[str, int]:
    """Write review.html for the current version. Return its path and its size in bytes.
    If `warnings` is a list, add the warnings of the check to it."""
    review = review_file.load(folder)
    repo = review_file.repo_of(folder)
    review_file.assign_ids(review)
    review_file.save(folder, review)
    notes = {}  # type: Dict[str, List[str]]
    files = review_file.section_files(review, repo, notes)
    errors, found = review_file.check(review, files, repo, notes)
    if errors:
        raise ReviewError("\n".join(errors))
    if warnings is not None:
        warnings.extend(found)
    add_auto_answers(review, review_file.hashes(review, files, review_file.section_commits(review, repo)))
    review_file.save(folder, review)
    data = page_data(review, files, repo)
    verify(data, files)
    hashes = {item["id"]: item["hash"] for item in items_of(data)}
    # The token of this build of the version: answers from an older build of the same version are refused.
    options = {item["id"]: [option["hash"] for option in item["options"]] for item in items_of(data) if item["options"]}
    data["build"] = review_file.content_hash({"hashes": hashes, "options": options})[:8]
    # `check`: the page gives a check value of its answers, and `answers` takes the text only with that value.
    review.setdefault("pages", {})[str(review["version"])] = {"hashes": hashes, "build": data["build"], "check": True}
    review_file.save(folder, review)
    path = write_page(folder, data)
    return path, os.path.getsize(path)
