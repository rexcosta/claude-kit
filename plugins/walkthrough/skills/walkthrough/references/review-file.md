# The Review File and the Text of the Marks

This file gives the format of the review folder, of `review.json`, and of the text that the `Send` button of the page gives. The scripts of the skill read and write these files. You write your steps and your entries into small files, and the `steps` and `reply` commands put them into `review.json`. Refer to "The Files That You Write".

## The Review Folder

The review folder is `docs/superpowers/reviews/<name>/` in the top folder of the worktree where `start` operates. It contains these files:

- `review.json`: the review file.
- `review.html`: the page of the last version that `build` made.
- `answers-v<N>.txt`: the text of the marks of version N, as the user gave it.
- The files that you write for `steps` and `reply`, for example `steps-c1.json` and `replies-v2.json`.

`<name>` is `<YYYY-MM-DD>-<branch>`. Each `/` of the branch name becomes `-`. If `start` gets `--name NAME`, the name is `NAME`. The name must not start with `.`, and it must not have spaces, `/`, `\`, or `..`. If git does not ignore the folder, `start` adds the line `/docs/superpowers/reviews/` to the file that `git rev-parse --git-path info/exclude` gives.

## An Example of `review.json`

The example shows a review at version 3:

1. In version 1, the user gave a `Disapprove` mark to `c1.s1`.
2. In version 2, the user selected alternative 2 of `c1.s1`.
3. Then `apply`, a commit, and `update` added the section `c2`. At this time, this section has no steps.

```json
{
  "format": 3,
  "name": "2026-12-10-feature",
  "kind": "branch",
  "version": 3,
  "branch": {"name": "feature", "base": "<sha of the base>", "head": "<sha of c2>", "pr": null},
  "sections": [
    {"id": "c1", "commit": "<sha of c1>", "next": 3, "steps": [
      {"id": "c1.s1", "file": "app.py", "parts": ["p1"], "text": "Make f1 return 100."},
      {"id": "c1.s2", "file": "app.py", "parts": ["p2"], "text": "Add extra(), which returns 0."}
    ]},
    {"id": "c2", "commit": "<sha of c2>", "next": 1, "steps": [], "from": {"item": "c1.s1", "option": 2}}
  ],
  "items": {
    "c1.s1": {
      "thread": [
        {"version": 1, "answer": "no", "note": "Why 100?", "hash": "<16 hex>"},
        {"version": 2, "reply": "The tests need a large value.", "options": [
          {"text": "Return 1000.", "steps": [
            {"file": "app.py", "text": "Make f1 return 1000.", "edits": [{"old": "    return 100\n", "new": "    return 1000\n"}]}]},
          {"text": "Add a constant.", "steps": [
            {"file": "app.py", "text": "Add ONE.", "edits": [{"old": "def f1():\n", "new": "ONE = 100\n\n\ndef f1():\n"}]},
            {"file": "app.py", "text": "Use ONE.", "edits": [{"old": "    return 100\n", "new": "    return ONE\n"}]}]}
        ]},
        {"version": 2, "answer": "pick", "option": 2, "hash": "<16 hex>", "item_hash": "<16 hex>", "picked": {"text": "Add a constant.", "steps": ["…"]}}
      ],
      "applied": {"version": 3, "option": 2, "head": "<sha of c1>", "picked": {"text": "Add a constant.", "steps": ["…"]}, "commit": "<sha of c2>"}
    }
  },
  "pages": {
    "1": {"hashes": {"branch": "<16 hex>", "c1.s1": "<16 hex>", "c1.s2": "<16 hex>", "c1": "<16 hex>"}, "build": "<build of v1>", "check": true},
    "2": {"hashes": {"branch": "<16 hex>", "c1.s1": "<16 hex>", "c1.s2": "<16 hex>", "c1": "<16 hex>"}, "build": "<build of v2>", "check": true}
  },
  "rounds": [
    {"version": 1, "text": "walkthrough-answers 2026-12-10-feature branch v1 <build of v1> <check>\nno c1.s1 Why 100?\n"},
    {"version": 2, "text": "walkthrough-answers 2026-12-10-feature branch v2 <build of v2> <check>\npick c1.s1 2\n"}
  ]
}
```

## The Fields of `review.json`

| Field | Information |
|---|---|
| `format` | The number of the format. `start` writes `3`. Refer to "The Formats". |
| `name` | The name of the review. It is also the name of the review folder. |
| `kind` | The type of the review. This version of the plugin makes only `branch` reviews. |
| `version` | The version of the review. The page of this version has the same number. `answers` adds 1 to it. |
| `branch` | The branch of the review. Refer to "The Branch". |
| `sections` | One section for each commit. Refer to "Sections and Steps". |
| `items` | The thread of each item, and `applied` for a selected alternative that the scripts made. Refer to "Items". |
| `pages` | For each version that has a page: the hash of each item of the page, the build token, and `check`. Refer to "Hashes". |
| `rounds` | The text of the marks of each version that `answers` recorded: `{"version": 1, "text": "…"}`. |

Each command reads `review.json` before it does its work. The command stops with `… is not a review file of this skill: …` in these conditions:

- `branch.base`, `branch.head`, or the `commit` of a section is not a full commit hash.
- `branch.name` is empty, or it starts with `-`.
- `branch.pr` is not a number and not `null`.
- A section has no `id` of the form `c<k>`.
- `format` is not `1`, `2`, or `3`.

The scripts give these values to `git` and to `gh`. These programs read a value that starts with `-` as an instruction, not as a hash or a name. Thus, the scripts do not give them a value that is not correct.

## The Formats

The format tells which files and which parts the scripts give for a commit:

- `3`: the rules of format `2`, and two more rules:
  - The `.gitattributes` files of the commit where the review starts tell which text files get the summary `generated file`. Refer to "The Summary `generated file`".
  - The summary of a link or of a `submodule` that has only a new path has `no other changes` at its end. Examples are `symbolic link, no other changes` and `submodule 1a2b3c4, no other changes`. In the other formats, these summaries are `symbolic link` and `submodule 1a2b3c4 → 1a2b3c4`.
- `2`: a file that a commit gives a new path is one file at its new path, with the status `R`. Its parts are the changes from the text at the previous path. The previous path is not a file of the section. Only the name of a file tells that it gets the summary `generated file`. The versions 0.1.8 to 0.1.11 of the plugin wrote this format.
- `1`: a file that a commit gives a new path is two files. The previous path has all its lines as removed lines, and the new path has all its lines as added lines. Version 0.1.7 of the plugin and the lower versions wrote this format.

The steps of a review refer to the files and the parts of its format. Thus, the scripts read each review with the rules of its format, and a review with format `1` or `2` continues with no change. The scripts do not read a review with a different number, because a subsequent version of the plugin can have different rules.

The scripts find a file with a new path with `git diff-tree --find-renames=50% -l1000`. These two values are the defaults of git.

## The Summary `generated file`

A program makes some files of a project, for example a lock file. Such a file gets a summary, for example `generated file, +3 −1 lines`. Thus, it is a summary file: the page shows its path and the number of its changed lines, and it does not show its text.

In a review with format `3`, the scripts read `linguist-generated` for each text file of a commit. The command is `git check-attr --source=START`, and `START` is the commit where the review starts:

- `linguist-generated` or `linguist-generated=true` in a `.gitattributes` file of `START` gives the summary to a file.
- `-linguist-generated` or `linguist-generated=false` tells that a file does not get the summary.
- The file `info/attributes` of the repository and the file of `core.attributesFile` also give values, as for each command of git.
- The `.gitattributes` files of the worktree give no value. The `.gitattributes` files of the commits of the review also give no value. Thus, a branch cannot make the page show no text for one of its files.
- `--source` is from git 2.40. With a lower version of git, no file has a value.

For a file with no value, the name of the file tells if it gets the summary. This is also the rule for all the files of a review with format `1` or `2`. The files with these names get the summary: `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `Cargo.lock`, `poetry.lock`, `Gemfile.lock`, `go.sum`, `composer.lock`, `Podfile.lock`, and `Package.resolved`.

