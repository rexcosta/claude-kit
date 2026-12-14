---
name: flow-tree
description: Make or change a flow tree. A flow tree is an HTML page that shows a user flow for iOS, Android, macOS, or the web as a tree of screens. It gives the API requests, events, accessibility IDs, and Gherkin test cases of each screen. Only the user can start this skill.
argument-hint: "[a user flow | a flow tree file or link, and the change]"
disable-model-invocation: true
---

# Flow Tree

A flow tree is one HTML page that contains all its data. It shows the specification of a user flow as a skill tree. PMs, developers, the test team, and the analytics team read the same page:

- The tree shows the connections between the screens.
- The card of each screen gives its specification.
- When the reader goes along a path, the page shows the API requests, the events, and the saved data of each step. It also shows the accessibility IDs that UI tests use to find the elements.
- The `All screens` tab gives the items for all the screens: the scope, the entry points, the rules, and the list of changes.
- The page makes the test cases in Gherkin from the data. It also makes tables of the accessibility IDs, the events, and the endpoints.

All the specification is in one JSON section in the page. The template gives the layout and the functions of the page. Thus, to make or change a flow tree, you write data. You do not write code.

## How the User Starts This Skill

Only the user can start this skill, with the command `/flow-tree:flow-tree`. Claude Code does not let you start it. If the user types text after the command, Claude Code puts this text at the end of this skill, after `ARGUMENTS:`.

- **A user flow** (for example `the signup flow of our web app`), with notes, files, or links: do the procedure in "Make a New Flow Tree".
- **A flow tree and a change** (a file, a link, or the title of a published flow tree): do the procedure in "Change a Flow Tree".
- **A written specification:** obey "A Written Specification".
- **No text:** use the user flow or the flow tree that the user gave in the session before the command. If the session does not have one, tell the user to give a user flow or a flow tree. Then wait until the user gives it.

The last section of this skill is "Before You Give the Page to the User". A summary of the session can remove a part of this skill. If you cannot find that section, read `SKILL.md` in the `Base directory` of this skill again.

## The Files of This Skill

- `assets/flow-tree-template.html`: the page, with an example flow for iOS, Android, and the web in its JSON section. Change the data. Do not change the code of the page.
- `assets/examples/signup-flow.json`: a second example, only for the web. It has 3 columns, a connection that goes around a screen, and a connection around the tree.
- `references/data-format.md`: all the fields of the flow JSON, the rules for the layout of the tree, and a short example. Read it before you write data.
- `references/platforms.md`: where to put the accessibility IDs and the labels on iOS, Android, macOS, and the web. It also gives the rules of each platform for touch areas, text dimensions, spoken text, the focus, and the sequence of the screen reader. It also gives the rules for the `pointer` and the keyboard, autofill, `Back`, and storage on the device. Read the sections for the platforms of the flow.
- `references/patterns.md`: how to write one-time codes, permission dialogs, screen states, timeouts, and entry points in the middle of a flow. Each part has a JSON example. If the flow has one of these parts, read its section.
- `references/page.md`: each part of the page and its function. If the user tells you about a part of the page, read this file. Read it also before you tell the user how to use the page. It is not necessary to read it to make or to change a flow tree.
- `scripts/build_page.py`: puts a flow JSON into the template, or into a page that you made before. Its flags for the texts of the page:
  - `--title`: the title of the browser tab, with two to four words.
  - `--heading`: the title on the page.
  - `--intro`: the line of text at the top of the `ⓘ` panel.
  - `--note`: the note about the source, below the tree. Use a maximum of approximately 80 characters.

  Its other flags:
  - `--base` gives the page that you made before.
  - `--extract` gets the JSON from a page.
  - `--embed` puts the images into the page, for a page that is one file.
  - `--upgrade` puts a page that you made before on the newest code of the template. It keeps the texts and the colors of the page.
- `scripts/check_flow.py`: examines the data of a page or of a JSON file. It finds these errors:
  - Incorrect structure: links that do not go to a screen, the same ID on two items, and example paths that the page cannot do.
  - Missing items of the specification: accessibility IDs, labels, error outcomes, and the version.
  - Items that do not agree: an example request and its endpoint, the properties of one event, and the version and the list of changes.
  - Example values that can be secrets or data about a person.
  - Connections that go across nodes or labels.

  Its `info` lines tell how many outcomes the example paths include, and which screens no example path goes to.
