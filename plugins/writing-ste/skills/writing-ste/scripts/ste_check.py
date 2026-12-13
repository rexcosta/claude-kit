"""Check a text against ASD-STE100 Simplified Technical English (STE).

Usage:
    python3 ste_check.py [--data FOLDER] [--errors] [--words FILE] [--dictionary FILE] FILE...
    python3 ste_check.py [--data FOLDER] --lookup WORD...
    python3 ste_check.py [--data FOLDER] --add ROW...
    python3 ste_check.py [--data FOLDER] --status

The data folder of the plugin (default: $CLAUDE_PLUGIN_DATA, or
~/.claude/plugins/data/writing-ste-claude-kit) contains the dictionary file
ste100-dictionary.json. With --status, the checker does only the dictionary
check: the output starts with OK or ERROR, and the exit code is always 0.

The checker reads Markdown or plain text. If FILE is "-", it reads the text from
standard input. It does not check front matter, code blocks, inline code, URLs,
or text in quotation marks (rule 8.6: quoted text counts as one word). The
checker reads two word lists of technical nouns (TN) and technical verbs (TV):
the general word list of the plugin (data/ste-word-list.md) and the word list of
the user (ste-word-list.md in the data folder). All projects use the same two
word lists. Only the word list of the user gives findings: the tests of the plugin
examine the general list.

Each finding is an ERROR (the text does not obey a rule) or a REVIEW item (a
person must examine the word or the sentence: the checker cannot find if it is
correct). The output has one line for each file with its totals, then the
findings of the file. With --errors, the REVIEW items do not show, but the totals
include them. The exit code is 1 if there are errors, 0 if there are none, and 2
for a usage error.

With --add, the checker adds rows to the word list of the user. Each ROW is
"WORD | TYPE | CATEGORY | FORMS | INFORMATION": the type is TN or TV, and the
last two cells are optional. If one row is not correct, the list does not change.
"""
import argparse
import bisect
import json
import os
import re
import sys
from collections import namedtuple
from html import unescape
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN_ID = "writing-ste-claude-kit"
DICTIONARY_FILE = "ste100-dictionary.json"
# Increase this number when a change of build_dictionary.py changes the dictionary file.
BUILDER_VERSION = 3
WORDS_FILE = "ste-word-list.md"
GENERAL_WORDS = HERE.parent / "data" / WORDS_FILE
ASD_URL = "https://www.asd-ste100.org"
STDIN_NAME = "(standard input)"  # the name of the text that "-" reads
# The text of a new word list of the user, and the table that --add makes in a list.
USER_LIST_START = """\
# STE Word List of the User

This list gives the technical nouns (TN) and the technical verbs (TV) of the user. \
The STE checker reads this list and the general word list of the plugin.
"""
TABLE_HEADER = ["| Word | Type | Category | Forms | Information |", "|---|---|---|---|---|"]
ROW_FORMAT = "WORD | TYPE | CATEGORY | FORMS | INFORMATION"

INSTRUCTION_LIMIT = 20  # rule 5.1
DESCRIPTION_LIMIT = 25  # rule 6.3
PARAGRAPH_LIMIT = 6     # rule 6.6
TN_CATEGORIES = {str(n) for n in range(1, 23)}                  # rule 1.5
TV_CATEGORY_RE = re.compile(r"^(1[a-f]?|2[a-c]?|3[a-f]?|4)$")  # rule 1.12
# The type of a technical word: (part of speech, name, rule).
TECHNICAL = {"TN": ("n", "noun", "1.5"), "TV": ("v", "verb", "1.12")}

Finding = namedtuple("Finding", "level rule line message")

OPAQUE = "\ue000"  # code, a URL, or quoted text: one word that is not checked
PAREN = "\ue001"   # text in parentheses: one word in its sentence (rule 8.5)

# A word starts with a letter. Digits before or after the letter make one identifier
# ("2FA", "STE100"). In "20-minute", the word is "minute".
WORD_RE = re.compile(r"[0-9]*[A-Za-z][A-Za-z0-9'’]*(?:-[A-Za-z0-9][A-Za-z0-9'’]*)*")
TOKEN_RE = re.compile(OPAQUE + "|" + PAREN
                      + r"|[A-Za-z0-9][A-Za-z0-9'’]*(?:[-.,:/][A-Za-z0-9][A-Za-z0-9'’]*)*%?")
CONTRACTION_RE = re.compile(
    r"\b[A-Za-z]+n['’]t\b|\b[A-Za-z]+['’](?:re|ve|ll|d|m)\b"
    r"|\b(?:it|that|there|here|what|who|let|he|she|where|how)['’]s\b", re.I)
