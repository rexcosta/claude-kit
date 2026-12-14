# Flow Tree Skill for Claude Code

The `flow-tree` plugin gives the `flow-tree` skill to Claude Code. With this skill, Claude makes a flow tree. A flow tree is an HTML page that shows a user flow as a tree of screens. The user flow can be for iOS, Android, macOS, the web, or more than one of these platforms.

## The Parts of a Flow Tree

- The tree shows the paths between the screens. It shows the primary path from the left to the right, or on a phone from the top to the bottom.
- Each screen has a card. The card gives the API requests, the events, the data that the screen saves, and the paths out of the screen with their conditions.
- The card also gives the accessibility ID, the label, and the role of each element. UI tests use the accessibility IDs to find the elements.
- An API request can have an example of the data that it sends and an example of each response.
- You can go along a path one step at a time. The flow tree shows the API requests and the events of each step.
- When you try an example path, the screens that are not on the path are dim.
- The flow tree makes test cases in Gherkin. It also gives the tables of the accessibility IDs, the events, and the endpoints as CSV.
- The flow tree shows its version and the changes of each version.
- On a computer, the tree fills the window. When you point at a screen, the flow tree shows its card. If you tap the screen, the card stays open, and you can also see the other tabs.
- When you point at a connection between two screens, the flow tree shows the steps that go along the connection. If you tap the connection, the steps stay open.
- The `ⓘ` button at the top of the page shows a line of text about the page, the version, and the layout buttons. You can select a different layout: the tree on the left, on the right, above the text, or below the text. You can also show only the text.

One JSON section in the HTML file contains all the data of the flow tree. To change the flow tree, Claude changes the data. Claude does not change the HTML code.

## Before You Start

The computer must have Python 3.9 or a higher version. The scripts `build_page.py`, `check_flow.py`, and `diff_flow.py` use only the standard library of Python.

These items are optional:

- `Pillow`. The script `prep_images.py` uses `Pillow` to make the screenshots and the design files smaller. To install `Pillow`, use this command:

  ```bash
  python3 -m pip install pillow
  ```

- `Playwright` with `Chromium`. The script `shoot.py` uses `Playwright` to do a check of the page in a browser. To install `Playwright` and `Chromium`, use these commands:

  ```bash
  python3 -m pip install playwright
  python3 -m playwright install chromium
  ```

## Install the Plugin

1. Start a Claude Code session in the terminal:

   ```bash
   claude
   ```

2. Type this command in the session:

   ```text
   /plugin install flow-tree --marketplace rexcosta/claude-kit
   ```

3. When Claude Code shows `Add marketplace?`, type `y`.

   NOTE: Claude Code adds the `claude-kit` marketplace one time. Then you can install the other plugins of the marketplace with a shorter command.

4. Select `user` with the `Enter` key.

   NOTE: With `user`, Claude Code loads the skill in all your sessions.

To install the plugin without a session, use this command:

```bash
claude plugin install flow-tree --marketplace rexcosta/claude-kit
```

## Use the Skill

Type the command of the skill in the session, with your instructions after it:

```text
/flow-tree:flow-tree Make a flow tree of the signup flow
/flow-tree:flow-tree Add a gift card step to purchase-flow.html
```

NOTE: Only you can start the skill, and only with this command. If you type only the command, Claude uses the user flow or the flow tree that you gave before in the session. If you did not give one, Claude tells you to give it.

- To make a flow tree, write the user flow after the command. Give Claude the notes, the tickets, the designs, the screenshots, or the API specifications that you have.

  NOTE: If you do not give the platforms of the user flow, Claude tells you to select them first. If your files do not give a part of the user flow, Claude writes a possible part. Claude also adds an item about that part to `Open questions` on the page. Then your team can make sure that the part is correct.

- To change a flow tree, write the link or the file of the flow tree after the command. Then write the change.

  NOTE: Claude increases the version of the flow tree and adds the change to the list of changes. Claude also tells you if you must change UI tests or dashboards.

- To get a written specification of the user flow, add `Also write the spec as a document` to your instructions.

Claude writes `flow.json` and `page.html` in the folder where you started Claude Code. If the session can publish artifacts, Claude also publishes the flow tree as an artifact.

## Get a New Version of the Plugin

1. Get the new version of the marketplace:

   ```bash
   claude plugin marketplace update claude-kit
   ```

2. Get the new version of the plugin:

   ```bash
   claude plugin update flow-tree@claude-kit
   ```

