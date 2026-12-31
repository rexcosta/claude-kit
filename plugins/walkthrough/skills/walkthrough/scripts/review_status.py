"""The state of a review for Claude: the items that are not approved, the work that is not done, and what an item
is. The commands `status`, `show`, and `answers` print these lines, so Claude does not read review.json.
Python 3.9, standard library only."""
from typing import Any, Dict, List, Optional, Sequence

import review_file
import review_page
from review_apply import _picked_now
from review_file import ReviewError
from review_git import Commit, FileDiff

SHOWN = 12  # the open items that one line names; the line gives the number of the others


def _names(ids: List[str]) -> str:
    more = len(ids) - SHOWN
    return ", ".join(ids[:SHOWN]) + (", and %d more" % more if more > 0 else "")


def _last_answer(review: Dict[str, Any], item_id: str) -> Optional[Dict[str, Any]]:
    answers = [e for e in review.get("items", {}).get(item_id, {}).get("thread", []) if "answer" in e]
    return answers[-1] if answers else None


def _hidden_options(review: Dict[str, Any], item_id: str) -> bool:
    """True if the item got no mark in the last version, and the last entry of Claude has options that the page
    of the current version does not show."""
    thread = review.get("items", {}).get(item_id, {}).get("thread", [])
    last = _last_answer(review, item_id)
    entries = [e for e in thread if "answer" not in e]
    return bool(last and last.get("version", 0) < review["version"] - 1 and entries and entries[-1].get("options")
                and entries[-1].get("version") != review["version"])


def _indented(text: str, by: int) -> List[str]:
    return [" " * by + line if line else "" for line in str(text).rstrip("\n").split("\n")]


def _first_line(text: Any) -> str:
    return str(text).split("\n", 1)[0]


def _step_place(step: Dict[str, Any], files: Dict[str, FileDiff]) -> str:
    """The file and the parts of a step, with the lines of its added lines in the file after the commit. For a file
    with a new path, also the old path: the file before the commit is there."""
    diff = files.get(step.get("file"))
    place = "%s %s" % (step.get("file"), " ".join(str(ref) for ref in step.get("parts", [])))
    if diff is None:
        return place
    notes = ["renamed from %s" % diff.old_path] if diff.old_path else []
    if diff.summary:
        return "%s (%s)" % (place, "; ".join(notes + [diff.summary]))
    starts = review_file.part_starts(diff)
    try:
        pieces = review_file.step_pieces(step, files)
    except ValueError:
        return place
    ranges, removed = [], 0  # type: List[str], int
    for part, a, b in pieces:
        if a == 0:
            removed += len(diff.parts[part].old)
        if b > a:
            first, last = starts[part] + a + 1, starts[part] + b
            ranges.append(str(first) if first == last else "%d-%d" % (first, last))
    if ranges:
        notes.append(("line %s" if len(ranges) == 1 and "-" not in ranges[0] else "lines %s") % ", ".join(ranges)
                     + " after the commit")
    if removed:
        notes.append("removes %d line%s" % (removed, "" if removed == 1 else "s"))
    return "%s (%s)" % (place, "; ".join(notes)) if notes else place


def item_lines(review: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]], commits: Dict[str, Commit],
               item_id: str) -> List[str]:
    """What an item is: for a step, its commit, its file with the lines after the commit, and its text; for a commit
    item, the commit and its full message; for the branch item, the name and the start of the review."""
    branch = review["branch"]
    if item_id == "branch":
        pr = ", PR %d" % branch["pr"] if branch.get("pr") is not None else ""
        return ["branch: the branch %s, from %s%s" % (branch["name"], branch["base"][:7], pr)]
    total = len(review["sections"])
    for n, section in enumerate(review["sections"], 1):
        sid = section["id"]
        if item_id == sid:
            return (["%s: the message of commit %d of %d (%s)" % (sid, n, total, section["commit"][:7])]
                    + _indented(commits[sid].message, 4))
        for k, step in enumerate(section["steps"], 1):
            if step.get("id") == item_id:
                return ["%s: step %d of %d of %s (%s %s)" % (item_id, k, len(section["steps"]), sid,
                                                              section["commit"][:7], commits[sid].subject),
                        "  " + _step_place(step, files[sid]),
                        "  Text: %s" % step.get("text", "")]
    raise ReviewError("%s is not an item of the review." % item_id)


