# Platform Notes

Read the sections for the platforms of the user flow before you write `elements`, the accessibility notes, and `rules`. If the procedure is different on each platform, add `"on": ["ios"]` (or `android`, `mac`, or `web`) to the note. If a note is correct for all the platforms, do not add `on`.

## Where to Put the IDs and the Labels

| | iOS | Android | macOS | Web |
| --- | --- | --- | --- | --- |
| Accessibility ID. UI tests use it to find the element. The screen reader does not speak it. | `accessibilityIdentifier` (`UIKit`) or `.accessibilityIdentifier(_:)` (`SwiftUI`) | `Compose`: `Modifier.testTag(...)`. Set `testTagsAsResourceId = true` on the top element of the screen. Then `UI Automator` and `Appium` find the tag as a `resource-id`. `Views`: `android:id` (the `resource-id`) | `.accessibilityIdentifier(_:)` (`SwiftUI`) or `setAccessibilityIdentifier(_:)` (`AppKit`) | `data-testid`, or an `id` that does not change |
| Label. The screen reader speaks it. | `accessibilityLabel`. A text element uses its text if it has no label. | `contentDescription` for icons and images. The screen reader speaks the text of a text element. | `accessibilityLabel`: `.accessibilityLabel(_:)` (`SwiftUI`) or `setAccessibilityLabel(_:)` (`AppKit`). A text element uses its text if it has no label. | A `<label>` element, the text on the screen, or `aria-label` |
| Role | `accessibilityTraits`: `.button`, `.header`, `.selected`, `.notEnabled`, `.adjustable` | `semantics` with `Role` (`Role.Button`, `Role.RadioButton`, `Role.Switch`), and `heading()` | `SwiftUI`: `.accessibilityAddTraits(_:)` with `.isButton`, `.isHeader`, or `.isSelected`. `AppKit`: `setAccessibilityRole(_:)`. The controls of the system have their role. | The HTML element (`button`, `input type=radio`), or the `role` of `ARIA` |
| Screen reader | VoiceOver | TalkBack | VoiceOver | `NVDA`, `JAWS`, VoiceOver, and TalkBack in a browser |
| How UI tests find the element | `XCUITest`: `app.buttons["pay_submit_button"]`. `Appium`: `accessibility id`. | `Espresso` and `Compose` tests: `onNodeWithTag`. `Appium`: `id` (the `resource-id`). | `XCUITest`: `app.buttons["pay_submit_button"].click()` | `Playwright`: `getByTestId`. `Cypress`: `[data-testid=...]`. |

CAUTION: Do not put test IDs in `contentDescription` on Android. TalkBack speaks this text to the app user.

To find an Android element with `Appium`, use `testTag` or `resource-id` with the `id` of `Appium`.

## The Rule for IDs

Use one rule for IDs on all the platforms. Then one set of tests, or one set of test cases, can examine all the platforms. The default rule is `<screen>_<element>_<type>` in `snake_case`, for example `pay_submit_button`. The ID of a screen is `<screen>_screen`. If an element shows in a list many times, add the ID of its data between `{` and `}`. An example is `cart_line_{line_id}`.

An ID must not contain data of the app user or text that the app user sees. An ID must not change when the text on the screen changes. If a platform has a different rule for IDs, put the ID that all the platforms use in `aid`. Put the ID of that platform in the `ids` of the element, for example `"ids": {"android": "payButton"}`.

## iOS

- Each area that the app user can touch must be a minimum of `44×44 pt`.
- Text uses `Dynamic Type`. Do the tests with the largest text of the accessibility settings. With this text, the layout must put the text on more lines. It must not cut the text.
- On a new screen, send `.screenChanged`. Then VoiceOver starts at the title. For a status message, send `.announcement` ("Processing payment"). For a part of the screen that changes, send `.layoutChanged`.
- To move the focus (the `focus` of the specification), send `.layoutChanged` or `.screenChanged` with the element as the parameter (`UIKit`). In `SwiftUI`, use `@AccessibilityFocusState` with `.accessibilityFocused(_:)`.
- The screen reader speaks the elements in the sequence of the layout. If the sequence must be different, set `accessibilityElements` on the element that contains them (`UIKit`). In `SwiftUI`, use `.accessibilitySortPriority(_:)`. Make the sequence the same as the sequence in `elements`.
- A dialog sets `accessibilityViewIsModal = true`. Then VoiceOver stays in the dialog.
- Autofill uses `textContentType`: `.username`, `.password`, `.newPassword`, `.oneTimeCode`, `.name`, `.fullStreetAddress`, `.postalCode`, `.addressCity`.
- To go back, the app user selects the button at the top of the screen, or does a movement from the left edge. Tell if the app keeps the text that the app user typed.
- Storage on the device: keep tokens in the `Keychain`. Do not keep them in `UserDefaults`.

