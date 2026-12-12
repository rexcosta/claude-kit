---
name: walkthrough
description: Use when the user tells you to review a branch, a PR, or the commits of a branch "step by step", to "walk through" the changes of a branch, or to show a branch as steps with approve and disapprove buttons. Use it also when the user pastes text that starts with "walkthrough-answers " (the answers from a walkthrough page).
---

# Walkthrough

A walkthrough shows the commits of a branch or a PR as steps on one HTML page. The user reads each step adjacent to its code, and selects `Approve` or `Disapprove` on each item. Then the user gives you the marks as a short text in the session. For each `Disapprove` mark, you write a `reply`, alternatives, or a `reply` with alternatives. Then you build the next version of the page.

The scripts read git, make the page, and record the marks. You divide each commit into steps, and you write the texts. A step refers to the changed lines of its commit, and the scripts get the code from git. Thus, the steps of a section contain no code.

## The Page

- **The header** gives the name of the review, `Branch review`, the version (`Version 2`), and the number of items in each state. It also has the `Send` button.
- **The items**, in this sequence:
  - The branch item: the name of the branch, the commit where the review starts, and the PR number.
  - One section for each commit that is not a merge commit, from the first commit to the last commit. A section has the steps of the commit, and then the commit item with the full message.
- **A step** shows its text and its file. The code panel shows the full file after the step, and highlights the lines that the step adds. A mark between two lines shows where the step removes lines. When the user selects the mark, the panel shows the removed lines.
- **The commit item** shows the full message of the commit. The code panel shows the files of the commit, with the number of added lines and removed lines. For the branch item, the code panel shows the commits.
- **The buttons.** Each item has an `Approve` button and a `Disapprove` button. `Disapprove` shows a text box for a note. A `Disapprove` mark counts only when its note has text. The `j` and `k` keys go to the next item and to the previous item. The `a` key selects `Approve`, and the `d` key selects `Disapprove`.
- **The marks** are only for the version of the page that shows them. The browser keeps the marks until the user selects `Send`, also when the user refreshes the page. If the browser cannot keep them, the page shows a warning.
- **`Send`** shows the text of the marks, and makes a copy of it. The user puts this text into the session. The first line of the text is `walkthrough-answers <name> branch v<N> <build>`. `<build>` identifies the build of the page.
- **The label** of each item shows its state from the review file: `Open`, `Approved`, `Approved: option N`, `Approved: option N (in cK)`, `Approved: you picked this code`, `Disapproved`, or `Changed since you approved: look again`. An approval stays in the subsequent versions while the code of the item does not change. Thus, in each version, the user gives marks only to the items that are not approved.
- **Below an item**, the thread shows the notes of the user, your `reply` texts, and the selected alternatives, with their versions. Then the page shows your alternatives for this version, each with a `Pick option N` button. A selected alternative replaces `Approve` and `Disapprove`, and it counts as an approval.
- **The steps of an alternative.** When the user selects a step of an alternative, the code panel shows that step. It shows the file at the last commit of the branch, with the change of the step.
- **The versions.** When `answers` records the marks of a version, the review goes to the next version. Each version has a new page, which starts with no marks.

## The Files of This Skill

- `scripts/walkthrough.py`: the commands of the review:
  - `start`: makes the review folder and `review.json` for a branch or a PR, and gives the path of the folder.
  - `parts`: shows the changed lines of each commit as parts with numbers.
  - `check`: finds the errors in your steps and in your alternatives.
  - `build`: gives an ID to each new step, does the check, and writes `review.html`.
  - `answers`: records the marks of a text in `review.json`, and starts the next version.
  - `apply`: writes the alternative that the user selected for a step into the files of the branch.
  - `update`: adds a section for each new commit of the branch.
  - `reword`: puts the commit messages and the branch name that the user selected on the branch.
- `scripts/check_page.py`: an optional check of the page in a browser. It uses `Playwright` with `Chromium`. It makes sure that each step shows the correct file.
- `assets/walkthrough-template.html`: the page. `build` writes the data of the review into a copy of it. Do not change the template.
- `references/review-file.md`: the fields of `review.json`, and the format of the text of the marks. Read it before you write steps or alternatives.