## The Branch

| Field | Information |
|---|---|
| `name` | The name of the branch. `reword` changes it when the user selects a new name. |
| `base` | The full hash of the commit where the review starts. The review shows the commits after this commit. |
| `head` | The full hash of the last commit of the branch that the review shows. `update` and `reword` change it. |
| `pr` | The number of the PR, or `null`. |

## Sections and Steps

A section is one commit of `base..head` that is not a merge commit. The sections are in the sequence of `git log --reverse --topo-order`, from the first commit to the last commit. `update` adds no section for a commit of the default branch, for example a commit that a merge adds to the branch. For a PR, it adds no section for a commit of the branch that gets the changes of the PR.

| Field | Information |
|---|---|
| `id` | `c<k>`, from `c1`. It is also the ID of the commit item of the section. |
| `commit` | The full hash of the commit. `reword` changes it. |
| `next` | The number of the next step of the section. `build` adds 1 to it for each new step. Thus, an ID is not used again. |
| `steps` | The steps of the section, in the sequence of the page. |
| `from` | Only on a section that `update` added for a selected alternative: `{"item": "c1.s1", "option": 2}`. |

A step has these fields:

| Field | Information |
|---|---|
| `id` | `c<k>.s<n>`. `build` gives an `id` to each new step. `steps` keeps the `id` of a step that has the same `file` and the same `parts`. |
| `file` | The path of the file in the repository. The commit of the section must change this file. For a file with a new path, `file` is the new path. |
| `parts` | The pieces of the step. `"p<i>"` is all of part i. `"p<i>:<a>-<b>"` is the added lines a to b of part i. |
| `text` | 1 to 3 short sentences about the change. |

