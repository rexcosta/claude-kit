---
name: flow-tree
description: Use when the user tells you to make, change, "extend", "version", or correct a flow tree. A flow tree is an HTML page that shows a user flow for iOS, Android, macOS, or the web as a tree of screens. It gives the API requests, events, accessibility IDs, and Gherkin test cases of each screen. Use it when the user tells you to "map", "spec", "document", or "visualize" a "user flow", "screen flow", "journey", or "funnel". Examples are "checkout", "signup", "onboarding", and "booking" flows, flows that must be "interactive" or "like a skill tree", and the events or endpoints of each screen. Use it also when the user does not write "flow tree".
---

# Flow Tree

A flow tree is one HTML page that contains all its data. It shows the specification of a user flow as a skill tree. PMs, developers, the test team, and the analytics team read the same page:

- The tree shows the connections between the screens.
- The card of each screen gives its specification.
- When the reader goes along a path, the page shows the API requests, the events, and the saved data of each step. It also shows the accessibility IDs that UI tests use to find the elements.

All the specification is in one JSON section in the page. The template gives the layout and the functions of the page. Thus, to make or change a flow tree, you write data. You do not write code.

## The Parts of the Page

- **The header line** at the top of the page: the title, the status of the flow (for example `Draft`), the platform buttons, and the `ⓘ` button. On a phone, the platform buttons are on a line below the title.
- **The `ⓘ` panel.** The `ⓘ` button opens a panel with a line of text about the page, the version line, and the layout buttons. The version line gives the version, the status, the date of the last change, and a `What changed` link to the list of changes. The `Esc` key closes the panel. A tap on a different part of the page also closes it.
- **The tree.** Each screen is a node with an icon. In the vertical tree, the primary path goes from the top to the bottom, and the `detour` screens are on the right. In the horizontal tree, the primary path goes from the left to the right, and the `detour` screens are below it. A connection back to a screen before, to correct an error, has a different color (for example `sold out → cart`). The page shows the path that the reader goes along in a different color. A small arrow shows the screens that have entry points.
- **The card of a screen** (tap a node):
  - `Ways in`: the deep links, the notifications, or the saved sessions that open this screen. Each one has a `Walk from here` button.
  - `On enter`: the API request that loads the screen, and the event that the screen sends.
  - `Accessibility`: where the focus starts, and the text that the screen reader speaks when the screen opens. Then each element in the sequence of the screen reader, with a number. Each element has its accessibility ID, the label that the screen reader speaks, and its role. Then the notes for the selected platform. The card also shows if the operating system shows the screen, for example a permission dialog.
  - `Exits`: all the exits, as step [condition] on an element → API request → one outcome for each response code. Each outcome tells the next screen, the event, the saved data, the spoken text, and the movement of the focus.
- **The platform buttons.** If the flow is for more than one platform (iOS, Android, macOS, web), the header line has a button for each platform. A platform button changes the names of the ID fields (`accessibilityIdentifier`, `testTag` or `resource-id`, `data-testid`), the IDs of each platform, and the notes for each platform.
- **The layout buttons.** The `ⓘ` panel has six layout buttons. `Tree only` is the default: the tree fills the window. In the other layouts, the tree is adjacent to the text (`Left`, `Right`, `Top`, or `Bottom`), or the page shows only the text (`Text only`). In `Tree only`, `Top`, and `Bottom`, the tree is horizontal. The page does not keep the selected layout: each time that the page opens, it shows `Tree only`. On a phone, the page has no layout buttons, and the vertical tree is above the text.
- **The card in `Tree only`.** When the reader points at a node, a dialog near the node shows its card. If the reader taps the node, the dialog stays open and also shows the `Journey` tab and the `All screens` tab. The `Esc` key closes the dialog. A tap on a different part of the page also closes it.
- **The outcomes of a connection in `Tree only`.** When the reader points at a connection and stops there, a dialog near it shows each outcome along the connection, with these items:
  - The step of the app user, and the accessibility ID of the element.
  - The API request and the response code.
  - The events, the saved data, the spoken text, and the movement of the focus.
  - The example paths that include the outcome.

  Two opposite connections have one dialog. If the reader taps the connection, the dialog stays open. The names of the two screens in the dialog open their cards.
