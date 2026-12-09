# The Data Format of a Flow

The page reads one JSON object from `<script type="application/json" id="flow">`. `scripts/build_page.py` writes this object into the page. `scripts/check_flow.py` examines it.

## Contents

- The Fields of the JSON Object
- Screen
- Exit, with the verbs for `act`
- Outcome, with a list of events
- Accessibility
- Entry Points
- Focus and Spoken Text
- `scope` and `security`
- HTTP Examples
- Versions and the List of Changes
- Test Cases
- Tables That the Page Makes
- Layout
- Connections (`edges`)
- Images and Links
- Text
- A Short Example

## The Fields of the JSON Object

| Field | Necessary | Information |
| --- | --- | --- |
| `version` | Yes | The version of the specification, as text (`"1.0"`, `"1.4"`). The page shows it in the `ⓘ` panel. Increase it for each change that you publish. Refer to "Versions and the List of Changes". |
| `status` | No | The status of the specification, for example `Draft`, `In review`, `Approved`, or `Built`. The page shows it adjacent to the title and in the version line. |
| `updated` | No | The date of the last change, `YYYY-MM-DD`. |
| `changes` | If you give `version` | The list of changes, with the newest change first: `[{"version": "1.1", "date": "2026-12-05", "items": ["…"]}]`. `diff_flow.py` gives a possible entry for each version. |
| `given` | No | The preconditions of all the test scenarios, for example the test system or a flag: `["the payment provider is in test mode"]`. They become the `Background` of the test cases that the page writes. |
| `start` | Yes | The key of the screen on which a path starts. |
| `screens` | Yes | An object with one screen for each key. A key is short, in lowercase, and does not change (`pay`, `ship`). |
| `edges` | Yes | The connections that the tree shows: `[from, to, kind]`, `[from, to, kind, "left"]`, or `[from, to, kind, "right"]`. |
| `platforms` | Yes | The platforms of the user flow, in the sequence of the platform buttons: `"ios"`, `"android"`, `"mac"` (macOS), `"web"`, or more than one. Get them from the user. If the user does not give them and you select them, tell this to the user. |
| `presets` | No | The example paths. The page shows them as buttons: `{"label": "Sold out", "full": "Item sells out at payment", "given": ["the user is signed in as ana@example.com"], "steps": [outcome ids]}`. `given` gives the preconditions and the test data of the scenario. `"entry": "push-cart"` starts the path at an entry point, not at `start`. Refer to "Test Cases". |
| `initial` | No | `{"preset": 1, "steps": 5}` opens the page after the first 5 steps of example path 1. To do all the steps of the example path, do not give `steps`. |
| `rules` | No | `{"nav": [[situation, what happens], ...], "a11y": [notes], "ids": "the ID convention", "analytics": "..."}` for the `All screens` tab. |
| `open` | No | The items that the team must make a decision about. The page shows them at the end of the `All screens` tab. |
| `links` | No | The links for all the flow, for example the PRD, the tracking plan, the design file, or the API specification. The page shows them at the top of the `All screens` tab. |
| `entries` | No | The other entry points, not `start`: deep links, notifications, saved sessions, and links in emails. Refer to "Entry Points". |
| `scope` | No | `{"in": [...], "out": [...]}`: the parts that the user flow includes, and the parts that the team does not include in it. The page shows them first in the `All screens` tab. |
| `security` | No | The rules for security and privacy, for example where the app keeps each item. Other examples: the data that must not go into logs or analytics, tokens, rate limits, and requests that must not occur two times. Each rule is text, or `{"text": …, "on": [platforms]}`. |

## Screen