LATIN_RE = re.compile(r"\b(?:e\.\s?g|i\.\s?e|etc|viz|cf)\b\.?", re.I)
SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+(?=[\"“(\[]?[A-Z0-9" + OPAQUE + r"])")
UNITS = {"mm", "cm", "m", "km", "in", "ft", "kg", "g", "mg", "lb", "l", "ml", "s",
         "ms", "min", "h", "kb", "mb", "gb", "tb", "hz", "khz", "mhz", "ghz", "v",
         "a", "w", "kw", "psi", "kpa", "bar", "ohms", "%"}
# A note of the dictionary that tells how to use the word, or which word to use, gives a
# REVIEW item. A note that only refers to a different text ("Refer to ...") or that gives a
# permission ("You can also ...") shows only with --lookup: such a note is on frequent words.
NOTE_REVIEW_RE = re.compile(r"(?:Do not|Use |For |Be accurate|This word)")
# A modal verb has only one form: there is no "musts" and no "willed".
MODAL_VERBS = {"can", "cannot", "could", "may", "might", "must", "shall", "should",
               "will", "would"}
# Words that can start a condition before an instruction: "If ..., do ...".
CONDITIONS = {"if", "when", "before", "after", "while", "until", "unless", "to",
              "for", "during", "in", "on", "at", "with", "without", "from", "as",
              "where", "because", "then"}

HEADING_RE = re.compile(r"^#{1,6}\s+(.*?)\s*#*$")
ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
SEPARATOR_CELL_RE = re.compile(r"^:?-{2,}:?$")
FRONT_MATTER_KEY_RE = re.compile(r"^[A-Za-z_][\w-]*\s*:")
INDENT_RE = re.compile(r"^(?: {4,}|\t)")
CODE_RE = re.compile(r"(`+)(.+?)\1", re.S)
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
URL_RE = re.compile(r"<?https?://[^\s>)]+>?")
TAG_RE = re.compile(r"</?[A-Za-z][^>]*>")
QUOTE_RE = re.compile(r"\"[^\"]*\"|“[^”]*”")
# An apostrophe has a letter before it or after it ("the valve's cap", "the valves' caps").
SINGLE_QUOTE_RE = re.compile(r"(?<![A-Za-z0-9])'[^'\n]*'(?![A-Za-z0-9])"
                             r"|‘[^’\n]*’(?![A-Za-z0-9])")
EMPHASIS_RE = re.compile(r"\*\*|__|(?<![A-Za-z0-9])[*_]|[*_](?![A-Za-z0-9])")


def plural_forms(word):
    head, _, last = word.rpartition(" ")
    prefix = head + " " if head else ""
    if re.search(r"(s|x|z|ch|sh)$", last):
        return [prefix + last + "es"]
    if re.search(r"[^aeiou]y$", last):
        return [prefix + last[:-1] + "ies"]
    return [prefix + last + "s"]


def regular_verb_forms(word):
    """Return the third person and past forms of a regular verb.

    A doubled final consonant ("committed") is added as a second spelling,
    because the stress of the word decides it ("edited").
    """
    first, sep, tail = word.partition(" ")
    if re.search(r"(s|x|z|ch|sh)$", first):
        forms = [first + "es", first + "ed"]
    elif re.search(r"[^aeiou]y$", first):
        forms = [first[:-1] + "ies", first[:-1] + "ied"]
    elif first.endswith("e"):
        forms = [first + "s", first + "d"]
    else:
        forms = [first + "s", first + "ed"]
        if re.search(r"[^aeiou][aeiou][^aeiouwxy]$", first):
            forms.append(first + first[-1] + "ed")
    return [f + sep + tail for f in forms]


def add_form(form, single, phrases, value):
    """Add a form to single, and a form with more than one word also to phrases.

    A token of a text has no spaces, so only --lookup finds a phrase in single.
    """
    parts = form.split()
    single.setdefault(" ".join(parts), []).append(value)
    if len(parts) > 1 and all(WORD_RE.fullmatch(p) for p in parts):
        phrases.setdefault(parts[0], []).append(tuple(parts))


def phrase_length(phrases, keys, i):
    best = 0
    for phrase in phrases.get(keys[i], ()):
        if len(phrase) > best and tuple(keys[i:i + len(phrase)]) == phrase:
            best = len(phrase)
    return best


class Dictionary:
    """The words of the ASD-STE100 dictionary, from build_dictionary.py."""

    def __init__(self, data):
        self.source = data.get("source") or "ASD-STE100"
        # A file from before the builder had versions has no version.
        builder = data.get("builder")
        self.builder = builder if isinstance(builder, int) else 1
        self.approved, self.phrases, self.not_approved, self.verbs = {}, {}, {}, set()
        for e in data["approved"]:
            e = dict(e, meaning=clean(e.get("meaning")), note=clean(e.get("note")))
            forms = [e["word"]] + list(e.get("forms") or [])
            if e["pos"] == "v" and not e.get("forms") and e["word"] not in MODAL_VERBS:
                forms += regular_verb_forms(e["word"])
            if e["pos"] == "n":
                forms += plural_forms(e["word"])
            for form in forms:
                add_form(form, self.approved, self.phrases, e)
            if e["pos"] == "v":
                self.verbs.add(e["word"].split()[0])
        for e in data["not_approved"]:
            e = dict(e, note=clean(e.get("note")), alternatives=[clean(a) for a in e["alternatives"]])
            self.not_approved.setdefault(e["word"], []).append(e)

    def is_approved(self, word):
        return word in self.approved

    def reviews(self, word):
        """Return the REVIEW findings for an approved word, as (rule, message)."""
        entries = list({id(e): e for e in self.approved[word]}.values())
        found = []
        other_pos = [n for n in self.not_approved.get(word, [])
                     if n["pos"] not in {e["pos"] for e in entries}]
        if other_pos:
            message = '"%s" is approved only as %s.' % (word, ", ".join(
                "%s (%s)" % (e["word"].upper(), e["pos"]) for e in entries))
            for n in other_pos:
                message += " As %s (%s), %s" % (word, n["pos"], replacement(n))
            found.append(("1.2", message))
        for e in entries:
            if e.get("restricted"):
                found.append(("1.3", '"%s" (%s) is approved only with the meaning "%s". %s' % (
                    word, e["pos"], e["meaning"], other_meanings(e))))
            if e.get("note") and NOTE_REVIEW_RE.match(e["note"]):
                found.append(("1.3", '"%s" (%s): %s' % (word, e["pos"], note_text(e))))
        return found

    def not_approved_message(self, word, page=False):
        return '"%s" is not approved. %s' % (word, " ".join(
            "As %s (%s), %s" % (word, n["pos"], replacement(n, page))
            for n in self.not_approved[word]))


def clean(text):
    """Return a text of the dictionary without the object characters of the PDF file."""
    return " ".join((text or "").replace("\ufffc", " ").split())


def note_text(entry):
    """Return the note of a dictionary entry. If it stops at a colon, add the dictionary page."""
    note = entry["note"]
    if note.endswith(":"):  # the words after the colon are not in the file
        note += " refer to dictionary page %s." % entry["page"]
    return note


def other_meanings(entry):
    """Tell which words to use for the other meanings of a word with a restricted meaning."""
    if entry.get("other_meanings"):
        return "For other meanings, use: %s." % ", ".join(entry["other_meanings"])
    return "For other meanings, refer to dictionary page %s." % entry["page"]


def replacement(entry, page=False):
    """Tell how to replace a word that is not approved.

    page: also give the page of the dictionary. Only --lookup gives it, because a
    finding of a check must be short.
    """
    if entry["alternatives"]:
        text = "use: %s." % ", ".join(entry["alternatives"])
    elif entry.get("note"):
        text = entry["note"]
    else:
        text = "use a different word or construction."
    return "%s See dictionary page %s." % (text, entry["page"]) if page else text


def default_data_folder():
    """Return the data folder of the plugin, which stays after each update."""
    if os.environ.get("CLAUDE_PLUGIN_DATA"):
        return Path(os.environ["CLAUDE_PLUGIN_DATA"])
    return Path.home() / ".claude" / "plugins" / "data" / PLUGIN_ID


class DictionaryError(Exception):
    """The dictionary file is missing or not correct. The text tells how to make it."""


def dictionary_error(path, missing):
    if missing:
        first = "ERROR: The ASD-STE100 dictionary is not installed."
    else:
        first = ("ERROR: The dictionary file is not correct: %s\n\n"
                 "Make the dictionary file again." % path)
    return "\n".join([first, ""] + build_steps(path))


def build_steps(path):
    """Return the steps that make the dictionary file at this path."""
    return [
        "1. Get the ASD-STE100 PDF file from %s." % ASD_URL,
        "2. On a Mac, use this command:",
        '   python3 -I "%s" PDF "%s"' % (HERE / "build_dictionary.py", path),
        "   NOTE: Replace PDF with the path of the PDF file.",
        "3. Use the skill again.",
    ]


def load_dictionary(path):
    """Return the dictionary in the file. Raise DictionaryError if it is missing or not correct.

    The dictionary check must never stop with a Python error, because Claude Code then
    drops the skill. Thus each error of the file or of its folder is a DictionaryError.
    """
    try:
        if not path.exists():
            error = dictionary_error(path, missing=True)
        else:
            data = json.loads(path.read_text(encoding="utf-8"))
            dictionary = Dictionary(data)
            if data["approved"] and data["not_approved"]:
                return dictionary
            error = dictionary_error(path, missing=False)
    except Exception:
        error = dictionary_error(path, missing=False)
    raise DictionaryError(error)


def status(data):
    path = data / DICTIONARY_FILE
    try:
        dictionary = load_dictionary(path)
    except DictionaryError as e:
        return str(e)
    lines = ["OK: The ASD-STE100 dictionary is installed. Source: %s. Data folder: %s" % (
        dictionary.source, data)]
    if dictionary.builder < BUILDER_VERSION:
        lines += ["", "NOTE: This version of the plugin makes a more accurate dictionary file. The"
                  " checker can use the file that you have. To make a new file, do these steps:",
                  ""] + build_steps(path)
    return "\n".join(lines)


class ProjectWords:
    """The technical nouns and verbs of the project, from a Markdown table."""

    def __init__(self, entries):
        self.entries = entries
        self.single, self.phrases, self.verbs = {}, {}, set()
        for e in entries:
            base = e["word"].lower()
            forms = [base] + e["forms"]
            if e["type"] == "TN":
                forms += plural_forms(base)
            elif e["type"] == "TV":
                forms += regular_verb_forms(base)
                self.verbs.add(base.split()[0])
            for form in forms:
                add_form(form, self.single, self.phrases, e)

    @classmethod
    def parse(cls, text, own=False):
        """Return the words of a Markdown table. own: the text is the word list of the user."""
        entries, columns = [], None
        for number, line in enumerate(text.splitlines(), 1):
            s = line.strip()
            if not s.startswith("|"):
                columns = None
                continue
            cells = [c.strip() for c in s.strip("|").split("|")]
            if columns is None:
                names = [c.lower() for c in cells]
                if "word" in names and "type" in names:
                    columns = {name: k for k, name in enumerate(names)}
                continue
            if all(SEPARATOR_CELL_RE.match(c) for c in cells if c):
                continue

            def cell(name):
                k = columns.get(name)
                return cells[k] if k is not None and k < len(cells) else ""

            word = cell("word").strip("`* ")
            if word:
                entries.append({
                    "word": word, "type": cell("type").upper(), "category": cell("category"),
                    "forms": [f.strip().lower() for f in cell("forms").split(",") if f.strip()],
                    "information": cell("information") or cell("note"),
                    "line": number, "own": own})
        return cls(entries)

    def knows(self, word):
        return word in self.single

    def reviews(self, word, dictionary):
        """Return the REVIEW findings for a word of the lists, as (rule, message).

        The dictionary can give a technical word as not approved with the same part
        of speech. Then the word must have only its technical meaning. The dictionary
        can also give a word of the user only with a different part of speech. Then
        the text must use the word only as a noun (TN) or only as a verb (TV).
        """
        found, rows, meanings = [], {}, {}
        for e in self.single[word]:
            key = (e["word"].lower(), e["type"])
            rows[key] = rows.get(key, False) or e.get("own", False)
            text = (e.get("information") or "").rstrip(". ")
            if text and text not in meanings.setdefault(key, []):
                meanings[key].append(text)
        for (base, kind), own in sorted(rows.items()):
            if kind not in TECHNICAL:
                continue
            pos, name, rule = TECHNICAL[kind]
            entries = dictionary.not_approved.get(base, [])
            listed = [n for n in entries if n["pos"] == pos]
            if listed:
                # The information of the word list tells which meaning is the technical one.
                meaning = " (%s)" % "; ".join(meanings[(base, kind)]) if meanings.get((base, kind)) else ""
                found.append((rule, '"%s" is a technical %s in a word list. Use it only with'
                              ' its technical meaning%s. %s' % (word, name, meaning, " ".join(
                                  "As %s (%s) with a different meaning, %s" % (
                                      base, pos, replacement(n)) for n in listed))))
            elif own and entries:
                found.append((rule, '"%s" is a technical %s in the word list of the user. Use it'
                              ' only as a %s. %s' % (word, name, name, " ".join(
                                  "As %s (%s), %s" % (base, n["pos"], replacement(n))
                                  for n in entries))))
        return found

    def validate(self, dictionary):
        findings = []
        for e in self.entries:
            word, kind, line = e["word"].lower(), e["type"], e["line"]
            category = re.sub(r"[\s).]", "", e["category"]).lower()
            if kind not in ("TN", "TV"):
                findings.append(Finding("ERROR", "1.5", line, '"%s": the type must be TN'
                                        ' (technical noun) or TV (technical verb).' % e["word"]))
                continue
            noun = kind == "TN"
            rule, pos, name = ("1.5", "n", "noun") if noun else ("1.12", "v", "verb")
            if noun and category not in TN_CATEGORIES:
                findings.append(Finding("ERROR", rule, line, '"%s": the category must be a'
                                        ' technical noun category, 1 to 22.' % e["word"]))
            if not noun and not TV_CATEGORY_RE.match(category):
                findings.append(Finding("ERROR", rule, line, '"%s": the category must be a'
                                        ' technical verb category: 1a to 1f, 2a to 2c,'
                                        ' 3a to 3f, or 4.' % e["word"]))
            if any(a["word"] == word and a["pos"] == pos
                   for a in dictionary.approved.get(word, [])):
                findings.append(Finding("ERROR", rule, line, '"%s" is an approved %s in the'
                                        ' dictionary. Thus, it cannot be in a word list.'
                                        % (word, name)))
        return findings

    def has(self, word, kind):
        """Tell if the lists have this word, or a form of it, with this type."""
        key = " ".join(word.lower().split())
        return any(e["type"] == kind for e in self.single.get(key, []))


def table_cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_row(row):
    """Return the entry for a row that --add got, or None if it is not a row."""
    cells = table_cells(row)
    if not 3 <= len(cells) <= 5 or not all(cells[:3]):
        return None
    cells += [""] * (5 - len(cells))
    return {"word": cells[0].strip("`* "), "type": cells[1].upper(), "category": cells[2],
            "forms": [f.strip().lower() for f in cells[3].split(",") if f.strip()],
            "information": cells[4], "line": None, "own": True}


def find_table(lines):
    """Return (column names, index of the first row, index after the last row), or None.

    The table is the first one with the columns "Word" and "Type", as in ProjectWords.parse.
    """
    for i, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        names = [c.lower() for c in table_cells(line)]
        if "word" in names and "type" in names:
            first = i + 1
            if first < len(lines) and all(SEPARATOR_CELL_RE.match(c)
                                          for c in table_cells(lines[first]) if c):
                first += 1
            end = first
            while end < len(lines) and lines[end].strip().startswith("|"):
                end += 1
            return names, first, end
    return None


def add_rows(text, entries):
    """Return the text of a word list with a row for each entry, and the rows.

    A list in alphabetical order stays in that order. If the list has a different
    order, the rows go to the end of the table. A list without a table gets one.
    """
    lines = text.splitlines()
    table = find_table(lines)
    if table is None:
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ([""] if lines else []) + TABLE_HEADER
        table = [c.lower() for c in table_cells(TABLE_HEADER[0])], len(lines), len(lines)
    columns, first, end = table
    column = columns.index("word")
    keys = [(table_cells(line) + [""] * len(columns))[column].strip("`* ").casefold()
            for line in lines[first:end]]
    in_order = keys == sorted(keys)
    rows = []
    for e in entries:
        values = {"word": e["word"], "type": e["type"], "category": e["category"],
                  "forms": ", ".join(e["forms"]), "information": e["information"],
                  "note": e["information"]}
        cells = [values.get(name, "") for name in columns]
        rows.append("|" + "|".join(" %s " % c if c else " " for c in cells) + "|")
        key = e["word"].casefold()
        k = bisect.bisect_right(keys, key) if in_order else len(keys)
        keys.insert(k, key)
        lines.insert(first + k, rows[-1])
    return "\n".join(lines) + "\n", rows


def add_notes(entry, dictionary):
    """Return the NOTE lines for a new word that the dictionary also gives."""
    pos, name, _ = TECHNICAL[entry["type"]]
    word = entry["word"].lower()
    listed = dictionary.not_approved.get(word, [])
    same = [n for n in listed if n["pos"] == pos]
    if same:
        return ['NOTE: "%s": the dictionary gives this word as a %s that is not approved. %s'
                ' Use the word only with the meaning that it has in the word list.' % (
                    entry["word"], name, " ".join(
                        "As %s (%s), %s" % (word, n["pos"], replacement(n)) for n in same))]
    if listed:
        return ['NOTE: "%s": the dictionary gives this word only as %s. Use it only as a %s.' % (
            entry["word"], ", ".join("(%s)" % n["pos"] for n in listed), name)]
    return []


def add_words(rows, dictionary, words, path):
    """Add the rows to the word list of the user at path. Return the exit code.

    If one row is not correct, the list does not change.
    """
    entries, errors = [], []
    for row in rows:
        entry = parse_row(row)
        if entry is None:
            errors.append('ERROR: "%s" is not a row. Write each row as "%s".' % (row, ROW_FORMAT))
        else:
            entries.append(entry)
    errors += ["ERROR Rule %s: %s" % (f.rule, f.message)
               for f in ProjectWords(entries).validate(dictionary) if f.level == "ERROR"]
    if errors:
        print("\n".join(errors + ["The word list did not change."]))
        return 1
    new, notes, seen = [], [], set()
    for e in entries:
        key = (e["word"].casefold(), e["type"])
        if key in seen:
            continue
        seen.add(key)
        if words.has(e["word"], e["type"]):
            notes.append('NOTE: "%s" (%s) is in a word list. The word list did not change for'
                         ' this word.' % (e["word"], e["type"]))
            continue
        new.append(e)
        notes += add_notes(e, dictionary)
    if new:
        text, added = add_rows(read_file(path) if path.exists() else USER_LIST_START, new)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        except OSError as e:
            raise ReadError("The checker cannot write %s: %s." % (path, e.strerror)) from None
        print("Added %s to %s:" % (count_text(len(added), "row"), path))
        print("\n".join("  " + row for row in added))
    print("\n".join(notes), end="\n" if notes else "")
    return 0


class Block:
    """A heading, paragraph, list item, or table cell with its source lines."""

    def __init__(self, kind, lines):
        self.kind = kind
        self.lines = lines


def markdown_blocks(text):
    lines = text.splitlines()
    start = 0
    # Front matter starts with a key. A line of hyphens before other text is a rule.
    if (len(lines) > 1 and lines[0].strip() == "---"
            and FRONT_MATTER_KEY_RE.match(lines[1])):
        for j in range(1, len(lines)):
            if lines[j].strip() in ("---", "..."):
                start = j + 1
                break
    blocks, current, last_row = [], None, []
    fence = ""  # the characters that opened the code block, while the checker is in it
    comment = False
    in_list = False  # an indented line after a list item is text of the item, not code
    table = False    # the checker is in a table that has no pipe at the start of its lines
    for index in range(start, len(lines)):
        number, raw = index + 1, lines[index]
        s = raw.strip()
        if fence:
            # Only the same character, at least as many times, closes it (CommonMark).
            m = FENCE_RE.match(raw)
            if (m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence)
                    and not m.group(2).strip()):
                fence = ""
            continue
        if comment:
            comment = "-->" not in s
            continue
        m = FENCE_RE.match(raw)
        if m:
            fence, current = m.group(1), None
            continue
        if s.startswith("<!--"):
            comment, current = "-->" not in s, None
            continue
        if not s:
            current, table = None, False
            continue
        if current is None and not in_list and INDENT_RE.match(raw):
            continue  # an indented code block
        heading = HEADING_RE.match(s)
        if heading:
            blocks.append(Block("heading", [(number, heading.group(1))]))
            current, in_list, table = None, False, False
            continue
        if "|" in s and not s.startswith("|"):
            cells = [c.strip() for c in s.split("|")]
            if (any(cells) and all(SEPARATOR_CELL_RE.match(c) for c in cells if c)
                    and current is not None and current.kind == "paragraph"
                    and len(current.lines) == 1 and "|" in current.lines[0][1]):
                # The paragraph before this line is the header row of a table.
                first, header = current.lines[0]
                blocks.pop()
                blocks += [Block("header", [(first, c.strip())])
                           for c in header.split("|") if c.strip()]
                current, in_list, table = None, False, True
                continue
            if table:
                blocks += [Block("cell", [(number, c)]) for c in cells if c]
                continue
        table = False
        if s.startswith("|"):
            in_list = False
            cells = [c.strip() for c in s.strip("|").split("|")]
            if any(cells) and all(SEPARATOR_CELL_RE.match(c) for c in cells if c):
                for block in last_row:
                    block.kind = "header"
            else:
                last_row = [Block("cell", [(number, c)]) for c in cells if c]
                blocks += last_row
            current = None
            continue
        if s.startswith(">"):
            s = s.lstrip(">").strip()
            if not s:
                current = None
                continue
        item = ITEM_RE.match(s)
        if item:
            current = Block("item", [(number, item.group(1))])
            blocks.append(current)
            in_list = True
        elif current is None:
            in_list = in_list and bool(INDENT_RE.match(raw))
            current = Block("paragraph", [(number, s)])
            blocks.append(current)
        else:
            current.lines.append((number, s))
    return blocks