3. Type `/reload-plugins` in each session that is open.

## Remove the Plugin

1. Remove the plugin:

   ```bash
   claude plugin uninstall flow-tree@claude-kit
   ```

2. Start a new session.

## Change the Plugin

1. Download the repository:

   ```bash
   git clone https://github.com/rexcosta/claude-kit.git
   cd claude-kit
   ```

2. Make the changes in the `plugins/flow-tree` folder.
3. Do the tests of the scripts and the check of the two examples:

   ```bash
   python3 -m unittest discover -s plugins/flow-tree/skills/flow-tree/scripts
   python3 -I plugins/flow-tree/skills/flow-tree/scripts/check_flow.py plugins/flow-tree/skills/flow-tree/assets/flow-tree-template.html
   python3 -I plugins/flow-tree/skills/flow-tree/scripts/check_flow.py plugins/flow-tree/skills/flow-tree/assets/examples/signup-flow.json
   ```

   NOTE: The last line of the tests must start with `OK`. The tests of the layouts use `Playwright`. If `Playwright` is not installed, Python does not do these tests, and the last line shows `skipped`. The last line of each check must show `0 errors, 0 warnings`.

4. If you changed `SKILL.md` or a file in the `references` folder, do the STE check of the file:

   ```bash
   python3 -I plugins/writing-ste/skills/writing-ste/scripts/ste_check.py FILE
   ```

   NOTE: The text of the skill is in STE. The last line of the output must show `0 errors`. The checker uses the dictionary file of the `writing-ste` plugin.

5. If you changed the code of `flow-tree-template.html`, increase `N` in `<meta name="generator" content="flow-tree N">`.

   NOTE: `build_page.py` compares this number with the number in a flow tree that Claude made before. If the number in the flow tree is lower, `build_page.py` tells Claude to use `--upgrade`.

6. If you changed `flow-tree-template.html`, do a check of `flow-tree-template.html` in a browser:

   ```bash
   python3 plugins/flow-tree/skills/flow-tree/scripts/shoot.py plugins/flow-tree/skills/flow-tree/assets/flow-tree-template.html /tmp/flow-tree-shots
   ```

   NOTE: This step uses `Playwright`. This command does not use `-I`, because with `-I`, Python does not find the libraries that `pip` installs for the user. The output must show `No script errors or sideways scrolling.` Then examine the screenshots in `/tmp/flow-tree-shots`.

7. If you changed `SKILL.md` or a file in the `references` folder, you can do the test cases of the plugin:

   ```bash
   claude plugin eval plugins/flow-tree --allow-tools Bash Write Edit --scaffold --ablation none --no-publish
   ```

   NOTE: This step is optional. The `evals` folder has three test cases. The command starts Claude one time for each test case. Thus, it starts Claude three times, and this uses a part of the limits of your account. Then Claude examines each result with the checks of the test case.

   NOTE: Each prompt starts with the command of the skill. Without the plugin, Claude Code does not have this command. Thus, with `--ablation none`, `claude plugin eval` does not start Claude without the plugin. With `--no-publish`, the report stays on your computer, in the `plugins/flow-tree/evals/results` folder.

8. Do a check of the plugin:

   ```bash
   claude plugin validate plugins/flow-tree
   ```

9. Increase the `version` in `plugins/flow-tree/.claude-plugin/plugin.json`.

   NOTE: The version tells `claude plugin update` that the plugin has changes.

10. Send the changes to GitHub in a new branch:

    ```bash
    git switch -c BRANCH-NAME
    git add plugins/flow-tree
    git commit -m "flow-tree: DESCRIPTION OF THE CHANGE"
    git push -u origin BRANCH-NAME
    ```

    NOTE: The `main` branch accepts changes only from a PR.

11. Make a PR for the branch:

    ```bash
    gh pr create --fill
    ```

12. If the `main` branch has new commits, put your branch on top of `main`:

    ```bash
    git fetch origin
    git rebase origin/main
    git push --force-with-lease
    ```

    NOTE: You can also select `Update branch` and then `Update with rebase` on the page of the PR.

13. After the approval of the PR, merge the PR with a merge commit:

    ```bash
    gh pr merge --merge
    ```

    NOTE: The rules of the repository accept only a merge commit. Then each PR shows as one merge commit in the `main` branch.

14. Give a tag to the new version:

    ```bash
    git switch main
    git pull
    claude plugin tag plugins/flow-tree --push
    ```

    NOTE: The tag shows which commit has each version of the plugin.
