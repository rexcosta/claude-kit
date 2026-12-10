# PRD: Upgrade to Pro (web)

Goal: a signed-in workspace owner can upgrade from Free to Pro in under a minute.

## Flow

1. Plans page: Free vs Pro, with a monthly/yearly toggle and an "Upgrade to Pro" button.
2. Checkout: plan summary, card form, "Pay" button. The card form is hosted fields from our payment provider, so we never see the card number. We only get a token.
3. Some banks ask for 3-D Secure. The provider shows that challenge in a modal on top of checkout.
4. Success page: "You're on Pro", a receipt link and "Back to workspace".

## Entry points

- The trial email ("Your trial ends in 3 days") links straight to checkout with the yearly plan preselected: https://app.example.com/billing/checkout?plan=pro_yearly
- If they aren't signed in, they sign in first and then land on checkout.

## Rules

- Only workspace owners can pay. Members see "Ask your workspace owner to upgrade".
- Never double-charge: a retry after a timeout must not create a second subscription.
- Out of scope for this release: downgrades, cancellations, invoices and VAT, coupons.

## Analytics

- `plan_viewed`
- `checkout_started`
- `subscription_started`, sent by the server, with the plan and the value
