# The Errors of the Commands

This file gives the steps for each error of the commands of the walkthrough skill. If a command cannot do its work, it stops with `Error: …`. Some lines in the table are not errors, but they also have steps.

The step numbers in the table are the steps of the procedure in `SKILL.md`.

Do not correct the repository of the user to remove an error. These commands change the work of the user: `git stash`, `git checkout`, `git switch`, `git pull`, `git merge`, `git rebase`, and `git reset`. Use them only with the approval of the user.

| The error | Do this |
|---|---|
| `These answers are from another build of version N` or `These answers are for version N, but the review is at version M` | Tell the user to refresh the page and to send the marks again. |
| `The text of these answers is not the text that the page gave: …` or `These answers have no check value in the first line. …` from `answers` | The file does not have the text that the user gave. Write all the text of the user into the file again with the Write tool, with no change. Then do `answers` again. If the error stays, tell the user to refresh the page and to send the marks again. The marks stay when the user refreshes the page. |
| `line N: …` from `answers` | Tell the user to select `Send` again, and to give you all the text. |
| `Cannot read FILE: …` from `steps`, `try`, or `reply` | The file is not correct JSON. Correct the file, and do the command again. |
| `… is not a review file of this skill: …` | The scripts did not write this `review.json`, or a person or a program changed it. If the error is about the format, a different version of the plugin wrote the file. Do not use this folder, and do not correct the file. Tell the user. |
| `… is a commit message or the branch name: use reword` from `apply` | Do not do `apply` for this item. `reword` makes it in step 11. |
| `There is no branch …`, `… has no commits after its base …`, or `gh pr view … failed` | Tell the user. |
| An error about the steps from `status` or `build`, for example `c1: p2 of app.py is in no step` | Write the steps of the section again (step 3). |
| `… is not a path in the repository` from `reply` or `build` | Correct the path in the alternative. Use a path in the repository with no `/` at the start, no `..`, and no `.git`. |
| `… is not a path in the repository` from `apply` | A link in the worktree goes out of the repository, or into its `.git` folder. Tell the user about the link. If the user changes the link, do `apply` again. If the user keeps the link, write new alternatives for the item without this path (step 8). Then continue with the other `pick` lines. In step 10, tell the user to select an alternative again. |
| `… has changes. Commit or stash them first.` | Tell the user. Do not remove or move the changes of the user. |
| `… exists in … but not in git. Move it away first.` or `… is a file in …, not a folder.` | Tell the user. A file of the user is at a path that the alternative writes. |
| `The branch is at …, not at …. Run update first.` from `apply` | Do `update`, and divide the new sections into steps. Then do `apply` again. If `update` gives `No new commits.`, tell the user that the worktree of the branch is at a different commit. |
| `The branch is not at …. Run update first.` from `reword` | Do `update`, and divide the new sections into steps. Then do step 10, because the user must examine the new commits before `reword`. If `update` gives `No new commits.`, tell the user that the local branch is at a different commit. |
| `The local branch … is behind this review …` from `update` | Tell the user. Get the approval of the user before you use `git pull --ff-only` in the worktree of the branch. Then do `update` again. Do not use `git pull` without the approval of the user. |
| The line `The local branch … is behind the PR. …` from `update` | This line is not an error: the review continues with the commits of the PR. Tell the user. Before the next `apply` or `reword`, get the approval of the user. Then use `git pull --ff-only` in the worktree of the branch. |
| The line `PR … could not be read (…), so update used only the local branch.` from `update` | This line is not an error. The PR can have commits that `update` did not add. Tell the user. When `gh` operates again, do `update` again. |
| `PR … is merged, so … does not change its branch.` or `PR … is closed, so … does not change its branch.` from `apply` or `reword` | Do not do `apply` or `reword` in this review. The alternatives are only information for the user (step 1). Tell the user that the selected alternatives do not change the branch. |
| The line `PR … could not be read (…), so … did not get its state.` from `apply` or `reword` | This line is not an error. The command did its work, but it did not make sure that the PR is open. Tell the user. When `gh` operates again, get the state of the PR (step 1). |
| `The option does not apply to the head any more` | Write new alternatives for the item (step 8). Then continue with the other `pick` lines. In step 10, tell the user to select an alternative again. |
| `Check out BRANCH in a worktree first.` or `There is no local branch BRANCH.` | Tell the user. Check out the branch only with the approval of the user, for example with `gh pr checkout NUMBER`. |
| `The branch was rewritten: … Start a new review.` | This error is only for a branch with different commits, for example after `git rebase` or `git commit --amend`. A branch that is only behind gives a different error. Tell the user. With the approval of the user, start a new review with `--name`. |
| `The PR does not have …` from `update` | Tell the user. The local branch can have commits from step 7 that are not on the server. In this condition, get the approval of the user before you use `git pull --no-rebase` in the worktree of the branch. Then do `update` again. If the local branch has no such commits, the PR has different commits, for example after `git rebase` or `git commit --amend`. Then, with the approval of the user, start a new review with `--name`. |
| `The branch … stops git from making the branch …` | Tell the user. The user can remove that branch, and then you do `reword` again. If the user keeps that branch, write new alternatives for the branch item (step 8). Then do step 10, and tell the user to select a name again. |
| `… the steps do not give the file of the commit` | Stop, and tell the user. This is an error of the plugin. |
| The line `The items of these marks cannot show: …` from `answers` | This line is not an error of `answers`. The marks are in the review, and the review has its new version. The text after `show:` is the error of a different command. Find that error in this table. Then do its steps. Do not do `answers` again with the same text. |
| The line `note: git did not compare the texts of the files of this commit, …` from `parts`, or the same text in a `warning:` line from `check` or `build` | This line is not an error. For this commit, git found only the files with a new path that keep all their text. Each other file with a new path shows as a removed file and a new file. Write the steps for the files that `parts` gives. Tell the user about the line. |
| `git diff-tree gave an entry that the scripts cannot read, for commit …` | Stop, and tell the user. This is an error of the plugin. The scripts cannot read the files of that commit. Do not write its steps from a different source. |