- **The HTTP examples.** An API request can have example requests (`path` and `query` parameters, headers, and a body) and a response body for each status code. The page does not show them at the start. The reader opens them one at a time, or with a `Show HTTP details` button.
- **Images and links of the screens.** A card can show screenshots or designs of the screen and its states (empty, error, and other states). The reader taps an image to make it larger. The card can also have links to the design frame, the ticket, or the API specification. When the reader goes along a path, the image of the screen is near the selections. Thus, the reader sees the app one screen at a time.
- **The `Journey` tab.** This tab shows these items:
  - The screen of the reader, and the selections from it.
  - Buttons to start from a different entry point.
  - A list of all the steps, with the IDs of the elements and the HTTP examples.
  - The numbers of steps, API requests, events, and saved items.
  - The `Undo`, `Start over`, and `Copy as test case` buttons. `Copy as test case` gives a Gherkin scenario for the selected platform. The scenario has the preconditions of the path and the IDs of the screens and of the elements. It has one `Then` or `And` line for each result.
- **The `All screens` tab.** This tab shows these items:
  - The links of the flow.
  - `scope`: the parts that the flow includes, and the parts that it does not include.
  - The entry points.
  - The test cases: how many outcomes the example paths include, and the `Copy all test cases` button. This button gives one scenario for each example path, and one scenario for each other outcome, with the outcome ID as a tag.
  - The rules for all the screens: the movement between the screens and the errors, security and privacy, accessibility, and the rule for IDs.
  - Tables of the accessibility IDs, the tracking plan (events, properties, the app or the server, and where they occur), and the endpoints (each response code). Each table has a `Copy as CSV` button.
  - The list of changes.
  - The items that the team must make a decision about.
- **The example path buttons.** Each button does all the steps of a scenario again, also for a scenario that starts from an entry point. The page opens in the middle of an example path. Thus, the page shows a path when it opens.

  After a click on a button, the screens and the connections that the path did not go to are dim. They stay dim until the reader goes off the path, starts again, or starts from an entry point. A dim screen is bright while the reader points at it, while it has the focus, or while its card is open. In the first view, no screen is dim.

## The Files of This Skill

- `assets/flow-tree-template.html`: the page, with an example flow for iOS, Android, and the web in its JSON section. Change the data. Do not change the code of the page.
- `assets/examples/signup-flow.json`: a second example, only for the web. It has 3 columns, a connection that goes around a screen, and a connection around the tree.
- `references/data-format.md`: all the fields of the flow JSON, with a short example. Read it before you write data.
- `references/platforms.md`: where to put the accessibility IDs and the labels on iOS, Android, macOS, and the web. It also gives the rules of each platform for touch areas, text dimensions, spoken text, the focus, and the sequence of the screen reader. It also gives the rules for the `pointer` and the keyboard, autofill, `Back`, and storage on the device. Read the sections for the platforms of the flow.
- `references/patterns.md`: how to write one-time codes, permission dialogs, screen states, timeouts, and entry points in the middle of a flow. Each part has a JSON example. If the flow has one of these parts, read its section.
- `scripts/build_page.py`: puts a flow JSON into the template, or into a page that you made before. Its flags for the texts of the page:
  - `--title`: the title of the browser tab.
  - `--heading`: the title on the page.
  - `--intro`: the line of text at the top of the `ⓘ` panel.
  - `--note`: the note about the source.

  Its other flags:
  - `--extract` gets the JSON from a page.
  - `--embed` puts the images into the page, for a page that is one file.
  - `--upgrade` puts a page that you made before on the newest code of the template. It keeps the texts and the colors of the page.
- `scripts/check_flow.py`: examines the data. It finds these errors:
  - Links that do not go to a screen, and the same ID on two items.
  - Example paths that the page cannot do.
  - Missing accessibility IDs and labels.
  - Exits on elements that are not on the screen.
  - Example requests that do not agree with their endpoint.
  - Example values that can be secrets or data about a person.
  - Events with different properties in different locations.
  - API requests with no error outcome.
  - A `focus` on an element that is not on the screen.
  - Entry points that do not open a screen.
  - A missing version, or a version that does not agree with the list of changes.
  - Connections that go across nodes or labels at the width of a phone and at the width of a computer.
  - Connections that go across nodes in the horizontal tree.

  Its `info` lines tell how many outcomes the example paths include, and which screens no example path goes to. Do this check before you publish the page.