| Field | Necessary | Information |
| --- | --- | --- |
| `id` | Yes | The ID that persons read on all the parts of the page. It is a short code of the flow and a number, with a maximum of approximately 8 characters (`CHK-02`). Use one code for all the flow, or one code for each area of the flow (`CART-01`, `CHK-01`). |
| `name` | Yes | The full name, for the cards and for the list of steps in the `Journey` tab (`Sign in or continue as guest`). |
| `short` | Yes | The label below the node, with a maximum of approximately 12 characters (`Sign in`). The checker shows a warning for more than 14 characters. |
| `icon` | Yes | One of these: `tag cart user box card shield check home search list form mail lock bell gear chat calendar upload star pin alert phone`. For a different value, the page shows a small mark, not an icon. |
| `kind` | Yes | `main` (on the primary path), `detour` (a screen that the app user does not always open), or `goal` (the end of the flow). |
| `system` | No | `true` for a screen that the operating system shows, for example a permission dialog, or the dialog that sends an item to a different app. This screen has no `aid` and no `elements`. Its `enter` has only the event that the app sends when the dialog shows. Its card tells that tests use the tools for the dialogs of the system. Do not use `system` for a screen of a different company, for example the `3-D Secure` dialog of a bank. Give that screen the IDs of the part of your app that contains it. |
| `col` | Yes | `0` is the primary path. `1` or `2` is a column for `detour` screens on the right. |
| `row` | Yes | The position from the top to the bottom. Use `0`, `1`, `2`, and the other numbers without decimals for the screens of the primary path. Use `N + 0.5` for a `detour` screen between the rows `N` and `N + 1`. |
| `aid` | Yes | The accessibility ID of the screen (`pay_screen`). Tests use it to make sure that the app user is on the correct screen. |
| `intro` | No | One line below the title of the card, for a screen that must have more information ("The PSP opens this when..."). |
| `images` | No | Screenshots or designs: `[{"src": "screens/cart.webp", "alt": "…", "caption": "Empty"}]`. Refer to "Images and Links". |
| `links` | No | `[{"label": "Figma: cart frame", "url": "https://…"}]`. The page shows them as buttons below the title of the card. |
| `enter` | Yes | `{"api": "GET /cart", "note": "Lines and prices", "ev": "cart_viewed {item_count}", "warn": "…", "req": {…}, "res": {…}, "code": "200"}`. Only `ev` is necessary. If the screen does not send a request to the API of the team, do not give `api`. `warn` shows a note in a different color, for an error that is easy to make, for example "don't fire X here". `req`, `res`, and `code` (default `200`) are the HTTP example of the request that loads the screen. `evBy: "server"` shows that the server sends the event. `focus` and `announce` tell where the focus of the screen reader starts, and which text it speaks when the screen opens. Refer to "Focus and Spoken Text". |
| `elements` | Yes | The elements that the app user uses, or that tests examine. Give each element its accessibility ID. Put the elements in the sequence in which the screen reader speaks them. The card gives a number to each element. Refer to "Accessibility". |
| `a11y` | Yes | The accessibility notes of the screen: text, or `{"text": "…", "on": ["ios"]}` if the note is only for some platforms. Put the notes for all the screens in `rules.a11y`. |
| `exits` | Yes | All the exits of the screen. A `goal` screen can have no exits. |
| `extra` | No | A note at the end of the card, for example about the empty state. |

## Exit

| Field | Necessary | Information |
| --- | --- | --- |
| `act` | Yes | The step that the app user (or the system) does. Start a step of the app user with a verb from "Verbs for `act`". The test cases change the form of the verb ("Type the code" becomes "the user types the code"). Use `Back` to go back (most macOS apps do not have `Back`: refer to `platforms.md`). For a different first word, the test cases put "the" before it. This is correct for a step of the system (`Bank approves` becomes "the bank approves"). The checker shows a warning if a step on an element starts with a different word. |
| `el` | If the step is on an element | The `aid` of the element of the step (`pay_submit_button`). The page shows it on the card, in the `Journey` tab, and in the test cases. Do not give it for `Back` and for the steps of the system. |
| `cond` | No | The condition that must be correct before the step can occur. The page shows it as `[cond]`. |
| `api` | No | The API request that the step sends (`POST /checkouts/{id}/payment`). |
| `apinote` | No | A short note after the API request (`with an idempotency key`). |
| `req` | No | An example request: `{"path": {…}, "query": {…}, "headers": {…}, "body": {…}}`. Refer to "HTTP Examples". |
| `out` | Yes | One outcome for each possible result. |