These rules apply to `parts`:

- The parts of a file have numbers from 1, in the sequence that the `parts` command gives. The added lines of a part also have numbers from 1.
- The pieces of one part, together, include each added line of the part one time, in the sequence of the steps.
- The piece that starts at line 1 also removes the removed lines of the part.
- A part with no added lines, and the part of a summary file, are always one piece: `"p<i>"`.
- A step can have pieces of more than one part of its file.

## Items

The page shows these items, in this sequence:

1. `branch`: the branch item, with the name of the branch and the commit where the review starts.
2. For each section, its steps (`c<k>.s<n>`), and then its commit item (`c<k>`) with the message of the commit.

`items` has an entry for each item that has a thread: `{"thread": […], "applied": {…}}`. `applied` is optional.

### The Thread

The thread of an item is a list of entries. The scripts add the marks to the thread:

| Mark | Entry |
|---|---|
| `ok` | `{"version": 1, "answer": "ok", "hash": "<the hash of the item>"}` |
| `no` | `{"version": 1, "answer": "no", "note": "Why 100?", "hash": "<the hash of the item>"}` |
| `pick` | `{"version": 2, "answer": "pick", "option": 2, "hash": "<the hash of the alternative>", "item_hash": "<the hash of the item>", "picked": {<a copy of the alternative>}}` |
| `auto` | `{"version": 3, "answer": "auto", "item": "c1.s1", "option": 2, "hash": "<the hash of the step>"}` |

`answers` writes the `ok`, `no`, and `pick` marks. `build` writes an `auto` mark on each step of a section with `from`, if the step has no mark.

`reply` writes one entry for each item in each version: `{"version": 2, "reply": "…", "options": […]}`.

- `version` is the `version` of the review after `answers`.
- `reply` and `options` are optional, but an entry has one of them.
- The entry goes at the end of the thread. A second entry of the same version replaces the first.
- The page shows only the alternatives of the last entry with the `version` of the review.
- `check` examines only your entries with the `version` of the review. An entry with a higher version is an error.
- `check` gives a warning for a `no` mark of the previous version, if the item has no entry with the `version` of the review.

### The State of an Item

The label of an item comes from the last mark in its thread:

| The last mark | State | Label |
|---|---|---|
| No mark | `open` | `Open` |
| `ok` with the hash of the item | `approved` | `Approved` |
| `auto` with the hash of the item | `approved` | `Approved: you picked this code` |
| `ok` or `auto` with a different hash | `changed` | `Changed since you approved: look again` |
| `pick` of a step with a different `item_hash` | `changed` | `Changed since you approved: look again` |
| `pick` | `approved` | `Approved: option N`, and ` (in cK)` for a step when `cK` is the commit of the alternative |
| `no` | `disapproved` | `Disapproved` |

### Alternatives

An alternative of a step item has `text` and `steps`:

```json
{"text": "Add a constant.", "steps": [
  {"file": "app.py", "text": "Add ONE.", "edits": [{"old": "def f1():\n", "new": "ONE = 100\n\n\ndef f1():\n"}]},
  {"file": "app.py", "text": "Use ONE.", "edits": [{"old": "    return 100\n", "new": "    return ONE\n"}]}]}
```

- `text` tells the difference from the code of the branch.
- Each step has `file`, `text`, and one of `edits` or `new`.
- `file` is a path in the repository, with no `/` at the start, no `..`, and no `.git`.
- `edits` is a list of changes: `{"old": "…", "new": "…"}`. The script does the changes in the sequence of the list, and replaces each `old` text with its `new` text. Each `old` text must not be empty, and it must occur one time only in the text that the previous changes give.
- The files start as they are at `branch.head`. A subsequent step on the same file starts from the result of the previous steps of the alternative.
- `new` is all the text of a file that is not at `branch.head`.

An alternative of a commit item is `{"text": "<the full new message>"}`. An alternative of the branch item is `{"text": "<the new name of the branch>"}`. The name must be a correct branch name for `git check-ref-format --branch`.

### `applied`

The scripts write `applied` when they make a selected alternative:

- `apply` on a step item writes `{"version": 3, "option": 2, "head": "<sha>", "picked": {…}}`. `update` adds `"commit": "<sha>"` when it finds a new commit that makes only the change of the alternative.
- `reword` on a commit item writes `{"version": 3, "commit": "<the new sha>"}`.
- `reword` on the branch item writes `{"version": 3, "name": "<the new name>"}`.

## The Files That You Write

You do not write into `review.json`. You write two types of JSON files into the review folder:

- A file for `steps` gives the steps of one or more sections: `{"c1": [{"file": "app.py", "parts": ["p1"], "text": "Make f1 return 100."}]}`.
  - Each step has `file`, `parts`, and `text`, as in "Sections and Steps".
  - `steps` replaces all the steps of each section in the file. If it finds an error, it saves no steps.
  - A step with the same `file` and the same `parts` as a step of the section keeps the `id` of that step.
- A file for `reply` gives your entry for one or more items: `{"c1.s1": {"reply": "…", "options": […]}}`.
  - Each entry has `reply`, `options`, or the two, as in "The Thread" and "Alternatives".
  - `reply` gives the `version` of the review to each entry. If it finds an error, it saves no entries.
  - `try` reads the same file, and does a command on the files of each alternative of a step. It does not change the review or the branch.

The scripts write all the fields of `review.json`: `version`, `branch`, the sections with `commit`, `next`, `steps`, and `from`, the threads, `applied`, `pages`, and `rounds`. Do not change `review.json`.

## Hashes

`content_hash(x)` is the first 16 characters of `hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()`. The scripts calculate these hashes:

| Item | The value of the hash |
|---|---|
| A step | `{"file": <the path>, "pieces": [[at, <removed lines>, <added lines>], …], "summary": <the summary or null>}`. For a file with a new path, the value also has `"old_path": <the previous path>`. |
| A commit item | `{"message": <the full message of the commit>}` |
| The branch item | `{"name": <the name of the branch>, "base": <base>}` |
| An alternative | The alternative as you wrote it. |

For each piece of a step, `at` is the position of its part in the file before the commit, from 0. The removed lines are only in the piece that starts at line 1. The added lines are the added lines of the piece.

The text of a step is not in its hash. Thus, a change of the text does not remove an approval. A change of the pieces of a step, of a commit message, or of a branch name changes the hash.

`pages["<N>"]` has `hashes`, with the hash of each item of the page of version N. It also has `build`, the build token of the page, and `check`. `check` is `true` when the page gives a check value of its marks (refer to "The Text of the Marks"). The build token is the first 8 characters of `content_hash({"hashes": <the hashes of the items>, "options": {<the ID of an item>: [<the hashes of its alternatives>]}})`. Thus, a new build of a version with different hashes or different alternatives gets a different token.

## The Text of the Marks

```text
walkthrough-answers <name> <kind> v<N> <build> <check>
ok <id> <id> …
no <id> <note>
pick <id> <n>
```

- The first line gives the name of the review, `branch`, the version of the page, and the build token of the page. Its last word is the check value of the other lines.
- The check value has 8 characters. The function `check_value()` of `scripts/review_answers.py` calculates it from the other lines, and the page calculates the same value.
- For the check value, each group of spaces and control characters in a line is one space. A space at the start or at the end of a line does not count. Thus, the check value stays the same when a program changes one such group into a different group. The check value changes when a program removes the space between two words, or adds a space in a word.
- A page of version 0.1.12 or of a lower version of the plugin gives no check value.
- If items have an `Approve` mark, the page writes one `ok` line with these items. Then it writes one `no` line for each `Disapprove` mark, and one `pick` line for each selected alternative.
- Each group of lines is in the sequence of the page. The last line also ends with `\n`.
- The text has only the marks of this version. It does not include the open items.
- A note stays on one line. The page removes the spaces at the start and at the end of the note. Then it changes `\r\n` and `\r` to `\n`. Then it changes `\` to `\\`, and `\n` to the two characters `\n`.

`answers` reads the text with these rules:

- Only `\n` stops a line. `answers` ignores empty lines, and the spaces, `\t`, and `\r` characters at the start and at the end of each line.
- In a note, `\\` is `\`, and `\n` is a new line.
- `answers` does not accept the text in these conditions:
  - A line does not have the format of this section. The error gives the number of the line.
  - The name is not the name of the review.
  - The version is not the version of the review.
  - The review has no page for this version.
  - The build token is missing, or it is not the token of the last build of this version.
  - `pages` has `check` for this version, and the check value is missing, or it is not the check value of the lines of the text.
  - An ID is not an item of the page, or an ID is in the text more than one time.
  - A `pick` line gives an alternative that the item does not have in this version.
- When `answers` accepts the text, it adds the marks to the threads and the text to `rounds`. Then it adds 1 to `version`.