- `scripts/diff_flow.py`: compares two versions of a flow (pages or JSON). It gives the breaking changes first: changed or removed accessibility IDs, outcome IDs, screen keys, events, and event properties. Then it gives the other changes and a possible entry for `changes`. Use it for each change of a flow tree.
- `scripts/prep_images.py`: makes screenshots and design files into small `WebP` files. It writes the `images` entries for the flow JSON. It uses `Pillow`.
- `scripts/shoot.py`: an optional check of the page in a browser. It uses `Playwright`. It does these steps:
  - It makes screenshots.
  - It does all the example paths, opens all the cards, selects each platform, and opens the HTTP examples.
  - It examines the version line, the test cases, and the tables.
  - It selects each layout.
  - In `Tree only`, it points at each node and at each connection, and it examines the dialog.
  - It tells you about script errors and images that do not show.

  Examine `phone-tree.png`, the screenshots `phone-1.png`, `phone-2.png`, and the subsequent files, and `phone-all-screens.png`. Also examine `layout-tree.png`, which shows the page as it opens on a computer, and `layout-popup.png`, which shows a card in the dialog. Then examine `layout-line-popup.png`, which shows the outcomes of a connection in the dialog. The script also saves the test cases in `all-tests.feature` and the tables as CSV files.

In the commands below, `<skill>` is the folder of this skill (the `Base directory` that shows when the skill loads). You cannot always write in this folder. Thus, write `flow.json`, `page.html`, and the images in the folder in which you work.

## The Method for the Specification

The page is only as good as its specification. The method gives the same items for each screen, in the same fields. Thus, a missing item shows as an empty field. The test team does not find it during the tests.

- **`On enter`:** the API request that loads the screen, and the event that the screen sends.
- **Accessibility, as elements:**
  - Give an accessibility ID, a label, and a role to each element that the app user uses. Also give them to each element that a test examines. The label is the text that VoiceOver, TalkBack, or a different screen reader speaks.
  - The screen also gets an ID. The IDs are for tests, and the screen reader does not speak them. The labels are for persons.
  - Put the parts of a label that change between `{` and `}` ("Pay {total}").
  - Put the elements in the sequence of the screen reader.
  - Tell where the focus starts when the screen opens (`enter.focus`). For each outcome that changes the screen, tell where the focus goes or which text the screen reader speaks. Usually, an error gets the focus, and a change of status gets spoken text.
  - Add the notes that are only for this screen, for example about autofill and dialogs. If the procedure is different on each platform, add the platform to the note.
  - Put the rules for all the screens one time in `rules.a11y`.
- **Entry points:** the usual start, and all the other entry points: deep links, notifications, a saved session that continues, and links in emails. For each entry point, tell these items:
  - The screen that it opens.
  - The condition in which it occurs.
  - The result if the item of the link is not available.
  - The event that records it.
- **Exits:** all the exits of the screen. An exit has the step of the app user (`act`) and the element (`el`). It also has the condition that must be correct (`cond`), and the API request that it sends. Each possible response is an outcome. An outcome has the next screen: a different screen, out of the flow, or the same screen. It also has the event, and the saved data with its location (the database, the device, the payment provider, or a different location).
- **HTTP examples:** for each API request, give an example request (`path` and `query` parameters, headers, and body) and an example response body for each status code. Use example values that the app can have. For secrets, use text between `<` and `>` (`<session token>`). Give only the fields that are important for the screen. If you wrote a request or a response without a source, add an item to `open`.
- **Errors are also outcomes:** `4xx` responses, timeouts, errors in the typed data that the app finds before the API request, and `Back`. Most errors and missing events of an app are in these outcomes. Give each API request a minimum of one error outcome. This is not necessary if a row in `rules.nav` is applicable to network errors and `5xx` for all the API requests.
- **`scope` and `security`:** the parts that the flow includes, and the parts that the team does not include in it. Also the rules for security and privacy that the screens do not show:
  - Where each platform keeps the tokens.
  - The data that must not go into logs or analytics.
  - `Idempotency-Key` headers and rate limits.
  - The time after which codes and links are expired.