## Android

- Each area that the app user can touch must be a minimum of `48×48 dp`.
- Give the dimensions of the text in `sp`. Then the text changes with the text setting of the system. New Android versions can make the text up to 200% larger.
- For a status message, use a live region: `liveRegion = LiveRegionMode.Polite` in `Compose`, or `android:accessibilityLiveRegion="polite"` in `Views`.
- A title uses `semantics { heading() }`. When the screen changes, set a `paneTitle`, or the title of the `Activity`. Then TalkBack speaks the change.
- Code cannot always move the focus of TalkBack. In `Compose`, a `FocusRequester` moves the focus of the keyboard, not the focus of TalkBack. Thus, on Android, `focus` is one of these:
  - A new screen with a `paneTitle`. TalkBack starts at the top of the screen.
  - An error message near its field. A live region speaks the error.

  If an Android screen cannot do a `focus` line accurately, write this in an Android note.
- The sequence of the layout can be incorrect for the screen reader. In that condition, set the sequence with `isTraversalGroup` and `traversalIndex` (`Compose` 1.5 or a higher version). In `Views`, use `accessibilityTraversalBefore` and `accessibilityTraversalAfter`.
- A list can let the app user select one item, for example a list of colors. For this list, use `Modifier.selectableGroup()` on the element that contains the list. Use `Modifier.selectable(..., role = Role.RadioButton)` on each item.
- Autofill uses these values of `autofillHints`: `emailAddress`, `password`, `personName`, `postalAddress`, `postalCode`.
- To go back, the app user selects the button of the system, or does the movement of the system. All the screens have it. Tell the result of `Back` on each screen. This is very important during a payment.
- Storage on the device: keep tokens in a storage that uses a key of the `Keystore`. Keep the settings in `DataStore`.

## macOS

In the data, the name of this platform is `mac`.

- A screen of the flow is a window, a page of a window, a `sheet`, or a dialog. Put the ID of the screen on the element that contains the other elements. In `SwiftUI`, also set `.accessibilityElement(children: .contain)` on it. Then the other elements keep their IDs.
- The app user has a `pointer`, not a touch screen. If the flow is also for iOS or Android, refer to "Verbs for `act`" in `references/data-format.md`. If it is not, start `act` with `Click`, `Double-click`, or `Right-click`. For a command in the `menu bar`, use `Choose` ("Choose View > Refresh"). For a `keyboard shortcut`, use `Press` ("Press ⌘R").
- Each area that the app user can select with the `pointer` must be a minimum of `20×20 pt`. The default dimensions of a control are `28×28 pt`.
- macOS does not have the `Dynamic Type` of iOS. The text setting in `System Settings` changes the text of only some apps. If the app lets the app user make the text larger, write the setting or the command for it. The default text is `13 pt`, and the minimum is `10 pt`.
- The app user can change the dimensions of a window. Give the minimum dimensions of the window, and do the tests with them. Tell which parts do not show in a small window. In `SwiftUI`, use `.frame(minWidth:minHeight:)` with `.windowResizability(.contentMinSize)`.
- The cursor of VoiceOver and the focus of the keyboard are different:
  - The cursor of VoiceOver goes to all the elements, also to a title or a message.
  - The focus of the keyboard goes only to the elements that the app user can use with the keyboard.

  If `focus` is a field or a button, move the focus of the keyboard. If `focus` is a title or a message, move the cursor of VoiceOver.