def keep_lines(replacement):
    """Return a replacement for re.sub that keeps the number of lines of the text."""
    def replace(m):
        new = m.expand(replacement)
        return new + "\n" * (m.group().count("\n") - new.count("\n"))
    return replace


def mask(text):
    """Hide the parts of the text of a block that the checker does not check.

    Code, a link, or quoted text can continue on the next line of the block. The
    result has the same number of lines as the text.
    """
    text = CODE_RE.sub(keep_lines(OPAQUE), text)
    text = COMMENT_RE.sub(keep_lines(""), text)
    text = IMAGE_RE.sub(keep_lines(""), text)
    text = LINK_RE.sub(keep_lines(r"\1"), text)
    text = URL_RE.sub(OPAQUE, text)
    text = TAG_RE.sub(keep_lines(" "), text)
    text = unescape(text)
    text = QUOTE_RE.sub(keep_lines(OPAQUE), text)
    text = SINGLE_QUOTE_RE.sub(OPAQUE, text)
    text = EMPHASIS_RE.sub("", text)
    return text.replace("\\", "")


def normalize(token):
    word = token.lower().replace("’", "'")
    if word.endswith("'s"):
        word = word[:-2]
    return word.rstrip("'")


# Rule 1.5, category 9: numbers are technical nouns.
NUMBER_WORDS = set(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen"
    " fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty"
    " sixty seventy eighty ninety hundred thousand million".split())