### Verbs for `act`

Start the `act` of a step of the app user with one of these verbs:

```text
Tap, Double-tap, Long-press, Press, Type, Enter, Paste, Clear, Select, Choose, Pick,
Toggle, Check, Uncheck, Swipe, Scroll, Drag, Pull, Open, Close, Change, Submit, Scan,
Upload, Copy, Share, Allow, Deny, Dismiss, Refresh, Wait, Go, Click, Double-click,
Right-click, Follow, Launch, Reopen, Return, Resume, Receive, Visit
```

The last seven verbs are for the `act` of an entry point ("Reopen the app after leaving checkout").

If the flow is only for macOS, use `Click`, `Double-click`, and `Right-click`, not `Tap`, `Double-tap`, and `Long-press`. For a `keyboard shortcut`, use `Press` ("Press ⌘R").

All the platforms of the flow have the same `act`. If the flow is for macOS and also for iOS or Android, use `Select` ("Select “Refresh”"). This verb is correct for a touch screen and for a `pointer`. An exit does not have `on`. Thus, put a `keyboard shortcut` of macOS in the `note` of its element, not in an exit. If an exit occurs only on one platform, write the platform in its `cond` ("Android only").

If the flow is only for the web, use `Select`, `Click`, or `Tap`. Use the same verb in all the flow.

## Outcome

| Field | Necessary | Information |
| --- | --- | --- |
| `id` | Yes | An ID that only this outcome has in the flow, and that does not change (`pay-402`). The example paths use these IDs. |
| `code` | If the exit has `api` | The response code, or `Timeout`. The page shows `2xx` codes and the other codes in different colors. |
| `cond` | No | A condition that the app knows only after the API request (`signed in` or `not signed in`). |
| `to` | No | The key of the screen that the outcome opens. If the app user stays on the screen, do not give `to`. |
| `end` | No | The text for the exit from the flow (`Home`). Give `end` or `to`, not the two. The path stops there. |
| `note` | No | The text that the app user sees, or the result ("Shows “Choose a size”. No API call."). |
| `ev` | No | The event that the app sends, as `name {prop, prop: value}`. Each time that an event shows, write the same properties. If the app does not always send a property, put `?` at the end of it (`attempts_left?`). The page makes the tracking plan from these events. The checker tells you if an event has different properties in different locations (refer also to "A List of Events"). |
| `evBy` | No | `"server"` if the server sends the event, not the app (default `"app"`). Then the test cases write "the server sends …". Do not write "sent by the server" in `ev`. In a list, each text item has this sender. |
| `save` | No | The data that the step writes, and the location ("the order (DB) and empties the cart (DB)"). The page puts "Saves" before it. |
| `res` | No | An example response body for this code. If the response has no body (`204`), do not give `res`. |
| `focus` | No | The location of the focus of the screen reader after this outcome. It is the ID of an element on the screen after the outcome, or some words ("the next line, or the cart heading if none are left"). |
| `announce` | No | The text that the screen reader speaks ("Added to cart, {count} items"). |

### A List of Events

If one outcome sends more than one event, write `ev` as a list. Each item is the text of an event, or an object with `ev` and `evBy`:

```json
"ev": ["password_reset_requested", {"ev": "password_reset_email_sent", "evBy": "server"}]
```

- A text item has the sender of its object: its `evBy`, or `app`.
- An object item has its `evBy`. If it has no `evBy`, it has the sender of its object.
- The list is also correct in `enter` and in each item of `entries`.
- Each event gets its line on the card, in the list of steps, and in the test cases. The tracking plan gives each event of `enter` and of the outcomes.

