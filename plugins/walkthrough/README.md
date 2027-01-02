# Walkthrough Skill for Claude Code

The `walkthrough` plugin gives the `walkthrough` skill to Claude Code. With this skill, Claude shows the commits of a branch or a PR as steps on an HTML page. You examine each step adjacent to its code, and you select `Approve` or `Disapprove`. Claude reads your marks, and gives alternatives for each change that you do not accept.

## The Parts of a Walkthrough

- Each commit of the branch is a section of the page. Merge commits do not show.
- Claude divides each commit into small steps: one function, one group of tests, or one section of a document. Each step has a short text.
- The code panel shows the full file after the step, and highlights the lines that the step adds. Where the step removes lines, the panel shows a mark, and the removed lines below the mark. If you select `Removed lines` at the top of the code panel, the panel shows only the marks, for all the steps. To show the removed lines again, select `Removed lines` again. The browser keeps this selection. If you select a mark, the panel does not show the removed lines of that mark. If you select the mark again, the panel shows them again.
- The code panel shows these types of code in colors:
  - C, C++, C#, Java, Kotlin, and Swift
  - JavaScript, TypeScript, PHP, Python, and Ruby
  - HTML, XML, CSS, JSON, YAML, and Markdown
  - Shell scripts

  Other files show with no colors. In a file with more than 40,000 characters, the lines show first, and the colors show a short time after them. A file with more than 200,000 characters, or with a line of more than 2,000 characters, shows with no colors. Thus, the page stays fast.
- If a commit gives a new path to a file, the page shows one file at the new path. The top of the code panel shows `renamed from` and the previous path, and the panel highlights only the lines that changed. A review that you started with version 0.1.7 or a lower version shows such a file as before: a removed file and a new file.
- If a step has two or more changes, the top of the code panel shows the number of the change. The down arrow shows the next change, and the up arrow shows the change before it.
- The page also shows the name of the branch and the message of each commit as items.
- The page shows one item at a time. The list at the top of the page gives all the items, with the state of each item. To show an item, select it in the list.
- Each item has an `Approve` button and a `Disapprove` button. For each `Disapprove`, write a note. Tell Claude the error, or the information that you want.
- After `Approve`, the page shows the next item. `Next` shows the next item, and `Back` shows the item before it.
- Below the note of a `Disapprove`, `Submit` shows the next item, and `Submit and end walkthrough` does the same as `Send`. These two buttons operate only when the note has text. Use `Submit and end walkthrough` to send your marks before you examine all the items. In the next version, you can give marks to the items that you did not examine.
- The browser keeps your marks until you select `Send`, also if you refresh the page. After a refresh, the page shows the same item.
- `Send` makes a copy of a short text with your marks. You put this text into the Claude Code session.
- Claude then builds the next version of the page. Below each item with a `Disapprove` mark, Claude writes a text for you, 2 or 3 alternatives, or a text with alternatives. For an alternative of a step, the code panel shows its code.
- If Claude knows the test command of your project, Claude does the tests on each alternative of a step before it shows the alternative. Claude does the tests again before it commits a selected alternative. If a test gives an error, Claude does not make the commit, and tells you.
- If you select an alternative of a step (`Pick option N`), Claude commits it on the branch. The next version of the page shows this commit, and its steps are approved.
- If you select a new commit message or a new branch name, Claude changes the commits and the branch at the end. Claude gets your approval first.
- Claude does not use `git push`. You send the branch to the server.

The page is one HTML file. It operates from a file on your computer, with no server and no network.

Claude keeps the review in the `docs/superpowers/reviews` folder of your repository. If git does not ignore this folder, Claude adds it to the `.git/info/exclude` file. Thus, no file of your project changes.

## Before You Start

The computer must have these items:

- Python 3.9 or a higher version. The scripts use only the standard library of Python.
- `git`.
- `gh`, the GitHub command for the terminal, to review a PR. Log in with `gh auth login`.

This item is optional:

- `Playwright` with `Chromium`. The script `check_page.py` uses `Playwright` to do a check of the page in a browser. To install `Playwright` and `Chromium`, use these commands:

  ```bash
  python3 -m pip install playwright
  python3 -m playwright install chromium
  ```

## The Code of Prism

The page has a copy of Prism 1.30.0, which gives the colors of the code. Prism has the MIT License, "Copyright (c) 2012 Lea Verou". The full text of the license is at the top of `skills/walkthrough/assets/prism.js`. Each page also has this text.