- `scripts/diff_flow.py`: compares two versions of a flow (pages or JSON). It gives the breaking changes first: changed or removed accessibility IDs, outcome IDs, screen keys, events, and event properties. Then it gives the other changes and a possible entry for `changes`. Use it for each change of a flow tree.
- `scripts/prep_images.py`: makes screenshots and design files into small `WebP` files. It writes the `images` entries for the flow JSON. It uses `Pillow`.
- `scripts/shoot.py`: an optional check of the page in a browser. It uses `Playwright`. It makes screenshots of the page on a phone and on a computer. It does all the example paths, opens all the cards, and selects each platform and each layout. It tells you about script errors and images that do not show. It also saves the tables as CSV files, and the test cases for the last platform of the flow in `all-tests.feature`.

The scripts use Python 3.9 or a higher version. `build_page.py`, `check_flow.py`, and `diff_flow.py` use only the standard library of Python. It is not necessary to read the code of the scripts or of the template. Each script shows its flags with `--help`.

In the commands below, `<skill>` is the folder of this skill (the `Base directory` that shows when the skill loads). You cannot always write in this folder. Thus, write `flow.json`, `page.html`, and the images in the folder in which you work.

## The Method for the Specification

The page is only as good as its specification. The method gives the same items for each screen, in the same fields. Thus, a missing item shows as an empty field. The test team does not find it during the tests.

- **`On enter`:** the API request that loads the screen, and the event that the screen sends. Also tell where an event must not occur (`enter.warn`), for example on a `goal` screen that the app user can load again.
- **Accessibility, as elements:**
  - Give an accessibility ID, a label, and a role to each element that the app user uses. Also give them to each element that a test examines. Do not give them to images that give no information.
  - The label is the text that VoiceOver, TalkBack, or a different screen reader speaks. It tells the function of the control in the words of the app user. It includes the item of the control ("Remove {product}, size {size}").
  - Put the parts of a label that change between `{` and `}` ("Pay {total}").
  - The screen also gets an ID. The IDs are for tests, and the screen reader does not speak them. The labels are for persons. Thus, a label does not include an ID.
  - Put the elements in the sequence of the screen reader.
  - Tell where the focus starts when the screen opens (`enter.focus`). For each outcome that changes the screen, tell where the focus goes or which text the screen reader speaks. Usually, an error gets the focus, and a change of status gets spoken text. In `announce`, write the same words as the text on the screen.
  - Add the notes that are only for this screen, for example about autofill and dialogs. Write accurate notes, not general `WCAG` rules. Do not write again the text of `focus` and `announce`. If the procedure is different on each platform, add the platform to the note with `on`.
  - Put the rules for all the screens one time in `rules.a11y`.
- **Entry points:** the usual start, and all the other entry points: deep links, notifications, a saved session that continues, and links in emails. For each entry point, tell these items:
  - The screen that it opens.
  - The condition in which it occurs.
  - The result if the item of the link is not available.
  - The event that records it.
- **Exits:** all the exits of the screen. An exit has the step of the app user (`act`) and the element (`el`). It also has the condition that must be correct (`cond`), and the API request that it sends. Each possible response is an outcome. An outcome has the next screen: a different screen, out of the flow, or the same screen. It also has the event, and the saved data with its location (the database, the device, the payment provider, or a different location).
- **HTTP examples:** for each API request, give an example request (`path` and `query` parameters, headers, and body) and an example response body for each status code. Use example values that the app can have. For secrets, use text between `<` and `>` (`<session token>`). Give only the fields that are important for the screen. If you wrote a request or a response without a source, add an item to `open`.
- **Errors are also outcomes:** `4xx` responses, timeouts, errors in the typed data that the app finds before the API request, and `Back`. Most errors and missing events of an app are in these outcomes. Give each API request a minimum of one error outcome. This is not necessary if a row in `rules.nav` is applicable to network errors and `5xx` for all the API requests. But a row in `rules.nav` has no event. Thus, if the team must have an event for each error, write the error outcomes.
- **`scope` and `security`:** the parts that the flow includes, and the parts that the team does not include in it. Also the rules for security and privacy that the screens do not show:
  - Where each platform keeps the tokens.
  - The data that must not go into logs or analytics.
  - `Idempotency-Key` headers and rate limits.
  - The time after which codes and links are expired.