def thread_lines(review: Dict[str, Any], item_id: str) -> List[str]:
    """The thread of an item: the marks of the user and the entries of Claude, with the texts of the alternatives."""
    item = review.get("items", {}).get(item_id, {})
    out = []  # type: List[str]
    for entry in item.get("thread", []):
        version, answer = entry.get("version"), entry.get("answer")
        if answer == "ok":
            out.append("  v%s: approved" % version)
        elif answer == "auto":
            out.append("  v%s: approved, because it is the code of option %s of %s" % (version, entry.get("option"), entry.get("item")))
        elif answer == "no":
            note = _indented(entry.get("note", ""), 4)
            out.append("  v%s note: %s" % (version, note[0].strip() if note else ""))
            out.extend(note[1:])
        elif answer == "pick":
            out.append("  v%s: picked option %s" % (version, entry.get("option")))
        else:
            if "reply" in entry:
                reply = _indented(entry["reply"], 4)
                out.append("  v%s reply: %s" % (version, reply[0].strip() if reply else ""))
                out.extend(reply[1:])
            for n, option in enumerate(entry.get("options") or [], 1):
                steps = option.get("steps") or []
                paths = list(dict.fromkeys(str(step.get("file")) for step in steps))
                out.append("  v%s option %d: %s%s" % (version, n, _first_line(option.get("text", "")),
                                                     " (%d step%s: %s)" % (len(steps), "" if len(steps) == 1 else "s",
                                                                           ", ".join(paths)) if steps else ""))
                if not steps:  # a commit message or a branch name: all the text
                    out.extend(_indented(option.get("text", ""), 6)[1:])
                out.extend(_option_steps(option, 6))
    applied = item.get("applied")
    if applied:
        made = applied.get("commit") or applied.get("name")
        out.append("  applied: %s%s" % ("option %s" % applied["option"] if "option" in applied else "reword",
                                       ", %s" % (made[:7] if applied.get("commit") else made) if made else ", not in a commit"))
    return out


def _option_steps(option: Dict[str, Any], by: int) -> List[str]:
    """The file and the text of each step of an option of a step item."""
    return ["%s%d. %s: %s" % (" " * by, k, step.get("file"), _first_line(step.get("text", "")))
            for k, step in enumerate(option.get("steps") or [], 1) if isinstance(step, dict)]


def show(review: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]], repo: str, ids: Sequence[str]) -> List[str]:
    """The lines of the `show` command: what each item is, and its thread."""
    commits = review_file.section_commits(review, repo)
    out = []  # type: List[str]
    for item_id in ids:
        out.extend(item_lines(review, files, commits, item_id))
        out.extend(thread_lines(review, item_id))
    return out


def marked_items(review: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]], repo: str, version: int) -> List[str]:
    """For `answers`: what each item with a `no` mark or a `pick` mark of `version` is, and the text of each
    selected alternative. Thus Claude knows the code of a note, also in a session that did not write the steps."""
    commits = review_file.section_commits(review, repo)
    out = []  # type: List[str]
    for item_id in ["branch"] + [i for s in review["sections"] for i in [x["id"] for x in s["steps"] if x.get("id")] + [s["id"]]]:
        last = _last_answer(review, item_id)
        if not last or last.get("version") != version or last["answer"] not in ("no", "pick"):
            continue
        out.extend(item_lines(review, files, commits, item_id))
        if last["answer"] == "pick":
            text = _indented((last.get("picked") or {}).get("text", ""), 4)
            out.append("  Picked option %s: %s" % (last.get("option"), text[0].strip() if text else ""))
            out.extend(text[1:])
            out.extend(_option_steps(last.get("picked") or {}, 4))
    return (["The items of these marks:"] + out) if out else []


def _reword_plan(review: Dict[str, Any], to_reword: List[str], commits: Dict[str, Commit]) -> List[str]:
    """What `reword` does for the items in `to_reword`: the new messages, the new name, and the commits that get
    new hashes (each commit with a new message, and each commit after it)."""
    out = []  # type: List[str]
    first = None  # type: Optional[int]
    for n, section in enumerate(review["sections"]):
        if section["id"] in to_reword:
            first = n if first is None else first
            out.append("  %s gets this message:" % section["id"])
            out.extend(_indented(_picked_now(review, section["id"])["text"], 4))
    if "branch" in to_reword:
        out.append("  The branch gets the name %s." % _picked_now(review, "branch")["text"])
    if first is None:
        out.append("  reword makes no new commits.")
    else:
        out.append("  reword makes new commits, with new hashes, for:")
        out.extend("    %s %s %s" % (section["id"], section["commit"][:7], commits[section["id"]].subject)
                   for section in review["sections"][first:])
    return out


