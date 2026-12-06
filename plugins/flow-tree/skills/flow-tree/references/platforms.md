# Platform Notes

Read the sections for the platforms of the user flow before you write `elements`, the accessibility notes, and `rules`. If the procedure is different on each platform, add `"on": ["ios"]` (or `android`, or `web`) to the note. If a note is correct for all the platforms, do not add `on`.

## Where to Put the IDs and the Labels

| | iOS | Android | Web |
| --- | --- | --- | --- |
| Accessibility ID. UI tests use it to find the element. The screen reader does not speak it. | `accessibilityIdentifier` (`UIKit`) or `.accessibilityIdentifier(_:)` (`SwiftUI`) | `Compose`: `Modifier.testTag(...)`. Set `testTagsAsResourceId = true` on the top element of the screen. Then `UI Automator` and `Appium` find the tag as a `resource-id`. `Views`: `android:id` (the `resource-id`) | `data-testid`, or an `id` that does not change |
| Label. The screen reader speaks it. | `accessibilityLabel`. A text element uses its text if it has no label. | `contentDescription` for icons and images. The screen reader speaks the text of a text element. | A `<label>` element, the text on the screen, or `aria-label` |
| Role | `accessibilityTraits`: `.button`, `.header`, `.selected`, `.notEnabled`, `.adjustable` | `semantics` with `Role` (`Role.Button`, `Role.RadioButton`, `Role.Switch`), and `heading()` | The HTML element (`button`, `input type=radio`), or the `role` of `ARIA` |
| Screen reader | VoiceOver | TalkBack | `NVDA`, `JAWS`, VoiceOver, and TalkBack in a browser |
| How UI tests find the element | `XCUITest`: `app.buttons["pay_submit_button"]`. `Appium`: `accessibility id`. | `Espresso` and `Compose` tests: `onNodeWithTag`. `Appium`: `id` (the `resource-id`). | `Playwright`: `getByTestId`. `Cypress`: `[data-testid=...]`. |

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