## Accessibility

Each item in the `elements` of a screen:

| Field | Necessary | Information |
| --- | --- | --- |
| `aid` | Yes | The accessibility ID: one word without spaces, that does not change, and that has no data of the app user (`pay_submit_button`, `cart_line_{line_id}`). |
| `name` | Yes | The name of the element, for the persons who read the specification ("Pay button"). |
| `label` | If the app user can use the element | The text that the screen reader speaks. Put the parts that change between `{` and `}` ("Pay {total}"). |
| `role` | Yes | One of these: `button link text field checkbox radio switch slider tab image heading text list container dialog alert progress other`. |
| `note` | No | Other information: the states, a label that changes, or a field of a different company. |
| `ids` | No | The ID on one platform, if it is different from `aid`: `{"android": "payButton"}`. |

The card tells the developer where to put the ID and the label on the selected platform (refer to `references/platforms.md`). If an exit occurs on an element, write the element in `el`. The checker shows a warning for an exit with `Tap`, `Click`, `Double-click`, or `Right-click` that has no `el`.

## Entry Points

`entries` gives the other entry points of the user flow. The page shows each entry point in these locations:

- A small arrow on the node of its screen.
- The `Ways in` list on the card and in the `All screens` tab.
- A `Walk from here` button.

Each entry point also gets a test scenario.

| Field | Necessary | Information |
| --- | --- | --- |
| `id` | Yes | An ID that does not change (`cart-push`). The example paths and the test tags (`@entry-cart-push`) use it. |
| `label` | Yes | A short name for the buttons and for the list of steps ("Cart reminder"). |
| `kind` | Yes | `deep link`, `push notification`, `saved session`, `email link`, `widget`, `QR code`, or a different type. |
| `to` | Yes | The key of the screen that it opens. |
| `act` | No | The step of the app user. Start it with a verb, as in the `act` of an exit ("Tap the cart reminder notification"). The page makes the test step from it. |
| `url` | No | The link, or the data of the notification (`https://shop.example.com/p/{id}`, `shop://cart`). |
| `cond` | No | The condition in which it occurs ("push allowed, cart untouched for 24 hours"). |
| `note` | No | The result when the app user gets to the screen. Also tell the result if the item of the link is not available. |
| `ev`, `evBy` | No | The event that records how the app user came to the screen (`push_opened {campaign: cart_reminder}`). |
| `on` | No | The platforms that have it (`["ios", "android"]` for notifications that are only on phones). If all the platforms have it, do not give `on`. |

An entry point can open a `goal` screen, for example a saved session that opens the last screen of the flow.

If one link opens different screens in different conditions, write one entry point for each condition. Give these entry points the same `url` and a different `cond`.

## Focus and Spoken Text

The screen reader must know where to go and which items changed. The test team must know the correct result.

- Put the elements in the sequence in which the screen reader speaks them. The card gives a number to each element. Thus, it is easy to see an incorrect sequence.
- `enter.focus` tells where the focus starts when the screen opens. Usually, this is the title of the screen or a dialog. `enter.announce` is for more text that the screen reader speaks when the screen opens. Use it only if this text is not the element with the focus.
- On an error outcome, usually set `focus` (on the summary of the errors, or on the field). On a change of status that does not move the focus, set `announce` ("Added to cart, {count} items", "Checking your payment").
- `focus` is the ID of an element on the screen where the app user is at the end. The checker examines this ID. If the location changes with the conditions, `focus` can be some words.
- `platforms.md` tells how each platform moves the focus and speaks text. If a platform cannot move the focus accurately, add a note for that platform on the screen.
- The test cases make lines from these fields, for example "VoiceOver announces “Choose a size”" and "focus moves to the error summary (ship_error_summary)".

## `scope` and `security`