## Install the Plugin

1. Start a Claude Code session in the terminal:

   ```bash
   claude
   ```

2. Type this command in the session:

   ```text
   /plugin install walkthrough --marketplace rexcosta/claude-kit
   ```

3. When Claude Code shows `Add marketplace?`, type `y`.

   NOTE: Claude Code adds the `claude-kit` marketplace one time. Then you can install the other plugins of the marketplace with a shorter command.

4. Select `user` with the `Enter` key.

   NOTE: With `user`, Claude Code loads the skill in all your sessions.

To install the plugin without a session, use this command:

```bash
claude plugin install walkthrough --marketplace rexcosta/claude-kit
```

## Use the Skill

1. Start a Claude Code session in the folder of your repository.
2. Type the command of the skill in the session, with a branch or a PR after it:

   ```text
   /walkthrough:walkthrough my-branch
   /walkthrough:walkthrough PR 12
   ```

   NOTE: Only you can start the skill, and only with this command. If you give no branch and no PR, Claude uses the branch of the session. Claude opens the page in your browser, and gives you the path of the page.

   NOTE: In the turn that starts with this command, the scripts of the skill read git and write into the review folder without your approval. For a PR, they also read the PR with `gh`, and they can get its commits from the server with `git fetch`. All the other commands obey your settings. These include the commands of the skill that write into the files of your branch, change your commits, or do the tests of your project.

3. Select `Approve` or `Disapprove` on each item. For each `Disapprove`, write a note. Then select `Submit`.

   NOTE: After `Approve`, the page shows the next item. The `j` and `k` keys do the same as `Next` and `Back`. The `a` key selects `Approve`, and the `d` key selects `Disapprove`. The `n` key shows the next item that has no mark. `Keys` at the top of the page shows the list of the keys.

4. Select `Send`, or `Submit and end walkthrough` below a note. The page makes a copy of the text of your marks.

   NOTE: If the page cannot make the copy, it shows the text. Then make a copy of the text.

5. Put the text into the session.

   NOTE: In a new session, type `/walkthrough:walkthrough` before the text. Without the command, Claude does not know the text. In the same session, the command before the text is optional. With the command, the note of step 2 about your approval also applies to that turn.

6. Claude writes its texts and alternatives, and opens the next version of the page. Do steps 3 to 5 again until all the items are approved.

   NOTE: The next version of the page opens at the first item that is not approved. An approval stays while the code of the item does not change.

## Get a New Version of the Plugin

1. Get the new version of the marketplace:

   ```bash
   claude plugin marketplace update claude-kit
   ```

2. Get the new version of the plugin:

   ```bash
   claude plugin update walkthrough@claude-kit
   ```

3. Type `/reload-plugins` in each session that is open.

## Remove the Plugin

1. Remove the plugin:

   ```bash
   claude plugin uninstall walkthrough@claude-kit
   ```

2. Start a new session.

## Change the Plugin

1. Download the repository:

   ```bash
   git clone https://github.com/rexcosta/claude-kit.git
   cd claude-kit
   ```

2. Make the changes in the `plugins/walkthrough` folder.
3. Do the tests of the scripts and of the page:

   ```bash
   python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
   ```

   NOTE: The last line of the output must start with `OK`. The tests of the page use `Playwright` with `Chromium`. If `Playwright` is not installed, Python does not do these tests, and the last line shows `skipped`. Python also does the tests of the page in `WebKit`, which `Safari` uses. If `WebKit` is not installed, these tests show as `skipped`. The command `python3 -m playwright install webkit` installs `WebKit`.

4. If you changed the scripts, do a check of the prompts of the test cases:

   ```bash
   python3 -I plugins/walkthrough/evals/fixture/make_case.py --check
   ```

   NOTE: The `evals` folder has four test cases. The prompt of a test case has the build token of a page. If a change of the scripts gives a different token to a page, the output shows the correct prompt. Put that prompt into the `prompt.md` file of the test case.

5. If you changed the template or the scripts of the page, do a check of a page in a browser. Use the skill to make a review of a branch. Then make the page again with the scripts of the repository, and do the check:

   ```bash
   python3 -I plugins/walkthrough/skills/walkthrough/scripts/walkthrough.py build FOLDER
   python3 plugins/walkthrough/skills/walkthrough/scripts/check_page.py FOLDER/review.html
   ```

   NOTE: `FOLDER` is the folder of the review. `check_page.py` opens only a page that the `build` command of the same scripts made. The second command does not use `-I`, because with `-I`, Python does not find the libraries that `pip` installs for the user. The output must show `No script errors. No network requests.`

