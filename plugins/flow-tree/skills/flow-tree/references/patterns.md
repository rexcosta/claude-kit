# Frequent Parts of a User Flow

This file tells how to write the parts that occur in many user flows. For each part, it tells which screens, exits, and outcomes to add. It also tells which events, accessibility notes, and security rules to write. Each part has a JSON example at the end. Change the example for your user flow. If a platform has a different procedure, refer to `platforms.md`.

## Contents

- One-time codes
- Permission dialogs of the system
- Screen states
- Timeouts
- Entry points in the middle of a flow

## One-Time Codes

Use a one-time code for these tasks:

- To log in.
- To set a new password.
- To make sure that a phone number or an email is correct.
- Before a task that has a risk.

Write the code in these parts of the flow:


- **Send the code.** The step before the code screen sends a request to the endpoint that sends the code. The response is `202`, and the app user goes to the code screen. Or the response is `429` (too many codes), and the app user stays on the screen. The screen tells when the app user can try again. To log in and to set a new password, the response and the message are the same for all the emails. Thus, a person cannot use the screen to find who has an account.
- **The code screen.** Use one code field. Do not use one field for each character of the code. Many fields are not easy for screen readers, for autofill, and for the `Paste` command. Add a "Send a new code" button. After each new code, the app user must wait some seconds before the button operates again. Also add a button to change the email or the phone number.
- **Examine the code.** Use one exit with an outcome for each response:
  - The code is correct (`200`).
  - The code is incorrect, and the app user can try again (`400` or `401`).
  - The code is expired (`410`).
  - The app user tried too many times (`429`).

  Each error outcome keeps the app user on the screen. Put the `focus` on the field or on the message. Add an `announce` that tells how many more times the app user can try.
- **Autofill.** iOS and macOS use `textContentType` `.oneTimeCode`. Android uses the `SMS Retriever API` or the `SMS User Consent API`, and the `smsOTPCode` value of `autofillHints`. On the web, use `autocomplete="one-time-code"` with `inputmode="numeric"`. On Android, `Chrome` also has the `WebOTP API`. Put a line such as `@shop.example.com #123456` at the end of the SMS. Then iOS and `Chrome` show the code only on that domain.
- **Events.** Use one event for all the errors of the code, with the cause: `otp_failed {reason, attempts_left?}`. Then the tracking plan stays short.
- **Security rules.** Write these rules in `security`:
  - The time after which a code is expired.
  - A code operates only one time.
  - The maximum number of times that the app user can try a code, and can get a new code.
  - Codes must not show in logs, analytics, or crash reports.

```json
{
  "code": {"id": "OTP-01", "name": "Enter the code", "short": "Code", "icon": "lock", "kind": "main", "col": 0, "row": 2, "aid": "code_screen",
    "enter": {"ev": "otp_screen_viewed", "focus": "code_title_text"},
    "elements": [
      {"aid": "code_title_text", "name": "Heading", "label": "Enter the 6-digit code we sent to {masked_email}", "role": "heading"},
      {"aid": "code_field", "name": "Code field", "label": "6-digit code", "role": "text field"},
      {"aid": "code_error_text", "name": "Error message", "label": "{error}", "role": "alert"},
      {"aid": "code_verify_button", "name": "Verify button", "label": "Verify", "role": "button"},
      {"aid": "code_resend_button", "name": "Resend button", "label": "Send a new code", "role": "button", "note": "Disabled for 30 seconds after each send. The label counts down."}
    ],
    "exits": [
      {"act": "Tap “Verify”", "el": "code_verify_button", "api": "POST /otp/verify", "out": [
        {"id": "code-ok", "code": "200", "to": "newpw", "ev": "otp_verified"},
        {"id": "code-wrong", "code": "400", "cond": "tries left", "note": "Shows “Wrong code. {n} tries left.”", "ev": "otp_failed {reason: wrong, attempts_left?}", "focus": "code_field", "announce": "Wrong code. {n} tries left."},
        {"id": "code-expired", "code": "410", "note": "Shows “This code has expired” next to Send a new code.", "ev": "otp_failed {reason: expired}", "focus": "code_resend_button"},
        {"id": "code-locked", "code": "429", "note": "Too many tries: shows “Try again in 15 minutes.”", "ev": "otp_failed {reason: too_many}", "focus": "code_error_text"}
      ]},
      {"act": "Tap “Send a new code”", "el": "code_resend_button", "api": "POST /otp", "out": [
        {"id": "code-resent", "code": "202", "ev": "otp_requested {channel}", "announce": "We sent a new code"},
        {"id": "code-resend-429", "code": "429", "note": "Too many codes: says when they can ask again.", "focus": "code_error_text"}
      ]}
    ]
  },
  "security": [
    "Codes have 6 digits, expire after 10 minutes and work once.",
    "5 wrong tries lock the code. After that, only a new code works.",
    "At most 5 codes per hour per account and per IP address.",
    "The send step answers the same way whether or not the account exists.",
    "Codes never appear in logs, analytics or crash reports."
  ]
}
```

