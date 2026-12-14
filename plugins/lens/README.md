# The `lens` Mod for Claude Code

The `lens` mod adds the `/lens` command to Claude Code. The command has 10 prompts that help you with a plan, a decision, a text, or a new subject:

| Number | Full Name | Short Name | Prompt |
|---|---|---|---|
| 1 | `simplifier` | `si` | `The Simplifier` |
| 2 | `gap-finder` | `gf` | `The Gap Finder` |
| 3 | `80-20` | `80` | `The 80/20` |
| 4 | `interviewer` | `iv` | `The Interviewer` |
| 5 | `expert-panel` | `ep` | `The Expert Panel` |
| 6 | `decision-matrix` | `dm` | `The Decision Matrix` |
| 7 | `reverse-engineer` | `re` | `The Reverse Engineer` |
| 8 | `devils-advocate` | `da` | `The Devil's Advocate` |
| 9 | `pre-mortem` | `pm` | `The Pre-Mortem` |
| 10 | `editor` | `ed` | `The Editor` |

## Before You Start

The computer must have Claude Code 2.1.337 or a higher version. The tests of the mod used this version.

## Install the Mod

1. Start a Claude Code session in the terminal:

   ```bash
   claude
   ```

2. Type this command in the session:

   ```text
   /plugin install lens --marketplace rexcosta/claude-kit
   ```

3. When Claude Code shows `Add marketplace?`, type `y`.

   NOTE: Claude Code adds the `claude-kit` marketplace one time. Then you can install the other plugins of the marketplace with a shorter command.

4. Select `user` with the `Enter` key.

   NOTE: With `user`, Claude Code loads the mod in all your sessions.

To install the mod without a session, use this command:

```bash
claude plugin install lens --marketplace rexcosta/claude-kit
```

## Use the Mod

- To show the list of the prompts, type `/lens`. The list tells you when to use each prompt.

  NOTE: `/lens help` and `/lens h` show the same list.

- To show a full prompt, type `/lens` and the name of the prompt. For example, type `/lens pre-mortem`. Then you can make a copy of the prompt.
- To use a prompt for your subject, type the subject after the name. For example, type `/lens pm my app launch`.

  NOTE: Each prompt has parts between `[` and `]`, for example `[project]`. Claude finds the data for these parts in your subject and in the session. If your subject gives the name of a file, Claude also reads the file. If only you know some necessary data, Claude tells you in one short message to give the data. Claude selects the other data. Then Claude obeys the prompt.

- The subject can be a long text, the name of a file, or a part of the session. For example:

  ```text
  /lens ed docs/announcement.md for customers
  /lens da the plan above
  ```

You can type the full name, the short name, or the number of the prompt. For example, `/lens pre-mortem`, `/lens pm`, and `/lens 9` are the same.

The full name can have a small error. For example, `pre mortem` and `pre-mortum` are permitted. The start of the full name is also sufficient, for example `expert`.

## The Line at the Start of a Session

When you start a session in the terminal, the mod shows this line: `Want a prompt reminder? Type /lens`. The mod shows the line a maximum of one time each day.

## The Sources of the Prompts

The prompts are from these sources:

- [`Awa K. Penn`](https://www.facebook.com/people/Awa-K-Penn/61562708253269/): all 10 prompts. The mod has a different text for `80-20`, `decision-matrix`, `reverse-engineer`, and `pre-mortem`.

When the mod shows a full prompt, it also shows the source of the prompt.

The `LICENSE` file is for the code of the mod. It is not for the text of the prompts.

## Get a New Version of the Mod

1. Get the new version of the marketplace:

   ```bash
   claude plugin marketplace update claude-kit
   ```

2. Get the new version of the mod:

   ```bash
   claude plugin update lens@claude-kit
   ```

3. Type `/reload-plugins` in each session that is open.

   NOTE: You can also start a new session. A new session loads the new version.

## Remove the Mod

1. Remove the mod:

   ```bash
   claude plugin uninstall lens@claude-kit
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
   claude --plugin-dir plugins/lens
   ```

   NOTE: Claude Code writes the TypeScript types of its API into the `plugins/lens/.claude-plugin/types` folder. The `tsconfig.json` file of the mod uses these types. Git does not keep this folder.

3. Make the changes in the `plugins/lens` folder.

   NOTE: The `hooks/lenses.ts` file contains the prompts and their names. The `hooks/match.ts` file finds the prompt for the name that you type. If you add a prompt, write its source in `hooks/lenses.ts` and in [The Sources of the Prompts](#the-sources-of-the-prompts).

4. Do a check of the mod:

   ```bash
   claude plugin validate plugins/lens
   ```

5. Do the tests of the mod:

   ```bash
   claude plugin test plugins/lens
   ```

   NOTE: The output must show `0 fail`.

6. Increase the `version` in `plugins/lens/.claude-plugin/plugin.json`.

   NOTE: The version tells `claude plugin update` that the mod has changes.

7. Send the changes to GitHub in a new branch:

   ```bash
   git switch -c BRANCH-NAME
   git add plugins/lens
   git commit -m "lens: DESCRIPTION OF THE CHANGE"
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
    claude plugin tag plugins/lens --push
    ```

    NOTE: The tag shows which commit has each version of the mod.