UNKNOWN = "not in the dictionary or the word lists."
UNKNOWN_HELP = ("For a word that is not in the dictionary or the word lists, use an approved"
                " word. If it is a technical noun or verb, add it to the word list of the user"
                " with its category.")


def is_ing_form(word, verbs):
    stem = word[:-3]
    return any(s in verbs for s in (stem, stem + "e", stem[:-1]))


def unknown_parts(word, dictionary, words):
    """Return the parts of a hyphenated word that the checker does not accept."""
    return [p for p in word.split("-") if len(p) > 1 and not words.knows(p)
            and p not in NUMBER_WORDS and not dictionary.is_approved(p)]


def judge(word, dictionary, words, verbs):
    """Return the findings for one word as (level, rule, message).

    verbs: the verbs of the dictionary and of the word lists.
    """
    if words.knows(word):
        return [("REVIEW", rule, message) for rule, message in words.reviews(word, dictionary)]
    if word in NUMBER_WORDS or (dictionary.is_approved(word) and "-" in word):
        return []
    if "-" in word:
        bad = ['"%s"' % p for p in unknown_parts(word, dictionary, words)]
        if not bad:
            return []
        return [("ERROR", "1.1", '"%s": %s %s %s' % (
            word, " and ".join(bad), "is" if len(bad) == 1 else "are", UNKNOWN))]
    if dictionary.is_approved(word):
        return [("REVIEW", rule, message) for rule, message in dictionary.reviews(word)]
    if word in dictionary.not_approved:
        return [("ERROR", "1.1", dictionary.not_approved_message(word))]
    if word.endswith("ing") and is_ing_form(word, verbs):
        return [("ERROR", "3.5", '"%s": do not use the -ing form of a verb. Use a different'
                 ' construction.' % word)]
    return [("ERROR", "1.1", '"%s" is %s' % (word, UNKNOWN))]


