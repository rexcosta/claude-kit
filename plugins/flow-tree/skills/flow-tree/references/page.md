# The Parts of the Page

This file gives each part of the page of a flow tree and its function. The template makes these parts from the data. You do not write them.

If the user tells you about a part of the page, read this file. Read it also before you tell the user how to use the page.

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