`attempts_left?` has `?` at the end, because only an incorrect code sends it.

## Permission Dialogs of the System

These dialogs get the permission of the app user, for example for `notifications`, `camera`, `location`, `photos`, `contacts`, or `Bluetooth`. The operating system shows the dialog. But the selection of the app user changes the flow, thus the dialog is in the tree.

- **Show your screen first.** Before the dialog of the system, show a screen of the app that tells how the app uses the permission. Give it the buttons "Allow" and "Not now". After "Not now", the app can show this screen again at a different time. After "Don't Allow" in the dialog of the system, it is not easy to change this decision.
- **The dialog of the system is a `detour` node** (`"kind": "detour"`, `"system": true`). It has an outcome for each selection:
  - The app user gives the permission.
  - The app user does not give the permission.
  - The other selections of the platform, for example "Allow Once" for the location, or `provisional` notifications on iOS.
- **The dialog of the system shows only one time.** Thus, the exit that opens it has two outcomes:
  - `[not asked yet]` goes to the dialog.
  - `[denied before]` tells how to give the permission in `Settings` (`System Settings` on macOS). A button opens the page of the app in `Settings`, or the page of the permission in `System Settings`.
- **The dialog of the system has no IDs.** The app cannot put IDs on it. Thus, it has no `aid` and no `elements`, and its exits have no `el`. `"system": true` tells this to the checker. UI tests on iOS and macOS select a button of the dialog with `addUIInterruptionMonitor` of `XCUITest`. UI tests on Android use `UI Automator`. `Appium` has `autoGrantPermissions` (Android) and `autoAcceptAlerts` (iOS).
- **Write these rules of the platforms in the notes of the screen:**
  - iOS shows the dialog one time for each permission. After "Don't Allow", only `Settings` can change the permission. Most permissions must have their text in `Info.plist`, for example `NSCameraUsageDescription`. The dialog shows this text, thus write it in the specification. The dialog for notifications has no text from the app. Notifications can be `provisional`: iOS shows them without a sound, and with no dialog.
  - Android 13 and higher versions use `POST_NOTIFICATIONS` for the permission for notifications. Versions before Android 13 give the permission without a dialog. Thus, do not show your screen on these versions. After the app user does not give the permission two times, Android does not show the dialog again. Thus, use `shouldShowRequestPermissionRationale`, and show a button that opens `Settings`. For the location, the dialog gives "Approximate" or "Precise", and "Only this time".
  - For most permissions, macOS also shows the dialog one time, with the text from `Info.plist`. After "Don't Allow", only `System Settings` can change the permission. Most of the permissions are in `Privacy & Security`. The permission for notifications is in `Notifications`. macOS shows the request for notifications as a notification, not as a dialog. The app user can ignore it, thus add an outcome for no selection. Some permissions have no dialog that gives them, for example `Full Disk Access`. For these permissions, tell the app user which setting to change in `System Settings`.
  - On the web, show the request of the browser only after the app user selects a control. Some browsers stop a request that shows without a selection, or do not show it. The `camera` and the `microphone` must have `HTTPS`. The `Permissions API` tells if the permission is `granted`, `denied`, or `prompt` (the browser did not show the request before).