def lookup(word, dictionary, words):
    """Return one line that tells the status of a word or a phrase."""
    key = " ".join(normalize(word).split())
    return "%s: %s" % (key, describe(key, dictionary, words))


def describe(key, dictionary, words):
    """Tell the status of a word, as the checker examines it."""
    parts = []
    if words.knows(key):
        # A word can have more than one row, one for each meaning.
        rows = {(e["word"], e["type"], e["category"], (e.get("information") or "").rstrip(". ")): None
                for e in words.single[key]}
        parts += ["%s (%s, category %s) is in a word list.%s" % (
            word, kind, category, " Information: %s." % text if text else "")
            for word, kind, category, text in rows]
    if dictionary.is_approved(key):
        for e in {id(e): e for e in dictionary.approved[key]}.values():
            text = "%s (%s) is approved: %s." % (e["word"].upper(), e["pos"], e["meaning"])
            if e.get("forms"):
                text += " Forms: %s." % ", ".join(e["forms"])
            if e.get("restricted"):
                text += " " + other_meanings(e)
            if e.get("note"):
                text += " " + note_text(e)
            parts.append(text)
    if key in dictionary.not_approved:
        parts.append(dictionary.not_approved_message(key, page=True))
    if key in NUMBER_WORDS:
        parts.append('"%s" is a number: a technical noun of category 9 (rule 1.5).' % key)
    if parts:
        return " ".join(parts)
    if "-" in key:
        # The checker accepts a hyphenated word if it accepts each part.
        if unknown_parts(key, dictionary, words):
            first = '"%s" is %s' % (key, UNKNOWN)
        else:
            first = 'The checker accepts "%s", because it accepts each part.' % key
        return " ".join([first] + ["%s: %s" % (p, describe(p, dictionary, words))
                                   for p in key.split("-") if len(p) > 1])
    return '"%s" is %s' % (key, UNKNOWN)