- `scope.in` and `scope.out` are short lines. Put the requests of the team that the flow does not include in `scope.out`. Then no person thinks that the flow includes them ("Saved cards, Apple Pay and Google Pay").
- `security` gives the rules that the screens do not show:
  - Where each platform keeps the tokens.
  - The data that must not go into logs or analytics.
  - The API requests that must have an `Idempotency-Key`.
  - The rate limits, and the message that the app user sees at a rate limit.
  - The time after which codes and links are expired.

  If a line is only for some platforms, add `on` to it.

## HTTP Examples

- `req` contains `path` (the values for the `{placeholders}` of the endpoint), `query`, `headers`, and `body`. The page shows only the parts that you give. The checker compares `path` with the `{placeholders}` of the endpoint.
- `res` is on each outcome, and on `enter` for the request that loads the screen. Thus, each status code can show its body.
- Use example values (`ana@example.com`, `chk_8f2a`). For secrets, use text between `<` and `>` (`<session token>`, `<password>`). The checker examines each value of each request and response. It shows a warning for these values:
  - A value that can be a secret:
    - A password, a token, an `OTP`, or an API key that is not between `<` and `>`.
    - A `JWT`.
    - The start of a known type of key.
    - A `Bearer` token.
  - A card number.
  - An email that is not on `example.com`.
- Give only the fields that are important for the screen. Put long bodies in the API specification, and add a link to it on the card.
- The page does not show this data until a person opens it. Thus, the cards stay easy to read for persons who are not developers.

## Versions and the List of Changes

- `version` is text. For each change that you publish, increase the last number (`1.3` → `1.4`). For a large change, or for a version with many breaking changes, you can increase the first number (`2.0`).
- `updated` is the date of the newest change. The newest entry in `changes` has the same version as `version`.
- Each item in `changes` is one line. It must give all the information without the output of `diff_flow.py` ("CHK-02: new outcome Tap “Use a gift card”."). Start an item about a breaking change with "Breaking:".
- A breaking change causes errors in the work of the team:
  - A changed or removed accessibility ID causes errors in UI tests.
  - A changed or removed outcome ID causes errors in example paths, test tags, and links.
  - A changed screen key causes errors in paths and links.
  - A removed event, or a removed property of an event, causes errors in dashboards.
- `scripts/diff_flow.py old new` gives all the changes, with the breaking changes first. It also writes a possible entry with the next version and the date of today.
- The page shows "Version 1.4 · Draft · Updated 5 Dec 2026 · What changed" in the `ⓘ` panel. It shows the full list of changes in the `All screens` tab.

## Test Cases

The page writes the test cases in Gherkin from the data. You write only the preconditions.

- **`Copy as test case`** (in the `Journey` tab) gives the path that the person went along as one scenario for the selected platform.
- **`Copy all test cases`** (in the `All screens` tab) gives a `.feature` file with these parts:
  - A `Background` from `given` in "The Fields of the JSON Object".
  - One scenario for each example path. Its tags are `@example` and the ID of its last outcome.
  - One scenario for each entry point that no example path starts from. Its tag is `@entry-<id>`.
  - One scenario for each other outcome. Its tag is the ID of the outcome, for example `@pay-402`.

  Each of these scenarios goes to its screen along the shortest start of an example path. It also uses the `given` of that example path. If no example path goes to a screen, the scenario uses the shortest path through the tree. This path does not always include the steps that prepare the test, for example the step that adds an item. Thus, give each screen an example path that goes to it. The checker gives the screens that have no example path.