- **Events.** Use one event with the same properties for all the selections: `permission_answered {permission, prompt, result}`. The value of `prompt` is `own` or `system`.

```json
{
  "notif": {"id": "NTF-01", "name": "Turn on notifications", "short": "Notify", "icon": "bell", "kind": "main", "col": 0, "row": 3, "aid": "notif_screen",
    "enter": {"ev": "notification_ask_viewed", "focus": "notif_title_text"},
    "elements": [
      {"aid": "notif_title_text", "name": "Heading", "label": "Get told when your order ships", "role": "heading"},
      {"aid": "notif_allow_button", "name": "Turn on button", "label": "Turn on notifications", "role": "button"},
      {"aid": "notif_later_button", "name": "Not now button", "label": "Not now", "role": "button"}
    ],
    "exits": [
      {"act": "Tap “Turn on notifications”", "el": "notif_allow_button", "out": [
        {"id": "ntf-ask", "cond": "not asked yet", "to": "notif-os"},
        {"id": "ntf-settings", "cond": "denied before", "note": "Opens this app’s page in Settings.", "ev": "permission_settings_opened {permission: notifications}"}
      ]},
      {"act": "Tap “Not now”", "el": "notif_later_button", "out": [
        {"id": "ntf-later", "to": "home", "ev": "permission_answered {permission: notifications, prompt: own, result: later}"}
      ]}
    ]
  },
  "notif-os": {"id": "NTF-02", "name": "System dialog: notifications", "short": "System", "icon": "shield", "kind": "detour", "system": true, "col": 1, "row": 3.5,
    "enter": {"ev": "permission_prompted {permission: notifications}"},
    "intro": "Shown by the operating system, not by the app. The app cannot change the text of this dialog.",
    "exits": [
      {"act": "Allow", "api": "POST /devices", "out": [
        {"id": "os-allow", "code": "201", "to": "home", "note": "Registers the device for push.", "ev": "permission_answered {permission: notifications, prompt: system, result: granted}", "save": "Push token, on the server"},
        {"id": "os-allow-5xx", "code": "5xx", "to": "home", "note": "Registration is retried on the next launch. The user sees nothing.", "ev": "permission_answered {permission: notifications, prompt: system, result: granted}"}
      ]},
      {"act": "Deny", "out": [
        {"id": "os-deny", "to": "home", "ev": "permission_answered {permission: notifications, prompt: system, result: denied}"}
      ]}
    ]
  }
}
```

## Screen States

A screen has different states: while its data loads, when it has no data, and after an error. These are states of one screen. They are not different screens.

- **Images:** give one image for each state, with a `caption` such as "Default", "Loading", "Empty", or "Couldn't load".
- **`enter.note`:** tell which data loads, and which items the screen shows while the data loads ("Skeleton rows until `GET /cart` answers").
- **The app sends the event of the screen when the data shows on the screen,** not when the request starts. Write this in the note.
- **"Couldn't load":** add an exit for "Try again", with its outcomes. For the other errors, one row in `rules.nav` is sufficient for network errors and `5xx` on all the API requests. The checker accepts that row for an API request that has no error outcome.
- **Empty:** tell which outcome causes the empty state ("Removing the last line shows the empty state"). Give an image for this state.
- **Accessibility:** a spinner has a label ("Loading cart"). Screen readers must not speak a skeleton. If the data loads slowly and the app user waits, speak a message when the data is available.