def check_words(tokens, dictionary, words, verbs, hits, judged):
    """Check the words of a block. Each token is (word, line number).

    A phrase can continue on the next line of the block. judged keeps the findings
    of each word, because a text can use a word many times.
    """
    keys = [normalize(t) for t, _ in tokens]
    i = 0
    while i < len(tokens):
        n = phrase_length(words.phrases, keys, i) or phrase_length(dictionary.phrases, keys, i)
        if n:
            i += n
            continue
        (token, number), key = tokens[i], keys[i]
        i += 1
        # Rule 8.6: an alphanumeric identifier such as ASD-STE100 is one word.
        if CONTRACTION_RE.fullmatch(token) or len(key) < 2 or any(c.isdigit() for c in key):
            continue
        if key not in judged:
            judged[key] = judge(key, dictionary, words, verbs)
        for level, rule, message in judged[key]:
            hit = hits.setdefault((level, rule, key), [message, []])
            if number not in hit[1]:
                hit[1].append(number)


def without_parentheses(sentence):
    """Return the sentence with each text in parentheses as one word, and those texts."""
    outer, inner, buf, depth = "", [], "", 0
    for ch in sentence:
        if ch == "(":
            if depth:
                buf += ch
            else:
                buf = ""
            depth += 1
        elif ch == ")" and depth:
            depth -= 1
            if depth:
                buf += ch
            else:
                inner.append(buf)
                outer += " " + PAREN + " "
        elif depth:
            buf += ch
        else:
            outer += ch
    if depth:
        outer += "(" + buf
    return outer, inner