- **Images and links:** give a screenshot or a design of the screen and of its important states, for example the empty state. Then the reader knows which screen the card is about. Add links to the other information (the design frame, the ticket, the API specification, the tracking plan). Do not write that information again in the page.
- **Preconditions:** each example path tells the conditions that must be correct before it starts, with test data ("the user is signed in as ana@example.com", "Trail shoe size 42 is in stock"). Use example data, not the data of a person. Put the preconditions of all the scenarios in `given` at the top of the data, for example the test system. They become the `Given` lines of the test cases.
- **Versions:** the specification has a version, a status, and a list of changes with dates. Thus, the readers know which version of the specification they use for the work and for the tests. They also know which items changed since the last time that they read it.
- **Names:**
  - A screen ID is a short code of the flow and a number (`CHK-01`). Tickets, designs, and the names of tests use these IDs.
  - The accessibility IDs use one rule for all the flow. The default rule is `<screen>_<element>_<type>` in `snake_case`, the same on all the platforms (`pay_submit_button`).
  - An event name is `object_action` in `snake_case`, with the other properties between `{` and `}` (`checkout_started {value}`). An event always has the same properties. If the app does not always send a property, put `?` at the end of it.
  - Put the properties that all the events send one time in `rules.analytics`.
- **Text:** use short and accurate words. A `note` gives the text that the app user sees ("Shows “Email or password is wrong”"). `save` gives the data that the app writes, and the location ("the order (DB)").

If the documents of the user do not give an item, write the best possible item. Then add an item to `open` about it. One item in `open` can be about many parts of the flow. Thus, the team makes a decision about it, and does not find the problem during the work.

If you wrote items without a source, tell this in the note below the tree (for example "Draft spec, open questions in All screens"). Keep the note short. A long note goes on two or more lines, and the tree has less space. You can write an endpoint, a body, an ID, or an event without a source. Do not show it as an item that the team agreed to.

## Make a New Flow Tree

1. **Find the platforms of the flow:** iOS, Android, macOS, the web, or more than one.
   - If the user did not give the platforms, tell the user to select them. Do this step before you write other data.
   - If the session has a tool that shows selections to the user, use it with these four selections. Let the user select more than one.
   - If the session does not have this tool, tell the user to select the platforms in one short line.
   - The platforms tell where to put the IDs and the labels. They also tell the accessibility notes, the result of `Back`, and the location of the data on the device.
   - Then read the sections of `references/platforms.md` for these platforms.
   - If the user cannot give the platforms and you must continue, select a platform from the documents of the user. Tell this to the user, and add an item to `open`.
2. **Get the flow** from the information that the user gave: notes, a document, tickets, designs, code, or API specifications. `OpenAPI` files and `Postman` files are the best source for the examples of requests and responses. Get these items:
   - The screens.
   - How the app user moves between the screens, and the conditions.
   - The entry points.
   - The API requests and their responses.
   - The events and the saved data.
   - The elements of each screen.

   If the information gives only the primary items, write the other items, and tell this in `open`. After you get the platforms, you can speak to the user about the flow one more time. Do this only if you do not know the structure of the flow. If the user cannot give this information, make the decision. Tell this to the user, and add an item to `open`.
3. **Make a plan of the layout** in some lines. Write the screens of the primary path, the `detour` screens, and the connections that go up. Obey "Layout" and "Connections (`edges`)" in `references/data-format.md`.
4. **Write `flow.json`.** Obey `references/data-format.md`:
   - `version` (`"1.0"`, or `"0.1"` if you wrote most of the items without a source), `status` (usually `Draft`), `updated` (the date of today), and a first entry in `changes`.
   - `platforms`: `ios`, `android`, `mac`, `web`, or more than one.
   - Each screen with its `aid`, `elements`, notes, exits (with `el`), and HTTP examples.
   - 2 to 5 example paths (`presets`): the usual path, an alternative path, an error and its correction, and a special condition. Give each example path its `given`. Together, the example paths must go to all the screens. Then each test case has a correct path.
   - The preconditions of all the scenarios in `given` at the top of the data.
   - `entries` for the entry points. Give the most important entry point an example path (`"entry"` on the example path).
   - `scope` and `security`.
   - `enter.focus` on each screen, and `focus` or `announce` on the outcomes that change the screen.
   - `initial`. Then the page opens in the middle of an example path.
   - The rule for IDs in `rules.ids`.

   For one-time codes, permission dialogs, screen states, timeouts, and entry points in the middle of a flow, obey `references/patterns.md`.