```json
{
  "enter": {"api": "GET /cart", "ev": "cart_viewed {item_count, value}", "focus": "cart_title_text",
    "note": "Skeleton rows until it answers. `cart_viewed` fires once the lines show."},
  "images": [
    {"src": "screens/cart.webp", "alt": "Cart with one line and the Checkout button", "caption": "Default"},
    {"src": "screens/cart-loading.webp", "alt": "Cart with grey skeleton rows", "caption": "Loading"},
    {"src": "screens/cart-empty.webp", "alt": "Empty cart with Continue shopping", "caption": "Empty"},
    {"src": "screens/cart-error.webp", "alt": "Message that the cart couldn’t load, with Try again", "caption": "Couldn’t load"}
  ],
  "exits": [
    {"act": "Tap “Try again”", "el": "cart_retry_button", "api": "GET /cart", "out": [
      {"id": "cart-retry-ok", "code": "200", "announce": "Cart loaded"},
      {"id": "cart-retry-5xx", "code": "5xx", "note": "The error stays, and the button is ready again.", "focus": "cart_retry_button"}
    ]}
  ]
}
```

## Timeouts

- **Give each request that writes data and can have a timeout an outcome with `"code": "Timeout"`.** Tell which message the app user sees, and if it is safe to try again. Put the timeout of the app in `apinote` ("Times out after 20 s.").
- **A request that must not occur two times sends an `Idempotency-Key` header.** An example is a payment. Put the header in `req.headers`. After a timeout, the app gets the status before it shows "Try again". When the app sends the request again, it uses the same key. Write this in the note of the outcome and in `security`.
- **The app sends a request again automatically only if the request reads data.** Increase the time between the tries, for example 1, 2, and 4 seconds. Then show the error. For a request that writes data, the app user tries again. The app tries again automatically only if the request has the same result when it occurs two times.
- **No connection:** add one row in `rules.nav` ("No connection: banner, typed data kept, retries when back online"). If the result is different on a screen, add an outcome with `"code": "Offline"`.
- **Events:** use the error event of the other errors, with `reason: timeout`.
- **Accessibility:** speak the states in which the app user must wait ("Checking your payment"). If a button is disabled, always tell the cause.

```json
{"act": "Tap “Pay”", "el": "pay_submit_button", "api": "POST /checkouts/{id}/payment", "apinote": "Times out after 20 s.",
  "req": {"path": {"id": "chk_123"}, "headers": {"Idempotency-Key": "<one key per checkout, reused on retry>"}, "body": {"payment_token": "<token from the payment provider>"}},
  "out": [
    {"id": "pay-201", "code": "201", "to": "conf", "ev": "order_completed {order_id, value, currency}", "evBy": "server"},
    {"id": "pay-time", "code": "Timeout", "note": "Shows “Checking your payment…” and calls `GET /checkouts/{id}` before allowing a retry with the same key.", "announce": "Checking your payment", "ev": "payment_failed {reason: timeout}"}
  ]}
```

## Entry Points in the Middle of a Flow

A deep link, a notification, or a saved session can open a screen in the middle of the flow (`entries` in the data). For each entry point, write these items:

- **The app user did not log in:** tell where the app user goes. Also tell if the app user comes back to the same screen after the app user logs in. Usually, this is a row in `rules.nav`.
- **The data is not available:** tell the result when the data of the link is not available, for example an expired checkout. Write a row in `rules.nav` ("Deep link into checkout with no open checkout: CART-01"), or write it in the `note` of the entry point.
- **Platforms:** on iOS and macOS, a universal link opens the app only if these conditions are correct:
  - The app is installed.
  - The domain has the file that connects it to the app (`apple-app-site-association`).

  On Android, an app link operates the same with `assetlinks.json`. If not, the link opens the web page. Notifications are only in the apps. Thus, add `on` to them with the app platforms of the flow (`["ios", "android", "mac"]`). Tell the result for the app users on the web. On macOS, an icon in the `menu bar` or a file that the app user opens can also be an entry point.
- **Events:** send an event that tells how the app user came to the screen (`deep_link_opened {path}`, `push_opened {campaign}`). The app also sends the event of the screen.
- **An example path from the entry point** (`"entry"` on the example path): add it if the entry point is important to the company. Then the persons who read the page can go along the example path, and it gets a test scenario with its preconditions.