- To move the focus of the keyboard, use `@FocusState` with `.focused(_:)` in `SwiftUI`. In `AppKit`, use `makeFirstResponder(_:)` of the window.
- To move the cursor of VoiceOver in `SwiftUI`, use `@AccessibilityFocusState` with `.accessibilityFocused(_:)`. In `AppKit`, the app tells VoiceOver about a change with `NSAccessibility.post(element:notification:)`. If the focus goes to an element that is not a control of the system, send `.focusedUIElementChanged`. For a part of the window that changes, send `.layoutChanged`, with the elements in `.uiElements` of `userInfo`.
- For a status message in `SwiftUI`, use `AccessibilityNotification.Announcement("Refresh completed").post()` (macOS 14 or a higher version). In `AppKit`, send `.announcementRequested` with `NSApp` as the element. Put the text in `.announcement` of `userInfo`, and its priority in `.priority`.
- The screen reader speaks the elements in the sequence of the layout. If the sequence must be different, use `.accessibilitySortPriority(_:)` in `SwiftUI`. In `AppKit`, use `setAccessibilityChildrenInNavigationOrder(_:)`. The `Tab` key must go to the controls in the same sequence.
- Make sure that the app user can do each step with only the keyboard. Do the tests with the `Keyboard navigation` setting, and then with the `Full Keyboard Access` setting.
- Each action must have a command in the `menu bar`. In `SwiftUI`, use `.commands` with `CommandMenu` or `CommandGroup`. Give a `keyboard shortcut` to the frequent commands with `.keyboardShortcut(_:modifiers:)`. Write it in the `note` of the element. Do not use a `keyboard shortcut` of the system for a different action.
- Some actions show only when the `pointer` is on an element, or only in a `context menu`. These actions must also have a command in the `menu bar`. For VoiceOver, also add `.accessibilityAction(named:_:)` to the element.
- In a `sheet` or a dialog, the `Return` key selects the default button, and the `Esc` key selects "Cancel". Tell the result of the two keys:
  - In a `sheet` of `SwiftUI`, set `.keyboardShortcut(.defaultAction)` and `.keyboardShortcut(.cancelAction)` on the two buttons.
  - In `.alert` and `.confirmationDialog`, give the role `.cancel` to "Cancel". Give the role `.destructive` to a button that removes data.
  - In `NSAlert`, the first button gets the `Return` key. A button with the title "Cancel" gets the `Esc` key.
  - Do not make a button that removes data the default button.

  When the `sheet` or the dialog closes, the focus of the keyboard must go back to the element that opened it.
- Autofill uses `.textContentType(_:)` in `SwiftUI`, and `contentType` in `AppKit`: `.username`, `.password`, `.oneTimeCode`. From macOS 14, it also has `.newPassword`, `.name`, `.fullStreetAddress`, `.postalCode`, and `.addressCity`.
- Most macOS apps do not have `Back`. To go back, the app user closes the `sheet`, uses the `Esc` key, or selects a different item in the `sidebar`. Write each of these steps as an exit ("Press Esc", "Click “Cancel”"). If the exit opens a different screen, also give its connection, because the checker ignores only the movements with `Back`. Use `Back` only if the window has a button to go back.
- The app user can close the window (`⌘W`) or stop the app (`⌘Q`) during a step. Tell the result if a request is not completed. Tell if the app keeps the text that the app user typed.
- Storage on the device: keep tokens and passwords in the `Keychain`. Keep the settings in `UserDefaults` (`@AppStorage` in `SwiftUI`). Do not keep tokens or passwords in `UserDefaults`.
- An app in the `Mac App Store` must use the `App Sandbox`. With the `App Sandbox`, the app can use only its folder and the items that its `entitlements` give:
  - `com.apple.security.network.client` lets the app send API requests.
  - `com.apple.security.files.user-selected.read-write` lets the app read and change the files that the app user selects.

  A program that the app starts has the same limits. Tell in `security` if the app uses the `App Sandbox`, and give its `entitlements`.
- `XCUITest` uses `click()`, `doubleClick()`, `rightClick()`, and `hover()` on an element. For a `keyboard shortcut`, use `app.typeKey("r", modifierFlags: .command)`. For a command in the `menu bar`, use `app.menuBars.menuItems["Refresh"].click()`.

## Web

- Each area that the app user can select must be a minimum of `24×24 CSS px` (`WCAG 2.2 AA`). For a touch screen, `44×44` is better.
- The page must operate correctly when the browser shows the text at 200%. At a width of `320 CSS px`, the page must not be wider than the screen.
- For a status message, use `role="status"` (`polite`). For an error, use a summary of the errors that gets the focus, or use `role="alert"`.
- Each step changes `document.title` and moves the focus to the `<h1>` element. Use the HTML elements for titles (`<h1>` to `<h6>`) and for the areas of the page (`<main>`, `<nav>`).
- To move the focus, use `element.focus()`. On an element that is not a control, for example a title or a summary of errors, also set `tabindex="-1"`.
- The screen reader speaks the elements in the sequence of the `DOM`. Do not change the sequence on the screen with CSS (`order`, `row-reverse`). Do not use a `tabindex` that is more than 0.
- In a `<form>`, show a label for each field. Use these `autocomplete` values: `email`, `current-password`, `new-password`, `name`, `street-address`, `postal-code`, `country`, `one-time-code`.
- A dialog uses `<dialog>` with `showModal()`, or `aria-modal="true"` with code that keeps the focus in the dialog. When the dialog closes, it moves the focus back to the element that opened it.
- To go back, the app user selects the button of the browser. Use `history.pushState` for each step. Then `Back` goes to the step before. Do not send a payment again after `Back`, or after the app user opens the page again.
- Storage on the device: keep sessions in cookies with `Secure` and `HttpOnly`. Do not keep tokens or data about the app user in `localStorage`.