5. **Add the images and the links of the screens** if the user has them. Examples: attached screenshots, design files, or frames from a connected design tool.
   - Put the images in a `screens/` folder in the folder of the page. Make them smaller with this command: `python3 <skill>/scripts/prep_images.py screens shot1.png shot2.png --names pdp,cart`
   - Put the entries that the script writes into the `images` of each screen. Write `alt` text that tells which items the screen shows. If a screen has more than one state, add a `caption`.
   - Add `links` for the design frame, the ticket, or the API specification. Add the `links` of the flow for the PRD or the tracking plan.
   - An artifact page does not show the images from other servers. Tell the user to attach the file, or keep the URL as a link.
   - Do not show an image that you made as a screenshot of the app. You can make a design of the screen if the note below the tree tells this.
6. **Build the page:**

   ```bash
   python3 <skill>/scripts/build_page.py flow.json page.html --title "Signup Flow Tree" --heading "Signup flow tree" --intro "Walk a path to see each screen's API calls, events and writes. Tap a screen for its spec card." --note "Draft spec from the onboarding kickoff"
   ```

   Give the four texts each time. If you do not give them, the page keeps the texts of the example flow in the template.

   The script gives a list of the image files of the page. If the page must be one file, add `--embed`. Then the script puts the images into the page. Use this flag for a page that you attach to a message, or that a tool publishes as one file.
7. **Do a check of the page:** `python3 <skill>/scripts/check_flow.py page.html`
   - Correct each `ERROR`.
   - Correct the warnings about connections and labels. Move a node, make a label shorter, add rows, or put the connection around the tree.
   - Add the missing IDs, labels, and `el` fields that the script tells you about.
   - Do the check again until the script shows 0 errors and 0 warnings.
   - Do the visual check of the page:
     1. Do `python3 <skill>/scripts/shoot.py page.html shots`. If it shows a problem, find the cause. Change the data only if the data is the cause. Then examine `phone-tree.png`, `phone-1.png`, and `layout-tree.png`. Then read `all-tests.feature` and the three CSV files quickly. They show the text of the flow as the team reads it.
     2. If `shoot.py` stops with an error about `Playwright` or the browser, and the session has a browser tool, open `page.html` with that tool. Examine the tree, one card, and the `All screens` tab.
     3. If not, tell the user that the visual check uses `Playwright`. Give the commands to install it: `python3 -m pip install playwright` and `python3 -m playwright install chromium`. If the user does not want it, tell the user to open `page.html` in a browser and examine it.

     Do not install `Playwright` if the user did not tell you to install it.

     After a correction of the data, do the check with `check_flow.py` again. Do the visual check again only if the correction changed the layout of the tree or an example path.
8. **Publish the page:**
   - If the session has a tool that publishes artifacts or pages, publish `page.html` with it. Use the title of the page and a short icon word, for example "tree".
   - Include each image file that the build gave, with the same path (for example `screens/pdp.webp`).
   - If the tool has instructions, obey them.
   - If the session does not have this tool, send the file to the user, or tell the user its path. If you send the file and the page has images, build it with `--embed`.
   - Tell the user about the page in one sentence. Then tell the user which parts you wrote without a source, and how many items `open` has.

## Change a Flow Tree

1. **Get the flow tree as `current.html`.** This file keeps the version before the change. Step 4 and step 6 use it. Do not change it.
   - If the flow tree is a file, make a copy of the file with the name `current.html`.
   - If the flow tree is a published artifact, find it with the link from the user, or by its title. Get the page with the artifact tools. Save it as `current.html`. Keep the version ID that the read gives. You must give it when you publish.
2. **Get the data from the page:** `python3 <skill>/scripts/build_page.py --extract current.html > flow.json`
   - The page has the newest data. Thus, if the folder has a `flow.json` file from before, do not use that file.
   - If the page has no flow JSON (a page from before the template), write its data in `flow.json`. Then build the page from the template.
   - If the data has no `platforms`, get the platforms from the user before you add IDs or platform notes.
3. **Make only the change that the user told you to make.** Do not change the parts of the flow that the change is not about. Obey `references/data-format.md` for the new data.
   - Keep the IDs that the flow has: screen keys, screen `id` values, outcome IDs, and accessibility IDs. Example paths, links, tickets, UI tests, test tags, and dashboards use them.
   - Write a new screen or a new exit with all the items of the method. If the user did not give an item, write the best possible item, and add an item to `open`.
   - To change the name of a screen, change `name` and `short`. Do not change its key.
   - A change can make other text of the flow incorrect, for example a label that contains the name of a screen, `scope`, or a rule. Correct this text also, and tell the user.
   - If a new outcome must have different test data, add an example path for it.
   - When you remove a screen, also remove its connections and the outcomes that have it in `to`. Also remove the steps of the example paths that go through it. Then examine `initial`.
