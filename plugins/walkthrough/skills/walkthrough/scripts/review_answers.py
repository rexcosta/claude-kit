"""Read the answers text of the walkthrough page into the review file. "The Text of the Marks" of
references/review-file.md gives its format."""
import copy
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

import review_page
from review_file import content_hash

KINDS = ("branch", "before", "after")
# The two last fields: the build of the page, and the check value of the lines after the first line
_HEADER = re.compile(r"walkthrough-answers ([^ \t]+) ([^ \t]+) v([0-9]+)(?: ([^ \t]+))?(?: ([^ \t]+))?")
# The characters that are blanks for the check value: the control characters, the space, and the line ends of Unicode
_BLANKS = re.compile("[\x00-\x20\x7f\x85\u2028\u2029]+")
_SPACES = re.compile(r"[ \t]+")
_NO = re.compile(r"([^ \t]+)[ \t]+(.+)", re.S)


class AnswersError(ValueError):
    pass


@dataclass
class Entry:
    id: str
    answer: str  # "ok", "no" or "pick"
    note: Optional[str] = None
    option: Optional[int] = None


@dataclass
class Answers:
    name: str
    kind: str
    version: int
    entries: List[Entry]
    build: Optional[str] = None  # the token of the build of the page, from the first line
    check: Optional[str] = None  # the check value that the page gave, from the end of the first line
    computed: str = ""           # the check value of the lines that `parse` read


def encode_note(text: str) -> str:
    """The note on one line: the exact inverse of `oneLine` in the page, without its trim."""
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\\", "\\\\").replace("\n", "\\n")


def decode_note(text: str) -> str:
    """Read left to right: `\\\\` is a backslash and `\\n` is a line feed. Any other pair stays as it is."""
    out = []  # type: List[str]
    i = 0
    while i < len(text):
        pair = text[i:i + 2]
        if pair == "\\\\":
            out.append("\\")
            i += 2
        elif pair == "\\n":
            out.append("\n")
            i += 2
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def check_value(lines: Sequence[str]) -> str:
    """The check value of the lines after the first line of the answers: FNV-1a with 32 bits, as 8 hexadecimal
    digits, on the UTF-8 bytes of the lines with one line feed between two lines. `checkValue` of the page gives the
    same value. A program between the page and this script can change the blanks of the text. Thus, each group of
    blanks and control characters in a line is one space, and such a group at an end of a line does not count."""
    text = "\n".join(_BLANKS.sub(" ", line).strip(" ") for line in lines)
    value = 0x811C9DC5
    for byte in text.encode("utf-8", "replace"):
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return "%08x" % value


def parse(text: str) -> Answers:
    # Only "\n" ends a line, and only " ", tab, and CR are trimmed: a note may hold U+2028, U+0085, \x0b, \x0c, \x1c-\x1f.
    numbered = [(n, line.strip(" \t\r")) for n, line in enumerate(text.split("\n"), 1)]
    numbered = [(n, line) for n, line in numbered if line]
    if not numbered:
        raise AnswersError("line 1: The answers are empty.")
    n, line = numbered[0]
    head = _HEADER.fullmatch(line)
    if not head:
        raise AnswersError("line %d: Expected the first line `walkthrough-answers <name> <kind> v<N> <build> <check>`." % n)
    if head.group(2) not in KINDS:
        raise AnswersError("line %d: The kind %s is not one of %s." % (n, head.group(2), ", ".join(KINDS)))
    entries = []  # type: List[Entry]
    seen = set()  # type: set

    def add(n: int, entry: Entry) -> None:
        if entry.id in seen:
            raise AnswersError("line %d: %s is in the answers more than once." % (n, entry.id))
        seen.add(entry.id)
        entries.append(entry)

    for n, line in numbered[1:]:
        word, _, rest = re.match(r"([^ \t]*)([ \t]*)(.*)", line, re.S).groups()
        if word == "ok":
            ids = _SPACES.split(rest) if rest else []
            if not ids:
                raise AnswersError("line %d: `ok` needs at least one ID." % n)
            for item_id in ids:
                add(n, Entry(item_id, "ok"))
        elif word == "no":
            found = _NO.fullmatch(rest)
            if not found:
                raise AnswersError("line %d: `no` needs an ID and a note." % n)
            add(n, Entry(found.group(1), "no", note=decode_note(found.group(2))))
        elif word == "pick":
            parts = _SPACES.split(rest) if rest else []
            if len(parts) != 2 or not re.fullmatch(r"[0-9]+", parts[1]) or int(parts[1]) < 1:
                raise AnswersError("line %d: `pick` needs an ID and an option number." % n)
            add(n, Entry(parts[0], "pick", option=int(parts[1])))
        else:
            raise AnswersError("line %d: Unknown word `%s`. Use ok, no, or pick." % (n, word))
    return Answers(head.group(1), head.group(2), int(head.group(3)), entries, head.group(4), head.group(5),
                   check_value([line for _, line in numbered[1:]]))