- Write each `given` as short text with test data: "the user is signed in as ana@example.com", "Trail shoe size 42 is in stock". Do not write `Given` or `And`, because the page adds them. Do not put `.` at the end.
- The steps:
  - `When` is the `act`, with the ID of the element and the `[conditions]`.
  - The `Then` and `And` lines give these items:
    - The result of the API request.
    - Each sentence of the `note`.
    - The event.
    - The saved data.
    - The spoken text.
    - The next screen, and the data that it loads.
    - The location of the focus.
  - A path from an entry point starts with the `act` of the entry point.
  - The page makes one line from each sentence of a `note`. A sentence stops at a `.` and a space before an uppercase character. Thus, start each sentence with an uppercase character, not with code. Put the `.` after the `”` character.
  - If a sentence starts with a verb of the app ("Shows…", "Sends…", "Saves…"), the test case writes "it shows…". The page knows approximately 100 of these verbs. For a different verb, write the subject ("The app registers the device").
  - When a path goes to a screen again, the test case gives the `enter` lines of that screen again. If the app does not load the screen again, for example behind a dialog, tell this in `enter.warn`.

## Tables That the Page Makes

The `All screens` tab also makes these tables from the data of the screens. Each table has a `Copy as CSV` button:

- **Tracking plan:** each event, its properties with their values (and `optional` for `?`), the app or the server that sends it, and each location where it occurs. The table does not include the events of `entries`. Thus, give these events also in `rules.analytics`.
- **Endpoints:** each API request with each response code of the specification, the result, and the screens that send it. If a code is not in this table, the specification does not give a procedure for that response.
- **Accessibility IDs:** the ID of each screen and of each element for the selected platform, with its label and its role.

## Layout

The fields `col` and `row` of each screen and the `edges` list give the layout of the tree.

- **Columns:** `col` 0 is the primary path. `col` 1 (and `col` 2, if necessary) contains the `detour` screens on the right. Use a maximum of 2 columns, because the layout on a phone has more space with 2 columns. Use 3 columns only if the flow must have them.
- **Rows:** the screens of the primary path are on rows without decimals (0, 1, 2, and the subsequent rows). A `detour` screen between the rows N and N+1 is on the row N + 0.5. Then its connections stay almost horizontal, and they do not go across the labels below each node.
- **Labels:** use a maximum of approximately 12 characters for `short` (10 characters in a tree with 3 columns), and 8 characters for `id`. The checker shows a warning for a `short` of more than 14 characters.
- **The horizontal tree:** on a computer, the page opens with this tree. The page makes it from the same `col`, `row`, and `edges`. Thus, you do not write other data for it. Its rows go from the left to the right, and its columns go from the top to the bottom.
- **The checker:** `check_flow.py` makes the layout of the page at the width of a phone and at the width of a computer. It tells you which connection goes across which node or label. Use the result of the script.
- `check_flow.py` also makes the horizontal tree. If a connection goes across a label of this tree, the script shows an `info` line. If you can correct this with a small change and no new warning, correct it. If not, ignore the line, because the label stays easy to read.

## Connections (`edges`)

`[from, to, kind]` shows a connection from one screen to a different screen. The types are:

- `m`: the primary path.
- `d`: a `detour`.
- `r`: back to a screen before, to correct an error, for example `sold out → cart`.

The page shows the types in different colors.

- If a connection goes up in a column, or across a node in the same column, the page automatically puts it around the tree. It uses the side nearer to the column: the left side for `col` 0, and the right side for `col` 1 and `col` 2. In a tree with one column, it uses the right side.
- To put a different connection around the tree, add `"left"` or `"right"` as the last item. Do this for a long connection that goes across the middle of the tree.
- The layouts `Top`, `Bottom`, and `Tree only` show a horizontal tree. In this tree, the left side becomes the top, and the right side becomes the bottom. Thus, a connection with `"left"` goes above the tree, and a connection with `"right"` goes below it.
- The page shows two opposite connections (`a → b` and `b → a`) as two parallel connections.
- In `Tree only`, when the reader points at a connection, the page shows the outcomes that go along it. These are the outcomes of the first screen that have the second screen in `to`. Thus, you do not write other data for them. If no outcome goes along a connection, the dialog tells this.
- Give a connection for each important movement of an outcome. A movement with `Back` usually does not have a connection, because the path operates without it. The checker gives the movements that have no connection.