- **Images and links:** give a screenshot or a design of the screen and of its important states, for example the empty state. Then the reader knows which screen the card is about. Add links to the other information (the design frame, the ticket, the API specification, the tracking plan). Do not write that information again in the page.
- **Preconditions:** each example path tells the conditions that must be correct before it starts, with test data ("the user is signed in as ana@example.com", "Trail shoe size 42 is in stock"). Put the preconditions of all the scenarios in `given` at the top of the data, for example the test system. They become the `Given` lines of the test cases.
- **Versions:** the specification has a version, a status, and a list of changes with dates. Thus, the readers know which version of the specification they use for the work and for the tests. They also know which items changed since the last time that they read it.
- **Names:**
  - A screen ID is a short code of the flow and a number (`CHK-01`). Tickets, designs, and the names of tests use these IDs.
  - The accessibility IDs use one rule for all the flow. The default rule is `<screen>_<element>_<type>` in `snake_case`, the same on all the platforms (`pay_submit_button`).
  - An event name is `object_action` in `snake_case`, with the other properties between `{` and `}` (`checkout_started {value}`). An event always has the same properties. If the app does not always send a property, put `?` at the end of it.
  - Put the properties that all the events send one time in `rules.analytics`.

If the documents of the user do not give an item, write the best possible item. Then add an item to `open` about it. One item in `open` can be about many parts of the flow. Thus, the team makes a decision about it, and does not find the problem during the work.

If you wrote items without a source, tell this in the note below the tree (for example "Draft spec, open questions in All screens"). You can write an endpoint, a body, an ID, or an event without a source. Do not show it as an item that the team agreed to.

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

   If the information gives only the primary items, write the other items, and tell this in `open`. After you get the platforms, you can speak to the user about the flow one more time. Do this only if you do not know the structure of the flow.
3. **Make a plan of the layout** in some lines. Write the screens of the primary path, the `detour` screens, and the connections that go up. Refer to "Layout Rules".
4. **Write `flow.json`.** Obey `references/data-format.md`:
   - `version` (`"1.0"`, or `"0.1"` if the specification has many missing items), `status` (usually `Draft`), `updated` (the date of today), and a first entry in `changes`.
   - `platforms`: `ios`, `android`, `mac`, `web`, or more than one.
   - Each screen with its `aid`, `elements`, notes, exits (with `el`), and HTTP examples.
   - 2 to 5 example paths (`presets`): the usual path, an alternative path, an error and its correction, and a special condition. Give each example path its `given`. Together, the example paths must go to all the screens. Then each test case has a correct path.
   - The preconditions of all the scenarios in `given` at the top of the data.
   - `entries` for the entry points. Give the most important entry point an example path (`"entry"` on the example path).
   - `scope` and `security`.
   - `enter.focus` on each screen, and `focus` or `announce` on the outcomes that change the screen.
   - `initial`. Then the page opens in the middle of an example path.
   - The rule for IDs in `rules.ids`.

   For one-time codes, permission dialogs, screen states, and timeouts, obey `references/patterns.md`.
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

   The script gives a list of the image files of the page. If the page must be one file, add `--embed`. Then the script puts the images into the page. Use this flag for a page that you attach to a message, or that a tool publishes as one file.
7. **Do a check of the page:** `python3 <skill>/scripts/check_flow.py page.html`
   - Correct each `ERROR`.
   - Correct the warnings about connections and labels. Move a node, make a label shorter, add rows, or put the connection around the tree.
   - Add the missing IDs, labels, and `el` fields that the script tells you about.
   - Do the check again until the script shows 0 errors and 0 warnings.
   - Do the visual check of the page one time:
     1. Do `python3 <skill>/scripts/shoot.py page.html shots`. If it operates, examine `phone-tree.png`, `phone-1.png`, `phone-all-screens.png`, and `layout-tree.png`. Then read `all-tests.feature` quickly.
     2. If `shoot.py` stops with an error about `Playwright` or the browser, and the session has a browser tool, open `page.html` with that tool. Examine the tree, one card, and the `All screens` tab.
     3. If not, tell the user that the visual check uses `Playwright`. Give the commands to install it: `python3 -m pip install playwright` and `python3 -m playwright install chromium`. If the user does not want it, tell the user to open `page.html` in a browser and examine it.

     Do not install `Playwright` if the user did not tell you to install it.