def record(review: Dict[str, Any], answers: Answers, text: str) -> List[str]:
    """Write the answers into the threads, add the round, and go to the next version. On an error, nothing changes."""
    if answers.name != review["name"]:
        raise AnswersError("These answers are for the review %s, not %s." % (answers.name, review["name"]))
    if answers.version != review["version"]:
        raise AnswersError("These answers are for version %d, but the review is at version %d. "
                           "Tell the user to reload the page." % (answers.version, review["version"]))
    version = review["version"]
    page = review.get("pages", {}).get(str(version))
    if page is None:
        raise AnswersError("No page of version %d was built." % version)
    if answers.build is None or answers.build != page.get("build"):  # a later build of the version replaced the page
        raise AnswersError("These answers are from another build of version %d. "
                           "Tell the user to reload the page and send them again." % version)
    if page.get("check"):  # the page of this build gives a check value of its lines
        if answers.check is None:
            raise AnswersError("These answers have no check value in the first line. "
                               "Write all the text of the user into the file again, with no change.")
        if answers.check != answers.computed:
            raise AnswersError("The text of these answers is not the text that the page gave: the check value of the "
                               "page is %s, and the check value of this text is %s. Write all the text of the user "
                               "into the file again, with no change." % (answers.check, answers.computed))
    hashes = page["hashes"]
    for entry in answers.entries:
        if entry.id not in hashes:
            raise AnswersError("%s is not an item of the page of version %d." % (entry.id, version))
        if entry.answer == "pick":
            options = review_page.current_options(review, entry.id)
            if not options:
                raise AnswersError("%s has no options in version %d." % (entry.id, version))
            if not 1 <= (entry.option or 0) <= len(options):
                raise AnswersError("%s has no option %s in version %d." % (entry.id, entry.option, version))
    counts = {"ok": 0, "no": 0, "pick": 0}
    notes, picks = [], []  # type: List[str], List[str]
    for entry in answers.entries:
        mark = {"version": version, "answer": entry.answer}  # type: Dict[str, Any]
        if entry.answer == "no":
            mark["note"] = entry.note
            notes.append("no %s: %s" % (entry.id, entry.note))
        if entry.answer == "pick":  # the hash and a copy of the option as Claude wrote it, and the hash of the item
            option = review_page.current_options(review, entry.id)[entry.option - 1]
            mark.update(option=entry.option, hash=content_hash(option), item_hash=hashes[entry.id],
                        picked=copy.deepcopy(option))
            picks.append("pick %s: option %d" % (entry.id, entry.option))
        else:
            mark["hash"] = hashes[entry.id]
        review.setdefault("items", {}).setdefault(entry.id, {}).setdefault("thread", []).append(mark)
        counts[entry.answer] += 1
    review.setdefault("rounds", []).append({"version": version, "text": text})
    review["version"] = version + 1
    still_open = [i for i, (state, _) in review_page.states(review, hashes).items() if state in ("open", "changed")]
    return (["Read the answers of version %d: %d approved, %d disapproved, %d picked. The page is now version %d."
             % (version, counts["ok"], counts["no"], counts["pick"], version + 1)]
            + notes + picks + ["Open: %d items." % len(still_open)])