## Images and Links

- `src` is a path from the folder of the page (`screens/cart.webp`), or a `data:image/…` value. Publish these files with the page, with the same paths. `build_page.py` gives a list of them. `--embed` puts them into the page, for a page that is one file.
- An artifact page does not show images from other servers. Thus, it does not show an `https://` image. Tell the user to attach the file, or put the URL in `links`.
- Use `WebP`, `PNG`, `JPEG`, or `GIF` files. `prep_images.py` changes other formats (for example `HEIC` screenshots) and makes all the images smaller. Try to keep each image much smaller than `300 KB`.
- `alt` is the text for the users of screen readers. Tell which items the screen shows, and its state ("Empty cart with a Continue shopping button"). Do not write "screenshot".
- `caption` is a short name of the state below the image (`Default`, `Empty`, `Declined`). Use it if a screen has more than one image.
- The `label` of a link tells where the link goes ("Figma: payment frame", "PROJ-142", "Payments API reference").
- The `url` of a link must be a full `https://` URL. `mailto:` links and app links do not open in many browsers and apps.

## Text

- The page shows text between two `` ` `` characters as code: "re-checks `GET /checkouts/{id}`". It does not show code in `act`, `cond`, `end`, `announce`, `label`, and `name`. Do not use the `` ` `` character in these fields.
- In the text, use the characters `“ ” ’`. Do not use `"`, because JSON must have `\"` for it.
- The text must not contain `</script`.

## A Short Example