8. **Publish the page:**
   - If the session has a tool that publishes artifacts or pages, publish `page.html` with it. Use the title of the page and a short icon word, for example "tree".
   - Include each image file that the build gave, with the same path (for example `screens/pdp.webp`).
   - If the tool has instructions, obey them.
   - If the session does not have this tool, send the file. Build it with `--embed`.
   - Tell the user about the page in one sentence.

## Change a Flow Tree

1. **Find the flow tree.** Use the link from the user, or find it by its title in the artifacts of the user.
2. **Get the published page** with the artifact tools. Save it as `current.html`. Keep the version ID that the read gives. You must give it when you publish.
3. **Get the data from the page:** `python3 <skill>/scripts/build_page.py --extract current.html > flow.json`
   - If the page has no flow JSON (a page from before the template), write its data in `flow.json`. Then build the page from the template.
   - If the data has no `platforms`, get the platforms from the user before you add IDs or platform notes.
4. **Make only the change that the user told you to make.**
   - Keep the IDs that the flow has: screen keys, screen `id` values, outcome IDs, and accessibility IDs. Example paths, links, tickets, UI tests, test tags, and dashboards use them.
   - To change the name of a screen, change `name` and `short`. Do not change its key.
   - When you remove a screen, also remove its connections and the outcomes that have it in `to`. Also remove the steps of the example paths that go through it. Then examine `initial`.
5. **Compare the two versions:** `python3 <skill>/scripts/diff_flow.py current.html flow.json`
   - Read the `BREAKING` list first.
   - If the user did not tell you to make a breaking change, remove it.
   - For each breaking change from the user, tell the user which UI tests, test tags, or dashboards must change.
6. **Give the flow a new version:**
   - Increase `version` (`1.3` → `1.4`).
   - Set `updated` to the date of today.
   - Put the entry from `diff_flow.py` at the top of `changes`. If a line is not easy to read, write it again.
   - Keep the "Breaking:" lines.
   - If the data has no version, start at `"1.0"`. Write an entry about the items that this change adds.
   - If the user tells you the status of the specification (for example, approved), change `status`.
7. **Build the page again with its colors and texts:** `python3 <skill>/scripts/build_page.py flow.json page.html --base current.html`
   - If the build tells you that the code of the page is not the newest code, add `--upgrade`. This flag adds the functions of the newest template. It keeps the texts and the colors of the page.
   - Then do the check with `check_flow.py`, and the visual check of step 7 of "Make a New Flow Tree".
8. **Publish the page as a new version of the same artifact.** Give its ID and the version that you read.
   - If the tool tells you to get a list of the files first, do that.
   - For a small error in the text, you can change the text of the published page. For a change to the structure, build the page again and do the check.
   - When you publish only the changed files, the artifact keeps its other image files. Thus, send only the new or changed images.
   - The build and the checker tell you about images that they cannot find in your folder. This is correct for the files that the artifact has.
9. **Tell the user about the change** in one or two lines. Give the new version and the lines of the list of changes. Tell the user which changes are breaking changes.

## Layout Rules

- **Columns:** `col` 0 is the primary path. `col` 1 (and `col` 2, if necessary) contains the `detour` screens on the right. Use a maximum of 2 columns, because the layout on a phone has more space with 2 columns. Use 3 columns only if the flow must have them.
- **Rows:** the screens of the primary path are on rows without decimals (0, 1, 2, and the subsequent rows). A `detour` screen between the rows N and N+1 is on the row N + 0.5. Then its connections stay almost horizontal, and they do not go across the labels below each node.
- **Connections:** `[from, to, kind]`. `m` is the primary path, `d` is a `detour`, and `r` is back to a screen before, to correct an error.
  - If a connection goes up in a column, or across a node in the same column, the page automatically puts it around the tree. It uses the side nearer to the column: the left side for `col` 0, and the right side for `col` 1 and `col` 2. In a tree with one column, it uses the right side.
  - For a long connection across the tree, add `"left"` or `"right"` as the last item. Then the page puts it around the tree.
  - The page shows two connections between the same screens in opposite directions as two parallel connections.