6. If you use a new version of Prism, make `assets/prism.js` again:
   1. Download the package of the new version from npm: `https://registry.npmjs.org/prismjs/-/prismjs-VERSION.tgz`.
   2. In `plugins/walkthrough/skills/walkthrough/scripts/make_prism.py`, change `VERSION`. Then change `INTEGRITY` to the `dist.integrity` value at `https://registry.npmjs.org/prismjs/VERSION`.
   3. Use this command:

      ```bash
      python3 -I plugins/walkthrough/skills/walkthrough/scripts/make_prism.py FILE
      ```

   4. Do the tests again, with the path of the package in `PRISM_TGZ`:

      ```bash
      PRISM_TGZ=FILE python3 -m unittest discover -s plugins/walkthrough/skills/walkthrough/scripts
      ```

   NOTE: `FILE` is the package that you downloaded. If the package does not agree with `INTEGRITY`, `make_prism.py` stops. With `PRISM_TGZ`, a test makes sure that `assets/prism.js` is the code of the package.

7. If you changed `SKILL.md`, `README.md`, or a file in the `references` folder, do the STE check of the file:

   ```bash
   python3 -I plugins/writing-ste/skills/writing-ste/scripts/ste_check.py FILE
   ```

   NOTE: The texts of the plugin are in STE. The last line of the output must show `0 errors`. The checker uses the dictionary file of the `writing-ste` plugin.

8. If you changed `SKILL.md`, a file in the `references` folder, or the scripts, you can do the test cases of the plugin:

   ```bash
   claude plugin eval plugins/walkthrough --allow-tools Bash Write Edit --scaffold --ablation none --no-publish
   ```

   NOTE: This step is optional. The command starts Claude one time for each test case. Thus, it starts Claude four times, and this uses a part of the limits of your account. With `--scaffold`, each test case makes a small git repository for Claude. Then Claude examines each result with the checks of the test case.

   NOTE: Each prompt starts with the command of the skill. Without the plugin, Claude Code does not have this command. Thus, with `--ablation none`, `claude plugin eval` does not start Claude without the plugin. With `--no-publish`, the report stays on your computer, in the `plugins/walkthrough/evals/results` folder.

   NOTE: `claude plugin eval` gives each test case limits for the files that the session can read. On a Mac, `/usr/bin/git` starts the git of the Command Line Tools, and it cannot start with these limits. Then the session cannot use git, and the plugin is not the cause. This was the result of one test case on 2026-12-31 with Claude Code 2.1.358. The documentation of the command tells that the session also cannot read the `~` folder, where `pip` installs `Playwright` for the user.

   NOTE: A test case also operates in a session that has no such limits. The `place-files.sh` script of the test case makes its repository in the folder where you start the script. The `prompt.md` file of the test case has the prompt, after its first lines between `---`.

9. Do a check of the plugin and of the marketplace:

   ```bash
   claude plugin validate plugins/walkthrough
   claude plugin validate .
   ```

10. Increase the `version` in `plugins/walkthrough/.claude-plugin/plugin.json`.

    NOTE: The version tells `claude plugin update` that the plugin has changes.

11. Send the changes to GitHub in a new branch:

    ```bash
    git switch -c BRANCH-NAME
    git add plugins/walkthrough
    git commit -m "DESCRIPTION OF THE CHANGE"
    git push -u origin BRANCH-NAME
    ```

    NOTE: The `main` branch accepts changes only from a PR.

12. Make a PR for the branch:

    ```bash
    gh pr create --fill
    ```

13. If the `main` branch has new commits, put your branch on top of `main`:

    ```bash
    git fetch origin
    git rebase origin/main
    git push --force-with-lease
    ```

    NOTE: You can also select `Update branch` and then `Update with rebase` on the page of the PR.

14. After the approval of the PR, merge the PR with a merge commit:

    ```bash
    gh pr merge --merge
    ```

    NOTE: The rules of the repository accept only a merge commit. Then each PR shows as one merge commit in the `main` branch.

15. Give a tag to the new version:

    ```bash
    git switch main
    git pull
    claude plugin tag plugins/walkthrough --push
    ```

    NOTE: The tag shows which commit has each version of the plugin.