def first_line(review: Dict[str, Any], states: Dict[str, Any], order: List[str]) -> str:
    """The version, the branch with its last commit and its PR, and the number of the items in each state."""
    branch = review["branch"]  # the head: Claude reads the files of an alternative there (git show HEAD:PATH)
    count = {name: sum(1 for i in order if states[i][0] in kinds)
             for name, kinds in (("approved", ("approved",)), ("disapproved", ("disapproved",)), ("open", ("open", "changed")))}
    pr = ", PR %d" % branch["pr"] if branch.get("pr") is not None else ""
    steps = sum(len(section["steps"]) for section in review["sections"])
    return "Version %d (%s at %s%s): %s, %s, %s (%d approved, %d disapproved, %d open)." % (
        review["version"], branch["name"], branch["head"][:7], pr, _count(len(review["sections"]), "commit"),
        _count(steps, "step"), _count(len(order), "item"), count["approved"], count["disapproved"], count["open"])


def _count(n: int, word: str) -> str:
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def _states(review: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]], repo: str) -> Any:
    errors = [e for e in review_file.check_cut(review, files)[0] if not e.endswith(": no steps")]
    if errors:
        raise ReviewError("\n".join(errors))
    hashes = review_file.hashes(review, files, review_file.section_commits(review, repo))
    states = review_page.states(review, hashes)
    return states, [item_id for item_id in review_file.item_ids(review) if item_id in states]


def summary(review: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]], repo: str) -> str:
    """The first line of the status, for `build`."""
    states, order = _states(review, files, repo)
    return first_line(review, states, order)


def status(review: Dict[str, Any], files: Dict[str, Dict[str, FileDiff]], repo: str) -> List[str]:
    """The lines of the `status` command. The steps that have an ID must be free of errors."""
    states, order = _states(review, files, repo)
    new_steps = ["%s.step%d" % (section["id"], n) for section in review["sections"]
                 for n, step in enumerate(section["steps"], 1) if not step.get("id")]
    disapproved = [i for i in order if states[i][0] == "disapproved"]
    still_open = [i + (" (changed)" if states[i][0] == "changed" else "") for i in order
                  if states[i][0] in ("open", "changed")]
    lines = [first_line(review, states, order)]
    no_steps = [s["id"] for s in review["sections"] if not s["steps"] and files[s["id"]]]
    if no_steps:
        lines.append("No steps: %s." % ", ".join(no_steps))
    if new_steps:
        lines.append("New steps without an ID: %s. Run build." % _names(new_steps))
    if still_open:
        lines.append("Open: %s." % _names(still_open))
    if disapproved:
        lines.append("Disapproved: %s." % ", ".join(disapproved))
    no_reply = [i for i in disapproved if review_file.new_note(review, i) is not None]
    if no_reply:
        lines.append("No reply to the note: %s." % ", ".join(no_reply))
    hidden = [i for i in disapproved if _hidden_options(review, i)]
    if hidden:
        lines.append("The alternatives do not show in this version: %s." % ", ".join(hidden))
    to_apply, loose, different, to_reword = [], [], [], []  # type: List[str], List[str], List[str], List[str]
    for item_id in order:
        last = _last_answer(review, item_id)
        if not last or last["answer"] != "pick":
            continue
        applied = review["items"][item_id].get("applied")
        if "." not in item_id:  # the branch item or a commit item
            picked = _picked_now(review, item_id)
            if picked is not None and not (item_id == "branch" and picked["text"] == review["branch"]["name"]):
                to_reword.append(item_id)
            continue
        name = "%s (option %s)" % (item_id, last.get("option"))
        if applied is None or applied["version"] <= last["version"]:
            to_apply.append(name)
        elif "commit" not in applied:
            (loose if applied.get("head") == review["branch"]["head"] else different).append(name)
    if to_apply:
        lines.append("Picked, not applied: %s." % ", ".join(to_apply))
    if loose:
        lines.append("Applied, not in a commit: %s." % ", ".join(loose))
    if different:
        lines.append("Applied, but the commit is different: %s." % ", ".join(different))
    if to_reword:
        lines.append("Picked, not reworded: %s." % ", ".join(to_reword))
        lines.extend(_reword_plan(review, to_reword, review_file.section_commits(review, repo)))
    complete = not disapproved and not still_open and not new_steps and not no_steps
    lines.append("All the items are approved." if complete else "Not all the items are approved.")
    return lines