In the commands of this skill, `<skill>` is the folder of this skill (the `Base directory` that shows when the skill loads). `FOLDER` is the review folder that `start` gives.

`start` makes the review folder `docs/superpowers/reviews/<date>-<branch>` in the top folder of the worktree where it operates. If git does not ignore this folder, `start` adds it to the `info/exclude` file of the repository. Thus, no file of the project changes.

## The Procedure

1. **Start the review.** Do this command in a folder of the repository:

   ```bash
   python3 -I <skill>/scripts/walkthrough.py start BRANCH
   ```

   - For a PR, use `start --pr NUMBER`. The script uses `gh` to get the branch and the commits of the PR.
   - For a branch, the review starts at the commit that `git merge-base` gives for the branch and the default branch.
   - For a PR, the review starts at the commit that `git merge-base` gives for the head of the PR and its `baseRefOid`. `gh` gives the `baseRefOid`: a commit of the branch that gets the changes of the PR.
   - If the user gives a different start, add `--base REVISION`.
   - If a review folder with the same name is there, the script stops. To make a second review of the same branch on the same day, add `--name NAME`. The name must not start with `.`, and it must not have spaces, `/`, `\`, or `..`.
   - The output is the path of the review folder. Merge commits do not get a section.
   - For a PR, get its state with `gh pr view NUMBER --json state`. If the state is `MERGED` or `CLOSED`, the alternatives cannot change the branch. They are only information for the user. Tell this to the user. Do not do `apply` or `reword` in this review.
2. **Get the parts:** `python3 -I <skill>/scripts/walkthrough.py parts FOLDER`
   - The output gives each section that has no steps, with its commit and its subject. Each file has its status (`A`, `M`, `D`, or `T`) and its number of parts. If all the sections have steps, the output is `All the sections have steps.`
   - Each part (`p1 at line 2: -1 +1 (line 2 after)`) is a group of changed lines. The removed lines start with `-`. The added lines have a number from 1, and then `+`.
   - `at line 2` is the line in the file before the commit (`git show COMMIT^:PATH`). `(line 2 after)` or `(lines 5-9 after)` gives the numbers of the added lines in the file after the commit (`git show COMMIT:PATH`). These numbers are not the lines in the file at the last commit of the branch.
   - To find the function or the section of a part, examine these lines in `git show COMMIT:PATH`.
   - A file that is not text has one part with no lines, and a summary (for example `binary, 16 bytes → 20 bytes`). These files are also summary files: lock files, new or removed empty files, links, `submodule` changes, and changes of only the mode.
   - For a large branch, get the parts of one section at a time: `parts FOLDER c3`.
3. **Write the steps** of each section into `sections[].steps` of `review.json`. Obey "Rules for Steps" and `references/review-file.md`. An example of a step:

   ```json
   {"file": "app.py", "parts": ["p1", "p2:1-12"], "text": "Make f1 return 100."}
   ```

4. **Do the check:** `python3 -I <skill>/scripts/walkthrough.py check FOLDER`
   - Correct each `error` line, for example `error: c2: added lines 31-60 of p1 of test_app.py are in no step`.
   - Examine each `warning` line:
     - A step that changes more than 40 lines: if you can divide the step at a function or at a group of tests, divide it. For a new function of more than 40 lines, refer to "Rules for Steps". If you cannot divide the step, keep it.
     - A section with more than 20 steps: first, put the small steps of one file that make the same type of change into one step. If the section has more than 20 steps after this, and each step obeys the rules, keep the steps. Then tell the user that the commit is large.
   - Do the check again until the last line shows `0 errors`.
5. **Build the page:** `python3 -I <skill>/scripts/walkthrough.py build FOLDER`
   - The script gives an ID to each step that has no ID. Then it does the check, and stops if the check finds errors.
   - The output gives the `warning` lines of the check, and then `Wrote FOLDER/review.html (54.8 KB)`.
   - If `Playwright` is installed, do the check of the page in a browser: `python3 <skill>/scripts/check_page.py FOLDER/review.html`. The output must show `No script errors. No network requests.`
   - If `check_page.py` shows a difference (exit code 1), stop. Do not give the page to the user. Tell the user about the difference.
   - If `check_page.py` stops because `Playwright` is not installed, continue without this check. Do not install `Playwright` if the user did not tell you to install it.
6. **Open the page:** `open FOLDER/review.html` on macOS, or `xdg-open FOLDER/review.html` on Linux. Tell the user the path of the page, and these steps:
   1. Select `Approve` or `Disapprove` on each item. For each `Disapprove`, write a note.
   2. Select `Send`.
   3. Put the text into the session.
7. **Record the marks.** When the user gives you a text that starts with `walkthrough-answers `, do these steps:
   1. Get the name and the version from the first line: `walkthrough-answers <name> branch v<N> <build>`. The review folder is `docs/superpowers/reviews/<name>` in the worktree where you did `start`. If the session is in a different worktree, find the folder by its name in the worktrees that `git worktree list` gives.
   2. If `N` is less than the `version` in `review.json`, the text is from a page of a previous version. Tell the user to refresh the page and to send the marks again. Stop.
   3. Write the text into `FOLDER/answers-v<N>.txt` with the Write tool. Do not change the text.
   4. Do `python3 -I <skill>/scripts/walkthrough.py answers FOLDER FOLDER/answers-v<N>.txt`.

   The first line of the output gives the number of marks of each type and the new version (`The page is now version 2.`). Then it gives one `no <id>: <note>` line for each `Disapprove` mark, and one `pick <id>: option <n>` line for each selected alternative. The last line gives the number of open items. A note can have more than one line.

   `answers` can stop because the text is from a different build or version of the page. Then tell the user to refresh the page and to send the marks again. Record the marks only with `answers`.
8. **Write a `reply`, alternatives, or a `reply` with alternatives for each `no` line.** If the output of `answers` has `pick` lines for steps, do step 9 first. Thus, your alternatives start from the new last commit of the branch.

   Obey "Rules for Alternatives". Add an entry at the end of the `thread` of the item in `review.json`. Use the version that `answers` gave:

   ```json
   {"version": 2, "reply": "The tests need a large value.", "options": [
     {"text": "Return 1000.", "steps": [
       {"file": "app.py", "text": "Make f1 return 1000.", "edits": [{"old": "    return 100\n", "new": "    return 1000\n"}]}]},
     {"text": "Add a constant.", "steps": [
       {"file": "app.py", "text": "Add ONE.", "edits": [{"old": "def f1():\n", "new": "ONE = 100\n\n\ndef f1():\n"}]},
       {"file": "app.py", "text": "Use ONE.", "edits": [{"old": "    return 100\n", "new": "    return ONE\n"}]}]}]}
   ```

   Write one entry for each item in each version. Then do the check, and correct the errors.
9. **Make each alternative that the user selected for a step.** If the PR of the review is merged or closed (step 1), do not do this step. Tell the user that the review records the selected alternatives, but does not change the code. In the other conditions, do these steps for one `pick` line at a time:
   1. Do `python3 -I <skill>/scripts/walkthrough.py apply FOLDER ID`. The script writes the files of the alternative into the worktree of the branch: `Wrote option 2 of c1.s1 into: app.py. Commit these files, then run update.`
   2. Commit these files in that worktree (`git worktree list` gives its folder). Use `git add` with each path of the output, because an alternative can add a new file. Write a commit message that tells the change. The user examines your message as an item of the next version.
   3. Do `python3 -I <skill>/scripts/walkthrough.py update FOLDER`. The output tells the new section, for example `Added c5: Use a constant for f1` and `c5 is option 2 of c1.s1.`
   4. Divide the new section into steps: do `parts`, write the steps, and do the check.

   If the commit has only the change of the alternative, `build` gives an approval to the steps of the new section automatically. Their label is `Approved: you picked this code`. Thus, do not add other changes to this commit. `reword` makes the `pick` lines of commit items and of the branch item at the end (step 12).

   `apply` uses the copy of the alternative that `answers` recorded with the `pick`. Thus, a change of the alternative in the thread does not change the result of `apply`. To change the code of a selected alternative, write new alternatives, and get a new `pick`.
10. **When the user tells you that the branch has new commits**, do `python3 -I <skill>/scripts/walkthrough.py update FOLDER`. Then divide each new section into steps, and do the check. Step 9 does `update` for your commits. `update` adds no section for a commit of the default branch, for example when a merge adds commits of `main` to the branch. For a PR, `update` adds no section for a commit of the branch that gets the changes of the PR.
11. **Make the next version.**
    1. If the user told you about new commits, do step 10. If `update` stops with an error, tell the user the error, and continue at item 3.
    2. If the conditions of step 12 are correct, go to step 12.
    3. Build the page again as in step 5, and open it again.
    4. Tell the user that the page has a new version.
    5. For a merged or closed PR (step 1), do not do this item. In the other conditions, find each step item that does not agree with the condition about `applied` in step 12. Tell the user the ID of each of these items:
       - If the item has no `applied` with a higher `version` than its `pick`, `apply` did not write its alternative. Tell the user to select an alternative of the item again.
       - If the item has `applied` with no `commit`, the commit is not the same as the alternative, for example because a hook changed the code. Tell the user to examine the new section, and then to select `Approve` on the item.
    6. Continue at step 7 when the user gives you the next text.
12. **Complete the review.** All the items are approved when these conditions are correct:
    - The output of the last `answers` shows `0 disapproved` and `Open: 0 items.`
    - No item in `review.json` has `no` as the last `answer` of its `thread`.
    - Each step item with `pick` as the last `answer` has `applied` with a `commit`. The `version` of this `applied` is higher than the `version` of the `pick`. An `Approve` mark on the item makes `ok` its last `answer`. Then this condition is not applicable to the item. For a merged or closed PR (step 1), this condition is not applicable.
    - `update` added no section after the last `answers`.

    If the PR is merged or closed (step 1), tell the user that all the items are approved. Also tell the user that the selected alternatives did not change the branch. Then stop.

    If the user selected no commit message and no branch name, tell the user that all the items are approved. If the user selected them, do these steps:
    1. Tell the user that `reword` makes new commits with the same code and new hashes.
    2. If the branch is on a server (for example GitHub), tell the user that the server then has different commits.
    3. If the branch gets a new name, tell the user that the server and the PR keep the previous name. If the user sends the branch with the new name, the server gets a second branch.
    4. Get the approval of the user.
    5. Do `python3 -I <skill>/scripts/walkthrough.py reword FOLDER`. The output gives one line for each changed commit (`c1: 2450611 → 6f8b7ee`), then the new name of the branch, then `Not pushed.`
    6. Tell the user the new commits and the new name of the branch.

    Do not use `git push`. The user sends the branch to the server.

## Rules for Steps

These rules are for the steps of a section. Make steps that the reader can examine quickly. A usual commit has approximately 10 steps.

- One step is one function or one group of tests. In other files, one step is a group of CSS rules, one HTML element, or one section of a document.
- A group of tests is the tests of one subject, for example the tests in one `class`, or the tests of one function. Small functions that help the tests of one subject can be one step.
- The code at the top level of a module is one step, for example the text at the start, the imports, and the constant values.
- If a long function has changes that are not related, each of these changes can be one step.
- If a new function has more than approximately 40 lines, you can divide it into steps. Divide it at an empty line or at a comment, where a different group of lines starts. Use pieces of its part, for example `"p3:1-18"` and `"p3:19-40"`. In the text of the first of these steps, give the name of the function.
- If parts of one file make the same type of small change, put them into one step. Examples are the same word in many lists, the same change of a name, and the same small correction. Use this rule before the rules for these steps:
  - One function, or one group of tests.
  - The code at the top level of a module.
  - A group of CSS rules, one HTML element, or one section of a document.
- A step changes a maximum of approximately 40 lines.
- Each step is on one file.
- Put the empty lines between two functions into the step of the first function.
- Keep the sequence of the parts. If a different sequence is easier to read, use it. For example, put a function before its tests when they are in different parts or files. In one part, the pieces must stay in their sequence. A step of one file can be between two steps of a different file.
- Divide a large new file into steps: one step for each function or for each group of tests.
- A file that is not text, or that a program makes (for example a lock file), is one step.
- The text of a step is 1 to 3 short sentences. It tells the change that the step makes. If the code does not show the cause of the change, the text also tells the cause.
- Do not put code into the steps of a section. A step refers to parts, and the scripts get the code from git.
- Keep the ID of each step that stays. Do not write a new ID, because `build` gives it.
- In `parts`, `"p2"` is all of part 2, and `"p2:1-12"` is the added lines 1 to 12 of part 2. The pieces of one part must include each added line of the part one time, in the sequence of the steps.
- The piece that starts at line 1 of a part also removes the removed lines of the part. A part with no added lines, and the part of a summary file, are always one piece: `"p<i>"`, for example `"p3"`.
- The text of a step is not in its hash. Thus, you can make the text of an approved step better, and the approval stays.

## Rules for Alternatives

- Write 2 or 3 alternatives in `options`. One alternative gives a warning, and 4 or more give an error.
- An alternative of a step is a set of changes to the files at the last commit of the branch, not at the step. Its text tells the difference from the code of the branch.
  - Each step of the alternative changes one file. It has `edits` (each with an `old` text and a `new` text), or `new` (all the text of a new file).
  - The script does the changes of a step in their sequence. Each `old` text must not be empty, and it must occur one time only in the text that the previous changes give.
  - A step on a file starts from the result of the previous steps of the alternative on that file.
  - An alternative cannot remove a file. If the change must remove a file, tell this to the user in the `reply`.
- An alternative of a commit item is the full new message: `{"text": "Change f1 and add extra()\n\nf1 returns 100. extra() returns 0."}`.
- An alternative of the branch item is a new name for the branch: `{"text": "f1-and-extra"}`.
- If a note does not tell you to change something, write a `reply`. Add alternatives only if a change is necessary.
- When `check` tells you that an alternative does not apply after a new commit, write the alternative again.

## Errors That the User Must Not See

These results are errors, also if the scripts do not stop:

- The code panel shows a file that is different from the file in git at that step.
- An item shows an approval, but its code is different from the code that the user approved.
- The steps of a commit do not give the full commit: a change is in no step, or in two steps.
- A step stays approved after its code changed.
- The page does not keep the marks or the notes until `Send`, for example after a refresh.
- The marks of one version of the page change a different version.
- The page uses the network, or code goes out of the computer.
- The page of a large branch (approximately 1,800 added lines) is larger than approximately `2 MB`.

The scripts and the page stop these errors. Thus, obey these rules:

- Do not write code into the steps of a section.
- Do not change `review.html`, the hashes, the marks, `pages`, or `rounds`.
- Record the marks only with `answers`.
- If you find one of these errors, stop, and tell the user.

## The Commands

Use `python3 -I` for `walkthrough.py`. With `-I`, Python ignores the environment variables of the user and the libraries that `pip` installs for the user. Use `python3` without `-I` for `check_page.py`, because `Playwright` is one of these libraries.

```bash
python3 -I <skill>/scripts/walkthrough.py start BRANCH [--base REVISION] [--name NAME]
python3 -I <skill>/scripts/walkthrough.py start --pr NUMBER [--base REVISION] [--name NAME]
python3 -I <skill>/scripts/walkthrough.py parts FOLDER [SECTION ...]
python3 -I <skill>/scripts/walkthrough.py check FOLDER
python3 -I <skill>/scripts/walkthrough.py build FOLDER
python3 -I <skill>/scripts/walkthrough.py answers FOLDER FILE
python3 -I <skill>/scripts/walkthrough.py apply FOLDER ID
python3 -I <skill>/scripts/walkthrough.py update FOLDER
python3 -I <skill>/scripts/walkthrough.py reword FOLDER
python3 <skill>/scripts/check_page.py FOLDER/review.html
```

If a command cannot do its work, it stops with `Error: …`. For these errors, and for two lines of `update` that are not errors, do these steps:

| The error | Do this |
|---|---|
| `These answers are from another build of version N` or `These answers are for version N, but the review is at version M` | Tell the user to refresh the page and to send the marks again. |
| `line N: …` from `answers` | Tell the user to select `Send` again, and to give you all the text. |
| `There is no branch …`, `… has no commits after its base …`, or `gh pr view … failed` | Tell the user. |
| `… is not a path in the repository` from `check` or `build` | Correct the path in the alternative. Use a path in the repository with no `/` at the start, no `..`, and no `.git`. |
| `… is not a path in the repository` from `apply` | A link in the worktree goes out of the repository, or into its `.git` folder. Tell the user about the link. If the user changes the link, do `apply` again. If the user keeps the link, write new alternatives for the item without this path. Then continue with the other `pick` lines and with step 8. Then do step 11, and tell the user to select an alternative again. |
| `… has changes. Commit or stash them first.` | Tell the user. Do not remove or move the changes of the user. |
| `… exists in … but not in git. Move it away first.` or `… is a file in …, not a folder.` | Tell the user. A file of the user is at a path that the alternative writes. |
| `The branch is at …, not at …. Run update first.` from `apply` | Do `update`, and divide the new sections into steps. Then do `apply` again. If `update` gives `No new commits.`, tell the user that the worktree of the branch is at a different commit. |
| `The branch is not at …. Run update first.` from `reword` | Do `update`, and divide the new sections into steps. Then continue at step 11, because the user must examine the new commits before `reword`. If `update` gives `No new commits.`, tell the user that the local branch is at a different commit. |
| `The local branch … is behind this review …` from `update` | Tell the user. Get the approval of the user before you use `git pull --ff-only` in the worktree of the branch. Then do `update` again. Do not use `git pull` without the approval of the user. |
| The line `The local branch … is behind the PR. …` from `update` | This line is not an error: the review continues with the commits of the PR. Tell the user. Before the next `apply` or `reword`, get the approval of the user. Then use `git pull --ff-only` in the worktree of the branch. |
| The line `PR … could not be read (…), so update used only the local branch.` from `update` | This line is not an error. The PR can have commits that `update` did not add. Tell the user. When `gh` operates again, do `update` again. |
| `The option does not apply to the head any more` | Write new alternatives for the item, with the `version` of `review.json`. Then continue with the other `pick` lines and with step 8. Then do step 11, and tell the user to select an alternative again. |
| `Check out BRANCH in a worktree first.` or `There is no local branch BRANCH.` | Tell the user. Check out the branch only with the approval of the user, for example with `gh pr checkout NUMBER`. |
| `The branch was rewritten: … Start a new review.` | This error is only for a branch with different commits, for example after `git rebase` or `git commit --amend`. A branch that is only behind gives a different error. Tell the user. With the approval of the user, start a new review with `--name`. |
| `The PR does not have …` from `update` | Tell the user. The local branch can have commits from step 9 that are not on the server. In this condition, the user must merge the PR into the local branch with `git pull --no-rebase`, and must not rebase it. Then do `update` again. If the local branch has no such commits, the PR has different commits, for example after `git rebase` or `git commit --amend`. Then, with the approval of the user, start a new review with `--name`. |
| `The branch … stops git from making the branch …` | Tell the user. The user can remove that branch, and then you do `reword` again. If the user keeps that branch, write new alternatives for the branch item, with the `version` of `review.json`. Then build the page as in step 5, open it, and tell the user to select a name again. |
| `… the steps do not give the file of the commit` | Stop, and tell the user. This is an error of the plugin. |
