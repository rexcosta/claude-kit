"""Put the steps and the replies that Claude writes into the review file. Python 3.9, standard library only.

Claude writes a small JSON file, and `steps` or `reply` puts it into review.json. Thus Claude does not read or
change review.json, and the hashes, the marks, the pages, and the rounds stay as the scripts wrote them."""
import copy
import json
from typing import Any, Dict, List, Tuple

import review_file
from review_file import ReviewError, _entry_errors
from review_git import FileDiff

_STEP_FIELDS = ("id", "file", "parts", "text")
_ENTRY_FIELDS = ("version", "reply", "options")


def read_json(path: str) -> Any:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise ReviewError("Cannot read %s: %s" % (path, e))


def _step_form_errors(sid: str, steps: Any) -> List[str]:
    if not isinstance(steps, list):
        return ["%s: the steps are not a list" % sid]
    errors = []  # type: List[str]
    for n, step in enumerate(steps, 1):
        name = "%s.step%d" % (sid, n)
        if not isinstance(step, dict):
            errors.append("%s: not an object" % name)
            continue
        for key in step:
            if key not in _STEP_FIELDS:
                errors.append('%s: "%s" is not a field of a step (use file, parts, and text)' % (name, key))
        if not isinstance(step.get("file", ""), str):
            errors.append("%s: the file is not a text" % name)
        if not isinstance(step.get("text", ""), str):
            errors.append("%s: the text is not a text" % name)
        if not isinstance(step.get("parts", []), list):
            errors.append("%s: the parts are not a list" % name)
        if not isinstance(step.get("id", ""), str):
            errors.append("%s: the ID is not a text" % name)
    return errors


def put_steps(review: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]], new: Any) -> Tuple[List[str], List[str]]:
    """Replace the steps of the sections in `new` ({section ID: [steps]}). Return (errors, lines).
    With errors, the review does not change. A step without an ID keeps the ID of the step of its section that has
    the same file and the same parts: its code did not change, so its marks stay."""
    if not isinstance(new, dict) or not new:
        raise ReviewError('The file must be an object with the steps of each section: {"c1": [{"file": …}]}.')
    sections = {section["id"]: section for section in review["sections"]}
    errors = []  # type: List[str]
    for sid, steps in new.items():
        errors.extend(_step_form_errors(sid, steps) if sid in sections else ["%s: not a section of the review" % sid])
    if errors:
        return errors, []
    trial = copy.deepcopy(review)
    for section in trial["sections"]:
        if section["id"] not in new:
            continue
        steps = [dict(step) for step in new[section["id"]]]
        given = {step["id"] for step in steps if step.get("id")}
        free = [old for old in section["steps"] if old.get("id") and old["id"] not in given]
        for step in steps:
            if step.get("id"):
                continue
            step.pop("id", None)
            same = next((old for old in free if old.get("file") == step.get("file")
                         and old.get("parts") == step.get("parts")), None)
            if same is not None:
                step["id"] = same["id"]
                free.remove(same)
        section["steps"] = steps
    errors, warnings = review_file.check_cut(trial, files, only=list(new))
    if errors:
        return errors, []
    review["sections"] = trial["sections"]
    lines = ["%s: %s" % (section["id"], _count(len(section["steps"]), "step"))
             for section in review["sections"] if section["id"] in new]
    lines += ["warning: " + line for line in warnings]
    empty = [section["id"] for section in review["sections"] if not section["steps"] and files[section["id"]]]
    lines.append("No steps: %s." % ", ".join(empty) if empty else "All the sections have steps.")
    return [], lines


def put_replies(review: Dict[str, Any], repo: str, new: Any) -> Tuple[List[str], List[str]]:
    """Put an entry of Claude at the current version into the thread of each item in `new`
    ({item ID: {"reply": …, "options": […]}}). Return (errors, lines). With errors, the review does not change.
    The entry replaces an entry of Claude that the item has at this version."""
    if not isinstance(new, dict) or not new:
        raise ReviewError('The file must be an object with the entry of each item: {"c1.s1": {"reply": "…"}}.')
    version = review["version"]
    kinds = review_file.item_kinds(review)
    trial = copy.deepcopy(review)
    errors, warnings, lines = [], [], []  # type: Tuple[List[str], List[str], List[str]]
    for item_id, entry in new.items():
        if item_id not in kinds:
            errors.append("%s: not an item of the review" % item_id)
            continue
        if not isinstance(entry, dict):
            errors.append("%s: not an object" % item_id)
            continue
        unknown = [key for key in entry if key not in _ENTRY_FIELDS]
        if unknown:
            errors.extend('%s: "%s" is not a field of an entry (use reply and options)' % (item_id, key) for key in unknown)
            continue
        if "version" in entry and entry["version"] != version:
            errors.append("%s: the review is at version %d, not %r (you can omit the version)"
                          % (item_id, version, entry["version"]))
            continue
        if "reply" not in entry and not entry.get("options"):
            errors.append("%s: no reply and no options" % item_id)
            continue
        written = {"version": version}  # type: Dict[str, Any]
        if "reply" in entry:
            written["reply"] = entry["reply"]
        if entry.get("options"):
            written["options"] = entry["options"]
        more_errors, more_warnings = _entry_errors(trial, repo, item_id, kinds[item_id], written)
        errors.extend(more_errors)
        warnings.extend(more_warnings)
        thread = trial.setdefault("items", {}).setdefault(item_id, {}).setdefault("thread", [])
        thread[:] = [old for old in thread if "answer" in old or old.get("version") != version]
        thread.append(written)
        options = written.get("options") or []
        lines.append("%s: %s" % (item_id, ", ".join((["reply"] if "reply" in written else [])
                                                    + ([_count(len(options), "option")] if options else []))))
    if errors:
        return errors, []
    review["items"] = trial["items"]
    lines += ["warning: " + line for line in warnings]
    notes = [item_id for item_id in review_file.item_ids(review) if review_file.new_note(review, item_id) is not None]
    if notes:
        lines.append("No reply to the note: %s." % ", ".join(notes))
    elif any(entry.get("answer") == "no" and entry.get("version") == version - 1
             for item in review["items"].values() for entry in item.get("thread", [])):
        lines.append("All the notes of version %d have a reply." % (version - 1))
    return [], lines


def _count(n: int, word: str) -> str:
    return "%d %s%s" % (n, word, "" if n == 1 else "s")
