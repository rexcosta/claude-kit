# The `issue-by-issue` Mod for Claude Code

The `issue-by-issue` mod adds the `/issue-by-issue` command to Claude Code. Use the command after `/code-review`. The command shows the issues of the review one at a time. For each issue, you select `Skip`, `Save for later`, `Save to comment`, or `Explain more`.

## Before You Start

- The computer must have Claude Code 2.1.353 or a higher version. The tests of the mod used this version.
- To add comments to a PR, Claude uses `gh`, the GitHub command for the terminal. Log in with `gh auth login`.

## Install the Mod

1. Start a Claude Code session in the terminal:

   ```bash
   claude
   ```

2. Type this command in the session:

   ```text
   /plugin install issue-by-issue --marketplace rexcosta/claude-kit
   ```

3. When Claude Code shows `Add marketplace?`, type `y`.

   NOTE: Claude Code adds the `claude-kit` marketplace one time. Then you can install the other plugins of the marketplace with a shorter command.

4. Select `user` with the `Enter` key.

   NOTE: With `user`, Claude Code loads the mod in all your sessions.

To install the mod without a session, use this command:

```bash
claude plugin install issue-by-issue --marketplace rexcosta/claude-kit
```

## Use the Mod

1. Do a code review with `/code-review` in a session.

   NOTE: In the terminal, you can use the session during the code review. At the end of the code review, the session shows a message.

2. After the end of the code review, type `/issue-by-issue` in the same session.

   NOTE: The command uses the result of the last `/code-review` in the session, also after a `/compact`. If you start the session again after a `/compact`, the command cannot find a code review that is before the `/compact`. If there is no result, the command shows the cause. With `--fix` or `--comment`, a code review can give a result without a list of the issues. Then the command cannot show the issues.

3. The command shows the first issue as a card. The card gives this information:
   - The type of the issue, if the review gives it: `important`, `pre-existing`, or `nit`. Each type has a different color.
   - The title of the issue. If the review does not give a title, the title is the first sentence of the problem.
   - The file and the line.
   - The problem, and the result of the problem.
   - The correction of the problem, if the review gives it.

   Below the card, a dialog shows the items that you can select. The dialog also gives the number of the issue, and the number of all the issues.

   ```text
   ╭──────────────────────────────────────────────────────────────╮
   │ ● important  The total skips the discount                    │
   │   src/cart.js:42                                             │
   │                                                              │
   │ total() reads the discount only for two items or more.       │
   │                                                              │
   │ How it fails                                                 │
   │ 1 item + a 10% code → the full price is charged.             │
   │                                                              │
   │ Fix                                                          │
   │ Read the discount for each cart.                             │
   ╰──────────────────────────────────────────────────────────────╯
     Ask · 3 of 8

     What do you want to do with this issue?
     ❯ 1. Skip
       2. Save for later
       3. Save to comment
       4. Explain more
       5. Type something else
   ```

   NOTE: If Claude Code cannot show the card, the dialog shows the information of the card.

4. Select an item with the arrow keys and the `Enter` key, or with its number key:
   - `Skip`: the command shows the next issue.
   - `Save for later`: the command keeps the issue in a list, and shows the next issue.
   - `Save to comment`: the command keeps the issue for a comment on the PR, and shows the next issue.
   - `Explain more`: Claude tells you more about the issue. Then the command shows the same issue again, below the text of Claude.
   - `Type something else`: type the information that you want about the issue. Claude reads your text and gives you the information. Then the command shows the same issue again, below the text of Claude.

   NOTE: `Skip`, `Save for later`, and `Save to comment` do not send a message to Claude. Thus, the next issue shows immediately.

   After you select an item, the card becomes one line. The line shows your selection:

   ```text
   3 of 8 · skipped · The total skips the discount
   ```

5. To stop before the last issue, use the `Esc` key in the dialog.

   NOTE: The command does not show the issues after that issue. It uses only the items that you selected.

After the last issue, or after `Esc`, the command does these steps:

1. The command shows a line with the number of issues for each item that you selected.
2. If you selected `Save to comment` for one or more issues, the command sends these issues to Claude. Claude writes a short comment for each issue, and shows the comments to you.
3. If you tell Claude that the comments are correct, Claude adds the comments to the PR. Claude puts each comment at the file and the line of its issue. All the comments are in one review.

   NOTE: Claude adds no comment to the PR until you tell Claude to add the comments. If the code review was not of a PR, Claude gives you the text of each comment.

   NOTE: If Claude does not get the issues, the command shows the list of your selections. Then you can tell Claude to write the comments.

4. If you selected `Save for later` for one or more issues, the command shows the list of these issues. For each issue, the list gives the file, the line, and the title. Claude can read all the information of the issues. For example, you can type "Correct the issues that I saved for later".

   NOTE: The list stays in the session. If you start the session again with `claude --resume`, the list is in the session.

If you type `/issue-by-issue` again, the command starts again at the first issue of the last review. If you do this before the last issue, the command does not keep your selections. A line tells you this.

The command operates only in a session in the terminal, because you select the items in a dialog. It does not operate with `claude -p`.

## Get a New Version of the Mod

1. Get the new version of the marketplace:

   ```bash
   claude plugin marketplace update claude-kit
   ```

2. Get the new version of the mod:

   ```bash
   claude plugin update issue-by-issue@claude-kit
   ```

3. Type `/reload-plugins` in each session that is open.

   NOTE: You can also start a new session. A new session loads the new version.

## Remove the Mod

1. Remove the mod:

   ```bash
   claude plugin uninstall issue-by-issue@claude-kit
   ```

2. Start a new session.

## Change the Mod

1. Download the repository:

   ```bash
   git clone https://github.com/rexcosta/claude-kit.git
   cd claude-kit
   ```

2. Start a session that loads the mod from its folder:

   ```bash
   claude --plugin-dir plugins/issue-by-issue
   ```

   NOTE: Claude Code writes the TypeScript types of its API into the `plugins/issue-by-issue/.claude-plugin/types` folder. The `tsconfig.json` file of the mod uses these types. Git does not keep this folder.

3. Make the changes in the `plugins/issue-by-issue` folder.

   NOTE: The `hooks/review.ts` file reads the message that a code review gives in the terminal. The `hooks/findings.ts` file finds the issues of the last code review. The `hooks/walk.ts` file shows the dialog for each issue. The `hooks/card.tsx` file shows the card of each issue. The `hooks/texts.ts` file contains all the texts of the mod.

4. Do a check of the mod:

   ```bash
   claude plugin validate plugins/issue-by-issue
   ```

5. Do the tests of the mod:

   ```bash
   claude plugin test plugins/issue-by-issue
   ```

   NOTE: The output must show `0 fail`.

6. Increase the `version` in `plugins/issue-by-issue/.claude-plugin/plugin.json`.

   NOTE: The version tells `claude plugin update` that the mod has changes.

7. Send the changes to GitHub in a new branch:

   ```bash
   git switch -c BRANCH-NAME
   git add plugins/issue-by-issue
   git commit -m "DESCRIPTION OF THE CHANGE"
   git push -u origin BRANCH-NAME
   ```

   NOTE: The `main` branch accepts changes only from a PR.

8. Make a PR for the branch:

   ```bash
   gh pr create --fill
   ```

9. If the `main` branch has new commits, put your branch on top of `main`:

   ```bash
   git fetch origin
   git rebase origin/main
   git push --force-with-lease
   ```

   NOTE: You can also select `Update branch` and then `Update with rebase` on the page of the PR.

10. After the approval of the PR, merge the PR with a merge commit:

    ```bash
    gh pr merge --merge
    ```

    NOTE: The rules of the repository accept only a merge commit. Then each PR shows as one merge commit in the `main` branch.

11. Give a tag to the new version:

    ```bash
    git switch main
    git pull
    claude plugin tag plugins/issue-by-issue --push
    ```

    NOTE: The tag shows which commit has each version of the mod.