4. **Compare the two versions:** `python3 <skill>/scripts/diff_flow.py current.html flow.json`
   - Read the `BREAKING` list first.
   - If the user did not tell you to make a breaking change, remove it.
   - For each breaking change from the user, tell the user which UI tests, test tags, or dashboards must change.
   - `diff_flow.py` does not show a changed label or a changed name of a screen as a breaking change. But a UI test can examine this text, and the text of the test cases changes. Tell the user about each one.
5. **Give the flow a new version:**
   - Increase `version` (`1.3` → `1.4`).
   - Set `updated` to the date of today.
   - Put the entry from `diff_flow.py` at the top of `changes`. If a line is not easy to read, write it again.
   - Keep the "Breaking:" lines.
   - If the data has no version, start at `"1.0"`. Write an entry about the items that this change adds.
   - If the user tells you the status of the specification (for example, approved), change `status`.
6. **Build the page again with its colors and texts:** `python3 <skill>/scripts/build_page.py flow.json page.html --base current.html`
   - If the flow tree is a file, replace `page.html` with the path of that file. Then the user finds the new version in the same file.
   - If the change adds items without a source, give a new note with `--note`.
   - If the build tells you that the code of the page is not the newest code, add `--upgrade`. This flag adds the functions of the newest template. It keeps the texts and the colors of the page.
   - Then do the check with `check_flow.py`, and the visual check of step 7 of "Make a New Flow Tree".
7. **Publish the page.**
   - If the flow tree is a file, tell the user the path of the new page. Also tell the user that `current.html` is a copy of the version before the change.
   - If the flow tree is a published artifact, publish the page as a new version of the same artifact. Give its ID and the version that you read.
   - If the tool tells you to get a list of the files first, do that.
   - For a small error in the text, you can change the text of the published page. For a change to the structure, build the page again and do the check.
   - When you publish only the changed files, the artifact keeps its other image files. Thus, send only the new or changed images.
   - The build and the checker tell you about images that they cannot find in your folder. This is correct for the files that the artifact has.
8. **Tell the user about the change.** Give the new version and the lines of the list of changes. Tell the user which changes are breaking changes, and which items you wrote without a source.

## A Written Specification

If the user also tells you to write a specification as a document, use the same data. The document has these parts:

- A first paragraph with the primary path in one line.
- The version and the status.
- The platforms.
- `scope`.
- The entry points.
- A section that tells how to read the document.
- A table of the flow (`From | Step [condition] | To`), with one row for each connection.
- The rules for all the screens, with security, privacy, and the rule for IDs.
- One card for each screen: `On enter`, `Accessibility` with a table of the elements (element, ID, label, role), and `Exits`.
- The HTTP examples, in sections that the reader can close, or at the end of the document.
- The tables of the tracking plan and of the endpoints. Get them with the `Copy as CSV` buttons of the `All screens` tab.
- The list of changes.
- The items that the team must make a decision about.

Make the document with the document tool of the session. Add a link to the flow tree in the document.

## Before You Give the Page to the User

- The platforms are the platforms from the user, or `open` has an item about them.
- `check_flow.py` shows 0 errors, and no warnings about connections, labels, IDs, `el` fields, events, or the version.
- The version, `updated`, and the newest entry in `changes` agree. For a change of a flow tree, `diff_flow.py` shows no breaking change that the user did not tell you to make.
- The example paths go to all the screens (the `info` line of `check_flow.py`). Thus, the test cases have correct paths.
- Each screen tells where the focus starts. Each error outcome moves the focus or has spoken text. `check_flow.py` gives the outcomes that do not.
- `scope` and `security` have their data. Each entry point from the user is in `entries`.
- Each example path stops on the correct screen. `shoot.py` gives the last screens. Without `shoot.py`, examine the steps of each example path in the data.
- The HTTP examples contain no secrets and no data about persons. `check_flow.py` shows no warnings about secrets.
- Each image has `alt` text and shows on the page. You published each image file with the page. `shoot.py` tells you about images that do not show. Without `shoot.py`, make sure that each image file is in the folder of the page.
- The title gives the name of the flow. The note below the tree tells the correct source.