def count_words(text):
    tokens = TOKEN_RE.findall(text)
    count, unit = 0, False
    for i, t in enumerate(tokens):
        if unit:
            unit = False
            continue
        count += 1
        unit = t[0].isdigit() and i + 1 < len(tokens) and tokens[i + 1].lower() in UNITS
    return count


def is_instruction(sentence, verbs):
    first = TOKEN_RE.search(sentence)
    if not first or first.group() in (OPAQUE, PAREN) or first.group()[0].isdigit():
        return False
    words = [w.lower() for w in WORD_RE.findall(sentence)]
    if words[0] in verbs:
        return True
    if words[0] in CONDITIONS and "," in sentence:
        after = WORD_RE.findall(sentence.split(",", 1)[1])
        return bool(after) and after[0].lower() in verbs
    return False


def preview(sentence):
    """Return the start of a sentence, to show it in a finding."""
    return " ".join(sentence.replace(OPAQUE, "`…`").replace(PAREN, "(…)").split())[:70]


def check_length(sentence, line, verbs, findings):
    count = count_words(sentence)
    if is_instruction(sentence, verbs):
        limit, rule, name = INSTRUCTION_LIMIT, "5.1", "instruction"
    else:
        limit, rule, name = DESCRIPTION_LIMIT, "6.3", "description"
    if count > limit:
        findings.append(Finding("ERROR", rule, line, 'This %s has %d words. The limit is %d.'
                                ' "%s"' % (name, count, limit, preview(sentence))))


def second_instruction(sentence, verbs):
    """Return the words that start a second instruction in an instruction, or "".

    An example is "and remove" in "Open the valve and remove the cap." The verb must
    have a word after it: in "Examine the cap and seal.", "seal" is a noun. The words
    before the first comma of "If ..., do ..." are the condition, not an instruction.
    """
    if not is_instruction(sentence, verbs):
        return ""
    words = [w.lower() for w in WORD_RE.findall(sentence)]
    if words[0] not in verbs:
        words = [w.lower() for w in WORD_RE.findall(sentence.split(",", 1)[1])]
    for i in range(1, len(words) - 2):
        if (words[i] in ("and", "then") and words[i + 1] in verbs
                and words[i + 1] not in MODAL_VERBS):
            return "%s %s" % (words[i], words[i + 1])
    return ""