```json
{
  "version": "1.0", "status": "Draft", "updated": "2026-05-12",
  "changes": [{"version": "1.0", "date": "2026-05-12", "items": ["First version."]}],
  "given": ["the booking API is in test mode"],
  "entries": [
    {
      "id": "slots-link", "kind": "deep link", "label": "Booking link", "act": "Open a booking link",
      "url": "https://book.example.com/slots?date={date}", "to": "list",
      "note": "Opens the slots for that date. A past date opens today.", "ev": "deep_link_opened {path}"
    }
  ],
  "scope": {
    "in": ["Booking one free slot and paying for it"],
    "out": ["Changing or cancelling a booking", "Booking for someone else"]
  },
  "security": ["Holds and payments need the user’s session. Card details go only to the payment provider."],
  "start": "list", "platforms": ["ios", "android"],
  "screens": {
    "list": {
      "id": "BK-01", "name": "Available slots", "short": "Slots", "icon": "calendar", "kind": "main", "col": 0, "row": 0,
      "aid": "list_screen",
      "enter": {
        "api": "GET /slots", "ev": "slots_viewed {date, count}", "req": {"query": {"date": "2026-05-14"}},
        "res": {"slots": [{"slot_id": "sl_0930", "time": "09:30", "price": {"amount": 3500, "currency": "EUR"}}]}
      },
      "elements": [{"aid": "list_slot_{slot_id}", "name": "Slot, one per time", "label": "{time}, {price}", "role": "button"}],
      "a11y": [
        "Each slot's label includes the time and the price.",
        {
          "text": "Group the slots with a `heading()` per morning and afternoon so TalkBack users can jump between them.",
          "on": ["android"]
        }
      ],
      "exits": [
        {
          "act": "Tap a slot", "el": "list_slot_{slot_id}", "api": "POST /holds",
          "req": {"body": {"slot_id": "sl_0930"}},
          "out": [
            {
              "id": "list-hold", "code": "201", "to": "pay", "ev": "slot_held {slot_id}",
              "save": "a 10-minute hold (DB)", "res": {"hold_id": "hd_42", "expires_in": 600}
            },
            {
              "id": "list-gone", "code": "409", "note": "Shows “Just taken, pick another”",
              "ev": "slot_hold_failed {reason}", "res": {"error": "slot_taken"},
              "announce": "Just taken, pick another"
            }
          ]
        }
      ]
    },
    "pay": {
      "id": "BK-02", "name": "Pay for booking", "short": "Pay", "icon": "card", "kind": "main", "col": 0, "row": 1,
      "aid": "pay_screen", "enter": {"ev": "booking_payment_viewed {slot_id}", "focus": "pay_countdown_text"},
      "elements": [
        {
          "aid": "pay_countdown_text", "name": "Hold countdown", "label": "{minutes} minutes left to pay",
          "role": "text"
        },
        {"aid": "pay_submit_button", "name": "Pay button", "label": "Pay {price}", "role": "button"}
      ],
      "a11y": [
        {
          "text": "Announce the countdown at 5 minutes and 1 minute left with `.announcement`, not every second.",
          "on": ["ios"]
        },
        {
          "text": "Announce the countdown at 5 minutes and 1 minute left with a polite live region, not every second.",
          "on": ["android"]
        }
      ],
      "exits": [
        {
          "act": "Tap “Pay”", "el": "pay_submit_button", "cond": "card valid", "api": "POST /bookings",
          "req": {
            "headers": {"Idempotency-Key": "<uuid v4>"},
            "body": {"hold_id": "hd_42", "payment_token": "<token from the PSP>"}
          },
          "out": [
            {
              "id": "pay-ok", "code": "201", "to": "done", "ev": "booking_completed {booking_id, value}",
              "evBy": "server", "save": "the booking (DB)", "res": {"booking_id": "bk_1207"}
            },
            {
              "id": "pay-expired", "code": "410", "to": "list", "note": "Hold expired: back to the slots",
              "ev": "slot_hold_expired", "res": {"error": "hold_expired"},
              "announce": "Your hold expired. Pick a slot again."
            }
          ]
        }
      ]
    },
    "done": {
      "id": "BK-03", "name": "Booking confirmed", "short": "Confirmed", "icon": "check", "kind": "goal", "col": 0,
      "row": 2, "aid": "done_screen",
      "enter": {
        "api": "GET /bookings/{id}", "ev": "booking_confirmation_viewed", "req": {"path": {"id": "bk_1207"}},
        "focus": "done_title_text"
      },
      "elements": [
        {
          "aid": "done_title_text", "name": "Confirmation title", "label": "Booked for {date} at {time}",
          "role": "heading"
        },
        {"aid": "done_calendar_button", "name": "Add to calendar button", "label": "Add to calendar", "role": "button"}
      ],
      "a11y": [],
      "exits": [
        {
          "act": "Tap “Add to calendar”", "el": "done_calendar_button",
          "out": [{"id": "done-cal", "end": "Device calendar, outside this flow"}]
        }
      ]
    }
  },
  "edges": [["list", "pay", "m"], ["pay", "done", "m"], ["pay", "list", "r"]],
  "presets": [
    {
      "label": "Booked", "full": "User books a free slot",
      "given": ["the user is signed in as ana@example.com", "the 09:30 slot on 14 May is free"],
      "steps": ["list-hold", "pay-ok"]
    },
    {
      "label": "Hold expired", "full": "Hold runs out during payment",
      "given": ["the user is signed in as ana@example.com", "holds expire after 1 minute"],
      "steps": ["list-hold", "pay-expired"]
    }
  ],
  "initial": {"preset": 0, "steps": 1},
  "rules": {
    "a11y": ["Every screen change moves screen-reader focus to the title."],
    "ids": "IDs follow `<screen>_<element>_<type>` in snake_case, the same on iOS and Android.",
    "analytics": "Every event also sends `user_id` and `platform`."
  },
  "open": ["How long is a hold: 10 minutes or 15?"]
}
```

`assets/examples/signup-flow.json` shows a larger flow, only for the web. It has 3 columns, a connection that goes around a screen on the left side, two opposite connections, and a connection with `"right"`. The example flow in the template is for iOS, Android, and the web. It has no images.