- Give a connection for each important movement. Usually, a movement with `Back` does not have a connection. The path operates without a connection.
- **Labels:** use a maximum of approximately 12 characters for `short` (10 characters in a tree with 3 columns), and 8 characters for `id`.
- **The horizontal tree:** on a computer, the page opens with this tree. The page makes it from the same `col`, `row`, and `edges`. Thus, you do not write other data for it. Its rows go from the left to the right, and its columns go from the top to the bottom. A connection with `"left"` goes above the tree, and a connection with `"right"` goes below it.
- `check_flow.py` makes the layout of the page at the width of a phone and at the width of a computer. It tells you which connection goes across which label. Use the result of the script.
- `check_flow.py` also makes the horizontal tree. If a connection goes across a label of this tree, the script shows an `info` line. If you can correct this with a small change and no new warning, correct it. If not, ignore the line, because the label stays easy to read.

## How to Write the Text

- Use short and accurate words. `cond` is the condition that must be correct. `note` tells the text that the app user sees ("Shows “Email or password is wrong”"). `save` tells the data that the app writes, and the location ("the order (DB)").
- Put code between two `` ` `` characters. Then the page shows it as code. In the JSON text, use the characters `“ ” ’`. Then the text has no `"` characters, which JSON must have as `\"`.
- Accessibility:
  - Give an ID and a label to each element that the app user can use. Do not give them to images that give no information.
  - A label tells the function of a control in the words of the app user. It includes the item of the control ("Remove {product}, size {size}"). It does not include the ID.
  - On Android, put the test IDs in `testTag` or `resource-id`. Do not put them in `contentDescription`, because TalkBack speaks it.
  - Write accurate notes (autofill, `accessibilityTraits`, dialogs). Do not write general `WCAG` rules. Do not write again the text of `focus` and `announce`.
  - If the procedure is different on each platform, add `on` to the note.
  - In `announce`, write the same words as the text on the screen.
- The `alt` text of an image tells which items the screen shows and its state. Do not write "screenshot". The label of a link tells where the link goes ("Figma: payment frame", "PROJ-142", "Payments API reference").
- Start each `act` with a verb from the list in `references/data-format.md` (`Tap`, `Click`, `Type`, `Select`, `Swipe`, `Open`, and the other verbs). If the flow is only for macOS, use `Click`, not `Tap`. The test cases change the form of the verb ("the user types the code"). For a step that the app user does not do, the test cases put "the" before it ("Bank approves" becomes "the bank approves").
- Write the preconditions (`given`) as short text with example data. Do not use the data of a person. The page adds `Given` and `And`.
- For an event that the server sends, write `"evBy": "server"`. Then the test cases write "the server sends …". If one outcome sends an event of the app and an event of the server, write `ev` as a list. Refer to "A List of Events" in `references/data-format.md`. Also tell where an event must not occur, for example on a `goal` page that the app user can load again.
- For a screen that the operating system shows (a permission dialog, or the dialog that sends an item to a different app), write `"system": true`. This screen has no IDs from the team.
- Make sure that the note below the tree is correct. Tell the source of the specification, or tell that it is an example or a draft.

## Frequent Parts of a User Flow

`references/patterns.md` gives more information and a JSON example for each part:

- **One-time codes:** a send step with the same response for all the emails, one code field, and an outcome for each response (correct, incorrect, expired, too many tries). Also a button for a new code that operates again after some seconds, autofill for each platform, and the limits in `security`.
- **Permission dialogs of the system:** your screen first, then the dialog of the system as a `detour` with `"system": true` and an outcome for each selection. Also an outcome for a permission that the app user did not give before, with a button that opens `Settings` (`System Settings` on macOS). Also the rules of each platform.
- **Screen states:** the states of one screen, with an image for each state and a "Try again" exit. They are not different screens.
- **Timeouts:** a `Timeout` outcome on each request that writes data. An `Idempotency-Key`, and a check of the status before the app sends again a request that must not occur two times. The app sends a request again automatically only if the request reads data.
- **Entry points in the middle of a flow:** the result if the app user did not log in. Also the result if the data of the link is not available, and an example path from the most important entry point.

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