def check_text(text, dictionary, words):
    findings, hits, judged = [], {}, {}
    verbs = dictionary.verbs | words.verbs
    for block in markdown_blocks(text):
        joined, starts, tokens = "", [], []
        masked_lines = mask("\n".join(raw for _, raw in block.lines)).split("\n")
        for (number, _), masked in zip(block.lines, masked_lines):
            for _ in re.finditer(";", masked):
                findings.append(Finding("ERROR", "8.1", number, "Do not use a semicolon."
                                        " Write two sentences."))
            for m in CONTRACTION_RE.finditer(masked):
                findings.append(Finding("ERROR", "4.2", number,
                                        'Do not use contractions: "%s".' % m.group()))
            for m in LATIN_RE.finditer(masked):
                findings.append(Finding("ERROR", "GR-6", number, 'Do not use the Latin'
                                        ' abbreviation "%s". Write "for example" or'
                                        ' "that is", or omit it.' % m.group()))
            tokens += [(t, number) for t in WORD_RE.findall(masked)]
            starts.append((len(joined), number))
            joined += masked + " "
        check_words(tokens, dictionary, words, verbs, hits, judged)
        if block.kind in ("heading", "header"):
            continue
        count, position = 0, 0
        for sentence in (s.strip() for s in SENTENCE_END_RE.split(joined)):
            if not sentence:
                continue
            offset = joined.find(sentence, position)
            position = offset + len(sentence)
            line = max(n for start, n in starts if start <= max(offset, 0))
            outer, inner = without_parentheses(sentence)
            for part in [outer] + inner:
                check_length(part, line, verbs, findings)
            second = second_instruction(outer, verbs)
            if second:
                findings.append(Finding("REVIEW", "5.2", line, 'This sentence can have two'
                                        ' instructions ("%s"). Write one instruction in each'
                                        ' sentence. One sentence is correct only if the person'
                                        ' does the steps at the same time. "%s"'
                                        % (second, preview(outer))))
            count += 1
        if block.kind == "paragraph" and count > PARAGRAPH_LIMIT:
            findings.append(Finding("ERROR", "6.6", block.lines[0][0], "This paragraph has %d"
                                    " sentences. The limit is %d." % (count, PARAGRAPH_LIMIT)))
    for (level, rule, _), (message, numbers) in hits.items():
        if len(numbers) > 1:
            message += " (lines %s)" % ", ".join(map(str, numbers))
        findings.append(Finding(level, rule, numbers[0], message))
    return sorted(findings, key=lambda f: (f.line or 0, f.level, f.rule))


def count_text(count, name):
    """Return a count with its noun: "1 error" or "2 errors"."""
    return "%d %s%s" % (count, name, "" if count == 1 else "s")


def totals(errors, reviews):
    return "%s, %s to review" % (count_text(errors, "error"), count_text(reviews, "item"))


class ReadError(Exception):
    """The checker cannot read a file. The text tells why."""


def read_file(path):
    """Return the text of a file. Raise ReadError if the checker cannot read it."""
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        reason = e.strerror if isinstance(e, OSError) else "the file is not UTF-8 text"
        raise ReadError("The checker cannot read %s: %s." % (path, reason)) from None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check a text against ASD-STE100.")
    parser.add_argument("files", nargs="*", help="Markdown or text files")
    parser.add_argument("--data", default="", metavar="FOLDER",
                        help="data folder of the plugin (default: %s)" % default_data_folder())
    parser.add_argument("--status", action="store_true",
                        help="do only the dictionary check; the exit code is always 0")
    parser.add_argument("--dictionary", metavar="FILE",
                        help="dictionary file (default: FOLDER/%s)" % DICTIONARY_FILE)
    parser.add_argument("--general-words", metavar="FILE",
                        help="general word list (default: %s)" % GENERAL_WORDS)
    parser.add_argument("--words", metavar="FILE",
                        help="word list of the user (default: FOLDER/%s)" % WORDS_FILE)
    parser.add_argument("--lookup", nargs="+", metavar="WORD",
                        help="show the status, meaning, and alternatives of words")
    parser.add_argument("--errors", action="store_true",
                        help="show only the errors, not the items to review")
    parser.add_argument("--add", nargs="+", metavar="ROW",
                        help='add rows to the word list of the user: "%s"' % ROW_FORMAT)
    args = parser.parse_args(argv)
    data = Path(args.data) if args.data else default_data_folder()
    if args.status:
        print(status(data))
        return 0
    if not args.files and not args.lookup and not args.add:
        parser.error("give one or more files, --lookup WORD, or --add ROW")
    try:
        dictionary = load_dictionary(Path(args.dictionary) if args.dictionary
                                     else data / DICTIONARY_FILE)
    except DictionaryError as e:
        print(e)
        return 2
    user_list = Path(args.words) if args.words else data / WORDS_FILE
    try:
        lists = []
        for given, default, own in ((args.general_words, GENERAL_WORDS, False),
                                    (args.words, user_list, True)):
            path = Path(given) if given else default
            if given and not path.exists() and not (own and args.add):
                print("No word list at %s." % path)
                return 2
            if path.exists():
                lists.append((path, ProjectWords.parse(read_file(path), own), own))
        words = ProjectWords([e for _, part, _ in lists for e in part.entries])
        if args.add:
            return add_words(args.add, dictionary, words, user_list)
        if args.lookup:
            for word in args.lookup:
                print(lookup(word, dictionary, words))
            return 0
        texts = [(STDIN_NAME, sys.stdin.read()) if path == "-" else (path, read_file(path))
                 for path in args.files]
    except ReadError as e:
        print(e)
        return 2
    # The user cannot change the general word list, so only their own list gives findings.
    # A word list shows only if it has findings. Each text shows always.
    results = [(path, part.validate(dictionary), False) for path, part, own in lists if own]
    results += [(path, check_text(text, dictionary, words), True) for path, text in texts]
    errors = reviews = 0
    unknown = False
    for path, findings, always in results:
        file_errors = sum(f.level == "ERROR" for f in findings)
        if always or findings:
            print("%s: %s" % (path, totals(file_errors, len(findings) - file_errors)))
        for f in findings:
            if f.level == "ERROR" or not args.errors:
                print("  %s: %s Rule %s: %s" % (f.line, f.level, f.rule, f.message))
            unknown = unknown or UNKNOWN in f.message
        errors += file_errors
        reviews += len(findings) - file_errors
    if unknown:
        print(UNKNOWN_HELP)
    print("STE check: %s." % totals(errors, reviews))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
